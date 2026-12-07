"""ExchangeHub API backed by Firebase Authentication and Cloud Firestore."""

from datetime import datetime, timedelta, timezone
from functools import wraps
from math import ceil
import base64
import json
import os
import re
import uuid
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from django.conf import settings
from rest_framework.decorators import api_view
from rest_framework.response import Response

from . import firestore_store as store
from .firestore_store import StoreConfigurationError

BASE_DIR = settings.BASE_DIR
UPLOAD_DIR = BASE_DIR / "static" / "uploads"
# Vercel's deployment filesystem is read-only. Local development can still use
# Django's static upload directory; Vercel requires durable object storage and
# already rejects uploads when no bucket is configured.
if not os.environ.get("VERCEL"):
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
MAX_IMAGE_SIZE = 10 * 1024 * 1024
FIREBASE_PROJECT_ID = os.environ.get("FIREBASE_PROJECT_ID", "").strip()
ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL", "").strip().lower()
FIREBASE_STORAGE_BUCKET = os.environ.get("FIREBASE_STORAGE_BUCKET", "").strip()
_google_auth_request = None

PROHIBITED_IMAGE_LABELS = {
    "illicit drugs": {"cannabis", "cocaine", "crack cocaine", "drug", "drug paraphernalia", "heroin", "marijuana", "methamphetamine", "narcotic", "opium"},
    "tobacco and nicotine products": {"cigar", "cigarette", "e-cigarette", "electronic cigarette", "hookah", "tobacco", "vape", "vaping"},
    "weapons": {"ammunition", "automatic firearm", "bullet", "firearm", "gun", "handgun", "knife", "pistol", "rifle", "shotgun", "sword", "weapon"},
    "alcohol products": {"alcohol", "alcoholic beverage", "beer", "beer bottle", "bourbon", "brandy", "champagne", "cider", "liquor", "rum", "spirit", "vodka", "whiskey", "whisky", "wine", "wine bottle"},
    "counterfeit goods": {"counterfeit", "fake goods", "forgery", "imitation goods", "knockoff", "replica"},
}
ITEM_NAME_STOPWORDS = {"a", "an", "and", "condition", "for", "good", "item", "new", "of", "old", "pair", "product", "set", "the", "used", "with"}
ITEM_LABEL_SYNONYMS = (
    {"bicycle", "bike"}, {"bookcase", "bookshelf"}, {"cellphone", "mobile", "phone", "smartphone"},
    {"couch", "sofa"}, {"desktop", "pc", "computer"}, {"earphone", "earphones", "headphone", "headphones", "headset"},
    {"footwear", "shoe", "shoes", "sneaker", "sneakers"}, {"fridge", "refrigerator"}, {"handbag", "purse"},
    {"laptop", "notebook"}, {"television", "tv"}, {"wardrobe", "cupboard"},
)


class VisionConfigurationError(Exception):
    pass


class VisionServiceError(Exception):
    pass


class StorageConfigurationError(Exception):
    pass


def detect_prohibited_items(file_obj):
    api_key = os.environ.get("GOOGLE_CLOUD_VISION_API_KEY", "").strip()
    if not api_key:
        raise VisionConfigurationError("Image screening is not configured. Contact the site administrator.")
    if file_obj.size > MAX_IMAGE_SIZE:
        raise ValueError("Images must be 10 MB or smaller.")
    extension = os.path.splitext(file_obj.name)[1].lower()
    allowed_types = {"image/jpeg": {".jpg", ".jpeg"}, "image/png": {".png"}, "image/webp": {".webp"}}
    if extension not in allowed_types.get(file_obj.content_type, set()):
        raise ValueError("Upload a JPG, PNG, or WebP photo to create a listing.")
    image_bytes = file_obj.read()
    file_obj.seek(0)
    if not image_bytes:
        raise ValueError("The uploaded image is empty.")

    body = json.dumps({"requests": [{"image": {"content": base64.b64encode(image_bytes).decode("ascii")}, "features": [{"type": "LABEL_DETECTION", "maxResults": 50}]}]}).encode("utf-8")
    request = Request(f"https://vision.googleapis.com/v1/images:annotate?key={api_key}", data=body, headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urlopen(request, timeout=15) as response:
            result = json.loads(response.read())
    except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise VisionServiceError("Could not screen the photo. Please try again later.") from exc

    responses = result.get("responses") or []
    if not responses or responses[0].get("error"):
        raise VisionServiceError("The image screening service could not analyze this photo.")
    labels, prohibited = [], []
    for annotation in responses[0].get("labelAnnotations", []):
        label = (annotation.get("description") or "").strip()
        normalized = re.sub(r"[^a-z0-9]+", " ", label.lower()).strip()
        if float(annotation.get("score", 0)) < 0.55:
            continue
        labels.append(label)
        for category, terms in PROHIBITED_IMAGE_LABELS.items():
            if normalized in terms:
                prohibited.append({"label": label, "category": category})
                break
    return {"labels": labels, "prohibited_items": prohibited}


def item_name_matches_image(item_name, labels):
    normalize = lambda value: re.sub(r"[^a-z0-9]+", " ", value.lower()).split()
    item_tokens = {token for token in normalize(item_name) if token not in ITEM_NAME_STOPWORDS and not token.isdigit()}
    label_tokens = {token for label in labels for token in normalize(label)}
    for synonym_group in ITEM_LABEL_SYNONYMS:
        if label_tokens & synonym_group:
            label_tokens.update(synonym_group)
    return bool(item_tokens and item_tokens & label_tokens)


def _storage_bucket():
    if not FIREBASE_STORAGE_BUCKET:
        return None
    try:
        from google.cloud import storage
        credentials = store.google_cloud_credentials()
        client = storage.Client(project=FIREBASE_PROJECT_ID, credentials=credentials)
        return client.bucket(FIREBASE_STORAGE_BUCKET)
    except Exception as exc:
        raise StorageConfigurationError("Cloud image storage is not configured correctly.") from exc


def resolve_image_url(image_path):
    if not image_path or not image_path.startswith("gs://"):
        return image_path or ""
    bucket_name, _, object_name = image_path[5:].partition("/")
    bucket = _storage_bucket()
    if not bucket:
        return ""
    try:
        blob = bucket.blob(object_name)
        if bucket.name != bucket_name:
            return ""
        blob.reload()
        metadata = blob.metadata or {}
        download_token = metadata.get("firebaseStorageDownloadTokens", "").split(",")[0].strip()
        if not download_token:
            return ""
        encoded_object = quote(object_name, safe="")
        return f"https://firebasestorage.googleapis.com/v0/b/{bucket.name}/o/{encoded_object}?alt=media&token={quote(download_token, safe='')}"
    except Exception:
        return ""


def save_uploaded_image(file_obj, image_kind="listings"):
    if file_obj is None:
        return ""
    extension = os.path.splitext(file_obj.name)[1].lower() or ".jpg"
    filename = f"{uuid.uuid4().hex}{extension}"
    bucket = _storage_bucket()
    if bucket:
        object_name = f"uploads/{image_kind}/{filename}"
        blob = bucket.blob(object_name)
        blob.metadata = {"firebaseStorageDownloadTokens": uuid.uuid4().hex}
        blob.upload_from_file(file_obj, rewind=True, content_type=file_obj.content_type)
        return f"gs://{bucket.name}/{object_name}"
    if os.environ.get("VERCEL"):
        raise StorageConfigurationError("Cloud image storage is required to publish uploads.")
    path = UPLOAD_DIR / filename
    with open(path, "wb") as destination:
        for chunk in file_obj.chunks():
            destination.write(chunk)
    return f"/static/uploads/{filename}"


def _now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _records(collection):
    return store.all_records(collection)


def _user_by_username(username):
    return store.find("users1", "username_key", (username or "").casefold())


def _user_by_email(email):
    return store.find("users1", "email_key", (email or "").strip().casefold())


def _user_by_uid(uid):
    return store.get("users1", uid)


def _number_id(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _item(item_id):
    numeric_id = _number_id(item_id)
    return store.get("items", numeric_id) if numeric_id is not None else None


def _exchange(request_id):
    numeric_id = _number_id(request_id)
    return store.get("item_requests", numeric_id) if numeric_id is not None else None


def _public_item(item, owner):
    row = {key: item.get(key) for key in ("id", "item_name", "description", "price", "image_url", "listing_type", "late_fee_per_day", "status", "created_at")}
    row["username"] = owner.get("username", "") if owner else ""
    row["image_url"] = resolve_image_url(row.get("image_url"))
    return row


def _joined_item_rows(items):
    users = {user.get("id"): user for user in _records("users1")}
    return [_public_item(item, users.get(item.get("user_id"))) for item in items]


def _all_user_ids_by_uid():
    return {user.get("firebase_uid"): user for user in _records("users1") if user.get("firebase_uid")}


def rental_fee_summary(request_row, current_time=None):
    data = dict(request_row)
    data.update({"due_at": None, "late_days": 0, "late_fee_amount": 0.0})
    if data.get("listing_type") != "rent" or not data.get("rental_days") or not data.get("approved_at"):
        return data
    approved_at = datetime.fromisoformat(data["approved_at"])
    if approved_at.tzinfo is None:
        approved_at = approved_at.replace(tzinfo=timezone.utc)
    due_at = approved_at + timedelta(days=int(data["rental_days"]))
    returned = data.get("returned_at")
    reference_time = datetime.fromisoformat(returned) if returned else (current_time or datetime.now(timezone.utc))
    if reference_time.tzinfo is None:
        reference_time = reference_time.replace(tzinfo=timezone.utc)
    late_days = max(0, ceil((reference_time - due_at).total_seconds() / 86400))
    data.update({"due_at": due_at.isoformat(), "late_days": late_days, "late_fee_amount": round(late_days * float(data.get("late_fee_per_day") or 0), 2)})
    return data


def verify_firebase_identity(request, require_email=True, require_phone=False):
    if not FIREBASE_PROJECT_ID:
        return None, ("Firebase authentication is not configured on the server.", 503)
    token = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
    if not token:
        return None, ("Sign in to continue.", 401)
    global _google_auth_request
    try:
        if _google_auth_request is None:
            import requests
            from cachecontrol import CacheControl
            from google.auth.transport.requests import Request as GoogleAuthRequest
            _google_auth_request = GoogleAuthRequest(session=CacheControl(requests.Session()))
        from google.oauth2 import id_token
        claims = id_token.verify_firebase_token(token, _google_auth_request, audience=FIREBASE_PROJECT_ID)
    except (ValueError, TypeError):
        return None, ("Your sign-in session could not be verified. Please sign in again.", 401)
    except OSError:
        return None, ("Authentication is temporarily unavailable. Please try again.", 503)
    except Exception as exc:
        from google.auth import exceptions as google_auth_exceptions
        if isinstance(exc, google_auth_exceptions.GoogleAuthError):
            return None, ("Your sign-in session could not be verified. Please sign in again.", 401)
        return None, ("Authentication is temporarily unavailable. Please try again.", 503)

    issuer = f"https://securetoken.google.com/{FIREBASE_PROJECT_ID}"
    if claims.get("iss") != issuer or claims.get("aud") != FIREBASE_PROJECT_ID or not claims.get("sub"):
        return None, ("Your sign-in session is not valid for this site.", 401)
    if require_email and (not claims.get("email") or claims.get("email_verified") is not True):
        return None, ("Verify your email address before continuing.", 403)
    if require_phone and not claims.get("phone_number"):
        return None, ("Verify a phone number before continuing.", 403)
    return claims, None


def firebase_authenticated(required_role=None):
    def decorate(view):
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            claims, error = verify_firebase_identity(request)
            if error:
                return Response({"error": error[0]}, status=error[1])
            try:
                user = _user_by_uid(claims["sub"])
            except StoreConfigurationError as exc:
                return Response({"error": str(exc)}, status=503)
            if not user:
                return Response({"error": "Finish creating your ExchangeHub profile first."}, status=403)
            if required_role and user.get("role") != required_role:
                return Response({"error": "Admin access required."}, status=403)
            if user.get("role") != "admin":
                requested = request.query_params.get("username")
                if request.method in {"POST", "PUT", "PATCH"} and hasattr(request, "data"):
                    requested = request.data.get("username", requested)
                if requested and requested != user.get("username"):
                    return Response({"error": "You can only access your own account."}, status=403)
            request.firebase_claims = claims
            request.auth_user = user
            return view(request, *args, **kwargs)
        return wrapped
    return decorate


@api_view(["POST"])
def register_api(request):
    # Email/password is available on Firebase Spark. Real phone OTP requires a
    # billing-linked project, so it is not required in the no-billing setup.
    claims, error = verify_firebase_identity(request, require_email=False, require_phone=False)
    if error:
        return Response({"error": error[0]}, status=error[1])
    username = (request.data.get("username") or "").strip()
    email = (claims.get("email") or "").strip().lower()
    submitted_email = (request.data.get("email") or "").strip().lower()
    mobile = claims.get("phone_number", "")
    submitted_mobile = re.sub(r"[\s()-]", "", request.data.get("mobile") or "")
    address = (request.data.get("address") or "").strip()
    if not all([username, email, address]):
        return Response({"error": "Name, email, and neighbourhood are required."}, status=400)
    if submitted_email != email or (mobile and submitted_mobile and submitted_mobile != mobile):
        return Response({"error": "Use the email and any phone number linked to your account."}, status=400)
    if mobile and not submitted_mobile:
        submitted_mobile = mobile
    if len(username) > 80 or len(address) > 255:
        return Response({"error": "Name or neighbourhood is too long."}, status=400)
    profile = {"firebase_uid": claims["sub"], "username": username, "username_key": username.casefold(), "email": email, "email_key": email, "mobile": mobile, "address": address, "profile_image": "", "role": "user", "approved": 0, "created_at": _now()}
    try:
        result = store.create_user(profile)
    except StoreConfigurationError as exc:
        return Response({"error": str(exc)}, status=503)
    if result == "profile":
        return Response({"error": "This account already has an ExchangeHub profile. Sign in instead."}, status=409)
    if result == "duplicate":
        return Response({"error": "That name, email, or verified phone number is already in use."}, status=409)
    return Response({"success": "Profile created. Verify your email before signing in; your profile will then wait for admin approval."}, status=201)


@api_view(["POST"])
def login_api(request):
    claims, error = verify_firebase_identity(request)
    if error:
        return Response({"error": error[0]}, status=error[1])
    email = (claims.get("email") or "").strip().lower()
    mobile = claims.get("phone_number", "")
    username = (claims.get("name") or "").strip() or "admin"
    try:
        user = _user_by_uid(claims["sub"]) or _user_by_email(email)
        if email and email == ADMIN_EMAIL:
            if not user:
                candidate = username
                if _user_by_username(candidate):
                    candidate = f"admin-{claims['sub'][:8]}"
                data = {"firebase_uid": claims["sub"], "username": candidate, "username_key": candidate.casefold(), "email": email, "email_key": email, "mobile": mobile, "address": "ExchangeHub admin", "profile_image": "", "role": "admin", "approved": 1, "created_at": _now()}
                if store.create_user(data) == "duplicate":
                    user = _user_by_email(email)
                else:
                    user = _user_by_uid(claims["sub"])
            elif user.get("firebase_uid") != claims["sub"]:
                return Response({"error": "This email is linked to a different verified account."}, status=409)
            else:
                store.update("users1", claims["sub"], {"role": "admin", "approved": 1})
                user.update({"role": "admin", "approved": 1})
        elif user and user.get("role") == "admin":
            store.update("users1", user["_doc_id"], {"role": "user"})
            return Response({"error": "Admin access is no longer assigned to this account."}, status=403)
    except StoreConfigurationError as exc:
        return Response({"error": str(exc)}, status=503)
    if not user:
        return Response({"error": "Profile not found. Complete registration first."}, status=404)
    if user.get("firebase_uid") != claims["sub"]:
        return Response({"error": "This email is linked to a different verified account."}, status=409)
    if user.get("role") != "admin" and not user.get("approved"):
        return Response({"error": "Your profile is waiting for admin approval."}, status=403)
    return Response({"success": "Sign-in verified.", "role": user["role"], "username": user["username"]})


@api_view(["GET"])
@firebase_authenticated()
def user_details_api(request):
    username = request.GET.get("username")
    user = _user_by_username(username)
    if not user:
        return Response({"error": "User not found"}, status=404)
    user_data = {key: value for key, value in user.items() if not key.startswith("_") and key != "firebase_uid"}
    user_data["profile_image"] = resolve_image_url(user_data.get("profile_image"))
    return Response({"user": user_data})


@api_view(["POST"])
@firebase_authenticated()
def update_profile_api(request):
    user = request.auth_user
    username = request.data.get("username")
    email = (request.firebase_claims.get("email") or "").strip().lower()
    mobile = request.firebase_claims.get("phone_number", "")
    submitted_email = (request.data.get("email") or "").strip().lower()
    submitted_mobile = re.sub(r"[\s()-]", "", request.data.get("mobile") or "")
    address = (request.data.get("address") or "").strip()
    uploaded = request.FILES.get("profile_image")
    saved_mobile = mobile or user.get("mobile", "")
    if username != user.get("username") or not all([email, address]):
        return Response({"error": "Email and neighbourhood are required"}, status=400)
    if submitted_email != email or submitted_mobile != saved_mobile or email != user.get("email") or saved_mobile != user.get("mobile", ""):
        return Response({"error": "Email and phone can only change after verified account support is enabled."}, status=400)
    if uploaded:
        allowed = {"image/jpeg": {".jpg", ".jpeg"}, "image/png": {".png"}, "image/webp": {".webp"}}
        ext = os.path.splitext(uploaded.name)[1].lower()
        if ext not in allowed.get(uploaded.content_type, set()):
            return Response({"error": "Upload a JPG, PNG, or WebP profile photo"}, status=400)
        if uploaded.size > 5 * 1024 * 1024:
            return Response({"error": "Profile photo must be 5 MB or smaller"}, status=400)
    image_path = user.get("profile_image", "") or ""
    if uploaded:
        try:
            image_path = save_uploaded_image(uploaded, "profiles")
        except StorageConfigurationError as exc:
            return Response({"error": str(exc)}, status=503)
    try:
        store.update("users1", user["_doc_id"], {"address": address, "profile_image": image_path})
    except StoreConfigurationError as exc:
        return Response({"error": str(exc)}, status=503)
    return Response({"success": "Profile updated", "user": {"username": username, "email": email, "mobile": mobile, "address": address, "profile_image": resolve_image_url(image_path)}})


@api_view(["GET"])
@firebase_authenticated(required_role="admin")
def admin_users_api(request):
    users = [{key: user.get(key) for key in ("username", "email", "mobile", "approved")} for user in _records("users1") if user.get("role") == "user"]
    return Response({"users": users})


@api_view(["POST"])
@firebase_authenticated(required_role="admin")
def approve_user_api(request):
    user = _user_by_username(request.data.get("username"))
    if not user or user.get("role") != "user":
        return Response({"error": "User not found"}, status=404)
    store.update("users1", user["_doc_id"], {"approved": 1})
    return Response({"success": "User approved"})


@api_view(["POST"])
@firebase_authenticated()
def add_item_api(request):
    owner = request.auth_user
    item_name = (request.data.get("item_name") or "").strip()
    description = (request.data.get("description") or "").strip()
    listing_type = request.data.get("listing_type", "sale")
    uploaded = request.FILES.get("image")
    if not all([item_name, description, request.data.get("item_price")]):
        return Response({"error": "All fields are required"}, status=400)
    if len(item_name) > 100 or len(description) > 2000:
        return Response({"error": "Item name or description is too long."}, status=400)
    if listing_type not in {"sale", "rent"}:
        return Response({"error": "Choose sale or rent for this listing"}, status=400)
    try:
        price = float(request.data.get("item_price"))
        late_fee = float(request.data.get("late_fee_per_day", 0))
    except (TypeError, ValueError):
        return Response({"error": "Price and late fee must be valid amounts"}, status=400)
    if price < 0 or (listing_type == "rent" and late_fee <= 0):
        return Response({"error": "Enter a valid price and positive late fee for rentals"}, status=400)
    if listing_type == "sale":
        late_fee = 0
    if not uploaded:
        return Response({"error": "Upload an item photo so we can check it for prohibited items and verify it matches the item name."}, status=400)
    try:
        analysis = detect_prohibited_items(uploaded)
    except ValueError as exc:
        return Response({"error": str(exc)}, status=400)
    except VisionConfigurationError as exc:
        return Response({"error": str(exc), "image_check": "screening_unavailable"}, status=503)
    except VisionServiceError as exc:
        return Response({"error": str(exc)}, status=503)
    if analysis["prohibited_items"]:
        labels = ", ".join(entry["label"] for entry in analysis["prohibited_items"])
        return Response({"error": f"This photo appears to show a prohibited item ({labels}). It cannot be listed.", "prohibited_items": analysis["prohibited_items"]}, status=400)
    if not item_name_matches_image(item_name, analysis["labels"]):
        return Response({"error": "The item and its image do not match.", "image_check": "name_mismatch", "detected_labels": analysis["labels"]}, status=400)
    try:
        image_path = save_uploaded_image(uploaded)
        item_id = store.next_id("items")
        store.save("items", item_id, {"id": item_id, "user_id": owner["id"], "item_name": item_name, "description": description, "price": price, "image_url": image_path, "listing_type": listing_type, "late_fee_per_day": late_fee, "status": "active", "created_at": _now()})
    except (StorageConfigurationError, StoreConfigurationError) as exc:
        return Response({"error": str(exc)}, status=503)
    return Response({"success": "Item added successfully", "image_check": "passed"}, status=201)


@api_view(["GET"])
def view_items_api(request):
    exclude_username = request.GET.get("username")
    owners = {user.get("id"): user for user in _records("users1")}
    items = [item for item in _records("items") if item.get("status") == "active" and (owners.get(item.get("user_id")) or {}).get("username") != exclude_username]
    items.sort(key=lambda item: item.get("created_at", ""), reverse=True)
    return Response({"items": [_public_item(item, owners.get(item.get("user_id"))) for item in items]})


@api_view(["POST"])
@firebase_authenticated(required_role="admin")
def remove_item_api(request):
    item = _item(request.data.get("item_id"))
    if not item:
        return Response({"error": "Item not found"}, status=404)
    store.update("items", item["_doc_id"], {"status": "removed"})
    return Response({"success": "Item removed"})


@api_view(["GET"])
@firebase_authenticated()
def user_my_items_api(request):
    user = request.auth_user
    items = [item for item in _records("items") if item.get("user_id") == user.get("id")]
    items.sort(key=lambda item: item.get("created_at", ""), reverse=True)
    return Response({"items": [{key: resolve_image_url(item.get(key)) if key == "image_url" else item.get(key) for key in ("id", "item_name", "description", "price", "image_url", "listing_type", "late_fee_per_day", "status")} for item in items]})


@api_view(["POST"])
@firebase_authenticated()
def request_item_api(request):
    item = _item(request.data.get("item_id"))
    requester = request.auth_user
    if not item or item.get("status") != "active":
        return Response({"error": "Item is no longer available"}, status=404)
    if item.get("user_id") == requester.get("id"):
        return Response({"error": "You cannot request your own item"}, status=400)
    rental_days = request.data.get("rental_days")
    if item.get("listing_type") == "rent":
        try:
            rental_days = int(rental_days)
        except (TypeError, ValueError):
            return Response({"error": "Enter the number of rental days"}, status=400)
        if rental_days < 1 or rental_days > 365:
            return Response({"error": "Rental must be for between 1 and 365 days"}, status=400)
    else:
        rental_days = None
    duplicates = [row for row in _records("item_requests") if row.get("item_id") == item["id"] and row.get("requester_id") == requester["id"]]
    if duplicates:
        return Response({"error": "Already requested"}, status=409)
    request_id = store.next_id("item_requests")
    store.save("item_requests", request_id, {"id": request_id, "item_id": item["id"], "requester_id": requester["id"], "owner_id": item["user_id"], "status": "pending", "payment_status": "unpaid", "rental_days": rental_days, "approved_at": None, "returned_at": None, "late_fee_status": "unpaid", "created_at": _now()})
    return Response({"success": "Item request sent"}, status=201)


@api_view(["GET"])
@firebase_authenticated()
def view_item_requests_api(request):
    owner = request.auth_user
    items = {item.get("id"): item for item in _records("items")}
    users = {user.get("id"): user for user in _records("users1")}
    rows = []
    for exchange in _records("item_requests"):
        if exchange.get("owner_id") != owner.get("id"):
            continue
        item, requester = items.get(exchange.get("item_id")), users.get(exchange.get("requester_id"))
        if not item or not requester:
            continue
        row = {**exchange, "item_name": item.get("item_name"), "price": item.get("price"), "listing_type": item.get("listing_type"), "late_fee_per_day": item.get("late_fee_per_day"), "requester": requester.get("username"), "total_price": float(item.get("price") or 0) * (exchange.get("rental_days") or 1)}
        rows.append(rental_fee_summary(row))
    rows.sort(key=lambda row: row.get("created_at", ""), reverse=True)
    return Response({"requests": rows})


@api_view(["POST"])
@firebase_authenticated()
def update_item_request_api(request):
    exchange = _exchange(request.data.get("request_id"))
    status = request.data.get("status")
    if status not in {"approved", "rejected"}:
        return Response({"error": "Invalid status"}, status=400)
    if not exchange:
        return Response({"error": "Request not found"}, status=404)
    if exchange.get("owner_id") != request.auth_user.get("id"):
        return Response({"error": "Only the owner can update this request"}, status=403)
    if exchange.get("status") != "pending":
        return Response({"error": "Only pending requests can be updated"}, status=409)
    patch = {"status": status}
    if status == "approved":
        patch["approved_at"] = _now()
    store.update("item_requests", exchange["_doc_id"], patch)
    return Response({"success": f"Request {status}"})


@api_view(["POST"])
@firebase_authenticated()
def update_payment_status_api(request):
    exchange = _exchange(request.data.get("request_id"))
    action = request.data.get("action")
    if action not in {"paid", "received"}:
        return Response({"error": "Choose paid or received"}, status=400)
    if not exchange:
        return Response({"error": "Request not found"}, status=404)
    actor_id = request.auth_user.get("id")
    if exchange.get("status") != "approved":
        return Response({"error": "Payment is only available for approved requests"}, status=409)
    if action == "paid":
        if actor_id != exchange.get("requester_id"):
            return Response({"error": "Only the requester can mark payment as paid"}, status=403)
        if exchange.get("payment_status") != "unpaid":
            return Response({"error": "Payment has already been updated"}, status=409)
    else:
        if actor_id != exchange.get("owner_id"):
            return Response({"error": "Only the owner can confirm payment"}, status=403)
        if exchange.get("payment_status") != "paid":
            return Response({"error": "The requester must mark payment as paid first"}, status=409)
    store.update("item_requests", exchange["_doc_id"], {"payment_status": action})
    return Response({"success": "Payment status updated", "payment_status": action})


@api_view(["POST"])
@firebase_authenticated()
def mark_rental_returned_api(request):
    exchange = _exchange(request.data.get("request_id"))
    if not exchange:
        return Response({"error": "Request not found"}, status=404)
    if exchange.get("owner_id") != request.auth_user.get("id"):
        return Response({"error": "Only the owner can confirm an item return"}, status=403)
    item = _item(exchange.get("item_id"))
    if not item or item.get("listing_type") != "rent" or exchange.get("status") != "approved":
        return Response({"error": "Only approved rental requests can be returned"}, status=409)
    if exchange.get("returned_at"):
        return Response({"error": "This rental has already been marked returned"}, status=409)
    store.update("item_requests", exchange["_doc_id"], {"returned_at": _now()})
    return Response({"success": "Rental return recorded"})


@api_view(["POST"])
@firebase_authenticated()
def update_late_fee_status_api(request):
    exchange = _exchange(request.data.get("request_id"))
    action = request.data.get("action")
    if action not in {"paid", "received"}:
        return Response({"error": "Choose paid or received"}, status=400)
    if not exchange:
        return Response({"error": "Request not found"}, status=404)
    item = _item(exchange.get("item_id"))
    if not item or exchange.get("status") != "approved" or item.get("listing_type") != "rent" or not exchange.get("returned_at"):
        return Response({"error": "Late fees are settled after an approved rental is returned"}, status=409)
    summary = rental_fee_summary({**exchange, "listing_type": "rent", "late_fee_per_day": item.get("late_fee_per_day")})
    if summary["late_fee_amount"] <= 0:
        return Response({"error": "No late fee is due for this rental"}, status=409)
    actor_id = request.auth_user.get("id")
    current = exchange.get("late_fee_status", "unpaid")
    if action == "paid":
        if actor_id != exchange.get("requester_id"):
            return Response({"error": "Only the renter can mark a late fee paid"}, status=403)
        if current != "unpaid":
            return Response({"error": "Late fee has already been updated"}, status=409)
    else:
        if actor_id != exchange.get("owner_id"):
            return Response({"error": "Only the owner can confirm the late fee"}, status=403)
        if current != "paid":
            return Response({"error": "The renter must mark the late fee paid first"}, status=409)
    store.update("item_requests", exchange["_doc_id"], {"late_fee_status": action})
    return Response({"success": "Late fee status updated", "late_fee_status": action})


def _latest_messages_by_request():
    latest = {}
    for message in _records("chat_messages"):
        key = message.get("request_id")
        if key not in latest or message.get("id", 0) > latest[key].get("id", 0):
            latest[key] = message
    return latest


@api_view(["GET"])
@firebase_authenticated()
def chat_conversations_api(request):
    user = request.auth_user
    items = {item.get("id"): item for item in _records("items")}
    users = {other.get("id"): other for other in _records("users1")}
    latest = _latest_messages_by_request()
    conversations = []
    for exchange in _records("item_requests"):
        if exchange.get("status") != "approved" or user["id"] not in {exchange.get("owner_id"), exchange.get("requester_id")}:
            continue
        item = items.get(exchange.get("item_id"))
        if not item:
            continue
        other_id = exchange.get("requester_id") if exchange.get("owner_id") == user["id"] else exchange.get("owner_id")
        other = users.get(other_id)
        message = latest.get(exchange.get("id"), {})
        conversations.append({"request_id": exchange.get("id"), "item_name": item.get("item_name"), "other_user": (other or {}).get("username", ""), "latest_message": message.get("message"), "last_message_at": message.get("created_at") or exchange.get("created_at")})
    conversations.sort(key=lambda row: row.get("last_message_at") or "", reverse=True)
    return Response({"conversations": conversations})


@api_view(["GET"])
@firebase_authenticated(required_role="admin")
def admin_chat_conversations_api(request):
    items = {item.get("id"): item for item in _records("items")}
    users = {user.get("id"): user for user in _records("users1")}
    latest = _latest_messages_by_request()
    conversations = []
    for exchange in _records("item_requests"):
        if exchange.get("status") != "approved":
            continue
        item = items.get(exchange.get("item_id"))
        requester = users.get(exchange.get("requester_id"))
        owner = users.get(exchange.get("owner_id"))
        if not item or not requester or not owner:
            continue
        message = latest.get(exchange.get("id"), {})
        conversations.append({"request_id": exchange.get("id"), "item_name": item.get("item_name"), "requester": requester.get("username"), "owner": owner.get("username"), "latest_message": message.get("message"), "last_message_at": message.get("created_at") or exchange.get("created_at")})
    conversations.sort(key=lambda row: row.get("last_message_at") or "", reverse=True)
    return Response({"conversations": conversations})


@api_view(["GET", "POST"])
@firebase_authenticated()
def chat_messages_api(request):
    exchange = _exchange(request.data.get("request_id") if request.method == "POST" else request.GET.get("request_id"))
    user = request.auth_user
    if not exchange:
        return Response({"error": "Conversation not found"}, status=404)
    admin_read = user.get("role") == "admin" and request.method == "GET"
    if request.method == "POST" and user.get("role") == "admin":
        return Response({"error": "Admins can view chats but cannot send messages"}, status=403)
    if not admin_read and user.get("id") not in {exchange.get("requester_id"), exchange.get("owner_id")}:
        return Response({"error": "You are not part of this conversation"}, status=403)
    if exchange.get("status") != "approved":
        return Response({"error": "Chat is available only for approved requests"}, status=409)
    if request.method == "POST":
        message_text = (request.data.get("message") or "").strip()
        if not message_text or len(message_text) > 2000:
            return Response({"error": "Message must be between 1 and 2000 characters"}, status=400)
        message_id = store.next_id("chat_messages")
        store.save("chat_messages", message_id, {"id": message_id, "request_id": exchange["id"], "sender_id": user["id"], "message": message_text, "created_at": _now()})
    users = {other.get("id"): other for other in _records("users1")}
    messages = [{"id": msg.get("id"), "message": msg.get("message"), "created_at": msg.get("created_at"), "sender": (users.get(msg.get("sender_id")) or {}).get("username", "") } for msg in _records("chat_messages") if msg.get("request_id") == exchange.get("id")]
    messages.sort(key=lambda row: row.get("id", 0))
    return Response({"messages": messages})


@api_view(["GET"])
@firebase_authenticated(required_role="admin")
def admin_items_api(request):
    return Response({"items": _joined_item_rows(_records("items"))})


@api_view(["GET"])
@firebase_authenticated()
def user_requested_items_api(request):
    requester = request.auth_user
    users = {user.get("id"): user for user in _records("users1")}
    items = {item.get("id"): item for item in _records("items")}
    rows = []
    for exchange in _records("item_requests"):
        if exchange.get("requester_id") != requester.get("id"):
            continue
        item, owner = items.get(exchange.get("item_id")), users.get(exchange.get("owner_id"))
        if not item or not owner:
            continue
        row = {"request_id": exchange.get("id"), "item_id": item.get("id"), "item_name": item.get("item_name"), "price": item.get("price"), "listing_type": item.get("listing_type"), "late_fee_per_day": item.get("late_fee_per_day"), "rental_days": exchange.get("rental_days"), "approved_at": exchange.get("approved_at"), "returned_at": exchange.get("returned_at"), "late_fee_status": exchange.get("late_fee_status", "unpaid"), "total_price": float(item.get("price") or 0) * (exchange.get("rental_days") or 1), "status": exchange.get("status"), "payment_status": exchange.get("payment_status", "unpaid"), "owner": owner.get("username"), "owner_mobile": owner.get("mobile") if exchange.get("status") == "approved" else None, "owner_address": owner.get("address") if exchange.get("status") == "approved" else None}
        rows.append(rental_fee_summary(row))
    rows.sort(key=lambda row: row.get("request_id", 0), reverse=True)
    return Response({"items": rows})


@api_view(["GET"])
def health_check_api(request):
    return Response({"status": "ok", "service": "ExchangeHub backend", "data_store": "Cloud Firestore"})
