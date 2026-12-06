from pathlib import Path
from datetime import datetime, timedelta, timezone as datetime_timezone
from functools import wraps
from math import ceil
import base64
import json
import os
import re
import sqlite3
import uuid
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from django.conf import settings
from rest_framework.decorators import api_view
from rest_framework.response import Response

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "db.sqlite3"
UPLOAD_DIR = BASE_DIR / "static" / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
MAX_IMAGE_SIZE = 10 * 1024 * 1024
DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
USING_POSTGRES = DATABASE_URL.startswith(("postgres://", "postgresql://"))
FIREBASE_PROJECT_ID = os.environ.get("FIREBASE_PROJECT_ID", "").strip()
ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL", "").strip().lower()
FIREBASE_STORAGE_BUCKET = os.environ.get("FIREBASE_STORAGE_BUCKET", "").strip()
FIREBASE_SERVICE_ACCOUNT_JSON = os.environ.get("FIREBASE_SERVICE_ACCOUNT_JSON", "").strip()
_google_auth_request = None
PROHIBITED_IMAGE_LABELS = {
    "illicit drugs": {
        "cannabis",
        "cocaine",
        "crack cocaine",
        "drug",
        "drug paraphernalia",
        "heroin",
        "marijuana",
        "methamphetamine",
        "narcotic",
        "opium",
    },
    "tobacco and nicotine products": {
        "cigar",
        "cigarette",
        "e-cigarette",
        "electronic cigarette",
        "hookah",
        "tobacco",
        "vape",
        "vaping",
    },
    "weapons": {
        "ammunition",
        "automatic firearm",
        "bullet",
        "firearm",
        "gun",
        "handgun",
        "knife",
        "pistol",
        "rifle",
        "shotgun",
        "sword",
        "weapon",
    },
    "alcohol products": {
        "alcohol", "alcoholic beverage", "beer", "beer bottle", "bourbon",
        "brandy", "champagne", "cider", "liquor", "rum", "spirit",
        "vodka", "whiskey", "whisky", "wine", "wine bottle",
    },
    "counterfeit goods": {
        "counterfeit", "fake goods", "forgery", "imitation goods", "knockoff",
        "replica",
    },
}
ITEM_NAME_STOPWORDS = {
    "a", "an", "and", "condition", "for", "good", "item", "new", "of",
    "old", "pair", "product", "set", "the", "used", "with",
}
ITEM_LABEL_SYNONYMS = (
    {"bicycle", "bike"},
    {"bookcase", "bookshelf"},
    {"cellphone", "mobile", "phone", "smartphone"},
    {"couch", "sofa"},
    {"desktop", "pc", "computer"},
    {"earphone", "earphones", "headphone", "headphones", "headset"},
    {"footwear", "shoe", "shoes", "sneaker", "sneakers"},
    {"fridge", "refrigerator"},
    {"handbag", "purse"},
    {"laptop", "notebook"},
    {"television", "tv"},
    {"wardrobe", "cupboard"},
)


class VisionConfigurationError(Exception):
    pass


class VisionServiceError(Exception):
    pass


def detect_prohibited_items(file_obj):
    api_key = os.environ.get("GOOGLE_CLOUD_VISION_API_KEY")
    if not api_key:
        raise VisionConfigurationError("Image screening is not configured. Contact the site administrator.")
    if file_obj.size > MAX_IMAGE_SIZE:
        raise ValueError("Images must be 10 MB or smaller.")
    extension = os.path.splitext(file_obj.name)[1].lower()
    allowed_types = {
        "image/jpeg": {".jpg", ".jpeg"},
        "image/png": {".png"},
        "image/webp": {".webp"},
    }
    if extension not in allowed_types.get(file_obj.content_type, set()):
        raise ValueError("Upload a JPG, PNG, or WebP photo to create a listing.")

    image_bytes = file_obj.read()
    file_obj.seek(0)
    if not image_bytes:
        raise ValueError("The uploaded image is empty.")

    request_body = json.dumps({
        "requests": [{
            "image": {"content": base64.b64encode(image_bytes).decode("ascii")},
            "features": [{"type": "LABEL_DETECTION", "maxResults": 50}],
        }],
    }).encode("utf-8")
    vision_request = Request(
        f"https://vision.googleapis.com/v1/images:annotate?key={api_key}",
        data=request_body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urlopen(vision_request, timeout=15) as response:
            result = json.loads(response.read())
    except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise VisionServiceError("Could not screen the photo. Please try again later.") from exc

    api_responses = result.get("responses") or []
    if not api_responses or api_responses[0].get("error"):
        raise VisionServiceError("The image screening service could not analyze this photo.")

    labels = []
    prohibited = []
    for annotation in api_responses[0].get("labelAnnotations", []):
        label = annotation.get("description", "").strip()
        normalized_label = re.sub(r"[^a-z0-9]+", " ", label.lower()).strip()
        if float(annotation.get("score", 0)) < 0.55:
            continue
        labels.append(label)
        for category, terms in PROHIBITED_IMAGE_LABELS.items():
            if normalized_label in terms:
                prohibited.append({"label": label, "category": category})
                break

    return {"labels": labels, "prohibited_items": prohibited}


def item_name_matches_image(item_name, labels):
    normalize = lambda value: re.sub(r"[^a-z0-9]+", " ", value.lower()).split()
    item_tokens = {
        token for token in normalize(item_name)
        if token not in ITEM_NAME_STOPWORDS and not token.isdigit()
    }
    if not item_tokens:
        return False

    label_tokens = {token for label in labels for token in normalize(label)}
    for synonym_group in ITEM_LABEL_SYNONYMS:
        if label_tokens & synonym_group:
            label_tokens.update(synonym_group)
    return bool(item_tokens & label_tokens)


class StorageConfigurationError(Exception):
    pass


def get_storage_bucket():
    if not FIREBASE_STORAGE_BUCKET or not FIREBASE_SERVICE_ACCOUNT_JSON:
        return None
    try:
        from google.cloud import storage
        from google.oauth2 import service_account

        service_account_info = json.loads(FIREBASE_SERVICE_ACCOUNT_JSON)
        credentials = service_account.Credentials.from_service_account_info(service_account_info)
        client = storage.Client(project=FIREBASE_PROJECT_ID or service_account_info.get("project_id"), credentials=credentials)
        return client.bucket(FIREBASE_STORAGE_BUCKET)
    except (ValueError, KeyError, TypeError) as exc:
        raise StorageConfigurationError("Cloud image storage is not configured correctly.") from exc


def resolve_image_url(image_path):
    if not image_path or not image_path.startswith("gs://"):
        return image_path or ""
    bucket_name, _, object_name = image_path[5:].partition("/")
    bucket = get_storage_bucket()
    if not bucket:
        return ""
    try:
        blob = bucket.blob(object_name)
        return blob.generate_signed_url(
            version="v4",
            expiration=timedelta(hours=1),
            method="GET",
            bucket_bound_hostname=None,
        ) if bucket.name == bucket_name else ""
    except Exception:
        return ""


def save_uploaded_image(file_obj, image_kind="listings"):
    if file_obj is None:
        return ""

    extension = os.path.splitext(file_obj.name)[1] or ".jpg"
    filename = f"{uuid.uuid4().hex}{extension}"
    bucket = get_storage_bucket()
    if bucket:
        object_name = f"uploads/{image_kind}/{filename}"
        blob = bucket.blob(object_name)
        file_obj.seek(0)
        blob.upload_from_file(file_obj, rewind=True, content_type=file_obj.content_type)
        return f"gs://{bucket.name}/{object_name}"
    if os.environ.get("VERCEL"):
        raise StorageConfigurationError("Cloud image storage is required to publish uploads.")

    file_path = UPLOAD_DIR / filename
    with open(file_path, "wb+") as destination:
        for chunk in file_obj.chunks():
            destination.write(chunk)

    return f"/static/uploads/{filename}"


def ensure_table_column(table_name, column_name, column_def):
    con = get_db_connection()
    with con:
        cur = con.cursor()
        if USING_POSTGRES:
            cur.execute(f"ALTER TABLE {table_name} ADD COLUMN IF NOT EXISTS {column_name} {column_def}")
        else:
            cur.execute(f"PRAGMA table_info({table_name})")
            columns = [row[1] for row in cur.fetchall()]
            if column_name not in columns:
                cur.execute(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_def}")


# ================= DATABASE CONNECTION =================
def get_db_connection():
    if USING_POSTGRES:
        import psycopg
        from psycopg.rows import dict_row

        return CompatibleConnection(psycopg.connect(DATABASE_URL, row_factory=dict_row, connect_timeout=10))
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con


class CompatibleCursor:
    """Keep the existing qmark SQL portable to PostgreSQL."""

    def __init__(self, cursor):
        self.cursor = cursor

    def execute(self, query, parameters=()):
        if USING_POSTGRES:
            query = query.replace("?", "%s")
        self.cursor.execute(query, parameters)
        return self

    def __getattr__(self, name):
        return getattr(self.cursor, name)


class CompatibleConnection:
    def __init__(self, connection):
        self.connection = connection

    def cursor(self):
        return CompatibleCursor(self.connection.cursor())

    def __enter__(self):
        self.connection.__enter__()
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        try:
            return self.connection.__exit__(exc_type, exc_value, traceback)
        finally:
            self.connection.close()

    def __getattr__(self, name):
        return getattr(self.connection, name)


def init_db():
    con = get_db_connection()
    id_column = "SERIAL PRIMARY KEY" if USING_POSTGRES else "INTEGER PRIMARY KEY AUTOINCREMENT"
    with con:
        cur = con.cursor()
        cur.execute(
            f"""
            CREATE TABLE IF NOT EXISTS users1 (
                id {id_column},
                username TEXT NOT NULL UNIQUE,
                email TEXT NOT NULL UNIQUE,
                password TEXT NOT NULL DEFAULT '',
                mobile TEXT NOT NULL,
                address TEXT NOT NULL,
                profile_image TEXT DEFAULT '',
                role TEXT NOT NULL DEFAULT 'user',
                approved INTEGER DEFAULT 0,
                firebase_uid TEXT
            )
            """
        )
        con.commit()
        ensure_table_column("users1", "profile_image", "TEXT DEFAULT ''")
        ensure_table_column("users1", "firebase_uid", "TEXT")
        cur.execute("CREATE UNIQUE INDEX IF NOT EXISTS users1_firebase_uid_unique ON users1(firebase_uid)")
        cur.execute(
            f"""
            CREATE TABLE IF NOT EXISTS items (
                id {id_column},
                user_id INTEGER,
                item_name TEXT,
                description TEXT,
                price REAL DEFAULT 0,
                image_url TEXT DEFAULT '',
                status TEXT DEFAULT 'active',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        con.commit()
        ensure_table_column("items", "price", "REAL DEFAULT 0")
        ensure_table_column("items", "image_url", "TEXT DEFAULT ''")
        ensure_table_column("items", "listing_type", "TEXT DEFAULT 'sale'")
        ensure_table_column("items", "late_fee_per_day", "REAL DEFAULT 0")
        cur.execute(
            f"""
            CREATE TABLE IF NOT EXISTS item_requests (
                id {id_column},
                item_id INTEGER,
                requester_id INTEGER,
                owner_id INTEGER,
                status TEXT DEFAULT 'pending',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        con.commit()
        ensure_table_column("item_requests", "payment_status", "TEXT DEFAULT 'unpaid'")
        ensure_table_column("item_requests", "rental_days", "INTEGER")
        ensure_table_column("item_requests", "approved_at", "TIMESTAMP")
        ensure_table_column("item_requests", "returned_at", "TIMESTAMP")
        ensure_table_column("item_requests", "late_fee_status", "TEXT DEFAULT 'unpaid'")
        cur.execute(
            f"""
            CREATE TABLE IF NOT EXISTS chat_messages (
                id {id_column},
                request_id INTEGER NOT NULL,
                sender_id INTEGER NOT NULL,
                message TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        con.commit()


init_db()


def rental_fee_summary(request_row, current_time=None):
    request_data = dict(request_row)
    request_data.update({"due_at": None, "late_days": 0, "late_fee_amount": 0.0})

    if request_data.get("listing_type") != "rent" or not request_data.get("rental_days") or not request_data.get("approved_at"):
        return request_data

    approved_at = datetime.fromisoformat(request_data["approved_at"])
    if approved_at.tzinfo is None:
        approved_at = approved_at.replace(tzinfo=datetime_timezone.utc)
    due_at = approved_at + timedelta(days=request_data["rental_days"])
    returned_at_value = request_data.get("returned_at")
    reference_time = datetime.fromisoformat(returned_at_value) if returned_at_value else (current_time or datetime.now(datetime_timezone.utc))
    if reference_time.tzinfo is None:
        reference_time = reference_time.replace(tzinfo=datetime_timezone.utc)

    late_days = max(0, ceil((reference_time - due_at).total_seconds() / 86400))
    request_data.update({
        "due_at": due_at.isoformat(),
        "late_days": late_days,
        "late_fee_amount": round(late_days * float(request_data.get("late_fee_per_day") or 0), 2),
    })
    return request_data


# ================= FIREBASE IDENTITY =================
def verify_firebase_identity(request, require_email=True, require_phone=True):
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
        from google.auth import exceptions as google_auth_exceptions

        claims = id_token.verify_firebase_token(token, _google_auth_request, audience=FIREBASE_PROJECT_ID)
    except (ValueError, TypeError):
        return None, ("Your sign-in session could not be verified. Please sign in again.", 401)
    except OSError:
        return None, ("Authentication is temporarily unavailable. Please try again.", 503)
    except Exception as exc:
        try:
            if isinstance(exc, google_auth_exceptions.GoogleAuthError):
                return None, ("Your sign-in session could not be verified. Please sign in again.", 401)
        except UnboundLocalError:
            pass
        return None, ("Authentication is temporarily unavailable. Please try again.", 503)

    expected_issuer = f"https://securetoken.google.com/{FIREBASE_PROJECT_ID}"
    if claims.get("iss") != expected_issuer or claims.get("aud") != FIREBASE_PROJECT_ID or not claims.get("sub"):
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

            con = get_db_connection()
            with con:
                cur = con.cursor()
                cur.execute("SELECT * FROM users1 WHERE firebase_uid=?", (claims["sub"],))
                user = cur.fetchone()
            if not user:
                return Response({"error": "Finish creating your ExchangeHub profile first."}, status=403)

            user = dict(user)
            if required_role and user.get("role") != required_role:
                return Response({"error": "Admin access required."}, status=403)

            if user.get("role") != "admin":
                requested_username = request.query_params.get("username")
                if request.method in {"POST", "PUT", "PATCH"} and hasattr(request, "data"):
                    requested_username = request.data.get("username", requested_username)
                if requested_username and requested_username != user["username"]:
                    return Response({"error": "You can only access your own account."}, status=403)

            request.firebase_claims = claims
            request.auth_user = user
            return view(request, *args, **kwargs)
        return wrapped
    return decorate


# ================= REGISTER =================
@api_view(["POST"])
def register_api(request):
    claims, error = verify_firebase_identity(request, require_email=False, require_phone=True)
    if error:
        return Response({"error": error[0]}, status=error[1])

    username = (request.data.get("username") or "").strip()
    email = (claims.get("email") or "").strip().lower()
    submitted_email = (request.data.get("email") or "").strip().lower()
    mobile = claims.get("phone_number", "")
    submitted_mobile = re.sub(r"[\s()-]", "", request.data.get("mobile") or "")
    address = (request.data.get("address") or "").strip()
    if not all([username, email, mobile, address]):
        return Response({"error": "Name, verified email, verified phone, and neighbourhood are required."}, status=400)
    if submitted_email != email:
        return Response({"error": "Use the email address on your verified account."}, status=400)
    if submitted_mobile != mobile:
        return Response({"error": "Use the phone number you just verified."}, status=400)
    if len(username) > 80 or len(address) > 255:
        return Response({"error": "Name or neighbourhood is too long."}, status=400)

    con = get_db_connection()
    with con:
        cur = con.cursor()
        cur.execute("SELECT id FROM users1 WHERE firebase_uid=?", (claims["sub"],))
        if cur.fetchone():
            return Response({"error": "This verified account already has an ExchangeHub profile. Sign in instead."}, status=409)
        cur.execute("SELECT id FROM users1 WHERE username=? OR email=? OR mobile=?", (username, email, mobile))
        if cur.fetchone():
            return Response({"error": "That name, email, or phone number is already in use."}, status=409)
        cur.execute(
            "INSERT INTO users1 (username, email, password, mobile, address, role, approved, firebase_uid) VALUES (?, ?, '', ?, ?, 'user', 0, ?)",
            (username, email, mobile, address, claims["sub"]),
        )

    return Response({"success": "Email and phone verified. Your profile is waiting for admin approval."}, status=201)


# ================= LOGIN =================
@api_view(["POST"])
def login_api(request):
    claims, error = verify_firebase_identity(request)
    if error:
        return Response({"error": error[0]}, status=error[1])

    email = (claims.get("email") or "").strip().lower()
    username_from_claim = (claims.get("name") or "").strip() or "admin"
    mobile = claims.get("phone_number", "")
    con = get_db_connection()
    with con:
        cur = con.cursor()
        cur.execute("SELECT * FROM users1 WHERE firebase_uid=? OR email=?", (claims["sub"], email))
        user = cur.fetchone()

        if user and user["firebase_uid"] not in (None, "", claims["sub"]):
            return Response({"error": "This email is linked to a different verified account. Contact support."}, status=409)

        if email == ADMIN_EMAIL and ADMIN_EMAIL:
            if not user:
                cur.execute(
                    "INSERT INTO users1 (username, email, password, mobile, address, role, approved, firebase_uid) VALUES (?, ?, '', ?, 'ExchangeHub admin', 'admin', 1, ?)",
                    (username_from_claim, email, mobile, claims["sub"]),
                )
                cur.execute("SELECT * FROM users1 WHERE firebase_uid=?", (claims["sub"],))
                user = cur.fetchone()
            else:
                cur.execute("UPDATE users1 SET firebase_uid=?, role='admin', approved=1 WHERE id=?", (claims["sub"], user["id"]))
                cur.execute("SELECT * FROM users1 WHERE id=?", (user["id"],))
                user = cur.fetchone()
        elif user and user["role"] == "admin":
            cur.execute("UPDATE users1 SET role='user' WHERE id=?", (user["id"],))
            return Response({"error": "Admin access is no longer assigned to this account."}, status=403)

        if not user:
            return Response({"error": "Profile not found. Complete registration first."}, status=404)

        if user["firebase_uid"] in (None, ""):
            cur.execute("UPDATE users1 SET firebase_uid=? WHERE id=?", (claims["sub"], user["id"]))
            cur.execute("SELECT * FROM users1 WHERE id=?", (user["id"],))
            user = cur.fetchone()

        if user["role"] != "admin" and user["approved"] == 0:
            return Response({"error": "Your profile is waiting for admin approval."}, status=403)

    return Response({"success": "Sign-in verified.", "role": user["role"], "username": user["username"]})


# ================= USER DETAILS =================
@api_view(["GET"])
@firebase_authenticated()
def user_details_api(request):
    username = request.GET.get("username")

    con = get_db_connection()
    with con:
        cur = con.cursor()
        cur.execute("SELECT * FROM users1 WHERE username=?", (username,))
        user = cur.fetchone()

    if not user:
        return Response({"error": "User not found"}, status=404)

    user_data = dict(user)
    user_data.pop("password", None)
    user_data["profile_image"] = resolve_image_url(user_data.get("profile_image"))
    return Response({"user": user_data})


@api_view(["POST"])
@firebase_authenticated()
def update_profile_api(request):
    username = request.data.get("username")
    email = (request.firebase_claims.get("email") or "").strip().lower()
    mobile = request.firebase_claims.get("phone_number", "")
    submitted_email = (request.data.get("email") or "").strip().lower()
    submitted_mobile = re.sub(r"[\s()-]", "", request.data.get("mobile") or "")
    address = (request.data.get("address") or "").strip()
    uploaded_image = request.FILES.get("profile_image")

    if not username or not all([email, mobile, address]):
        return Response({"error": "Email, mobile, and address are required"}, status=400)
    if submitted_email != email or submitted_mobile != mobile:
        return Response({"error": "Email and phone can only change after verification."}, status=400)

    if uploaded_image:
        extension = os.path.splitext(uploaded_image.name)[1].lower()
        allowed_types = {
            "image/jpeg": {".jpg", ".jpeg"},
            "image/png": {".png"},
            "image/webp": {".webp"},
        }
        if extension not in allowed_types.get(uploaded_image.content_type, set()):
            return Response({"error": "Upload a JPG, PNG, or WebP profile photo"}, status=400)
        if uploaded_image.size > 5 * 1024 * 1024:
            return Response({"error": "Profile photo must be 5 MB or smaller"}, status=400)

    con = get_db_connection()
    with con:
        cur = con.cursor()
        cur.execute("SELECT id, profile_image FROM users1 WHERE username=?", (username,))
        user = cur.fetchone()
        if not user:
            return Response({"error": "User not found"}, status=404)

        cur.execute("SELECT id FROM users1 WHERE email=? AND id != ?", (email, user["id"]))
        if cur.fetchone():
            return Response({"error": "Email is already in use"}, status=409)

        cur.execute("SELECT id FROM users1 WHERE mobile=? AND id != ?", (mobile, user["id"]))
        if cur.fetchone():
            return Response({"error": "Mobile number is already in use"}, status=409)

        profile_image = user["profile_image"] or ""
        if uploaded_image:
            try:
                profile_image = save_uploaded_image(uploaded_image, "profiles")
            except StorageConfigurationError as exc:
                return Response({"error": str(exc)}, status=503)

        cur.execute(
            "UPDATE users1 SET email=?, mobile=?, address=?, profile_image=? WHERE id=?",
            (email, mobile, address, profile_image, user["id"])
        )
        con.commit()

    return Response({
        "success": "Profile updated",
        "user": {
            "username": username,
            "email": email,
            "mobile": mobile,
            "address": address,
            "profile_image": resolve_image_url(profile_image),
        },
    })


# ================= ADMIN – VIEW PENDING USERS =================
@api_view(["GET"])
@firebase_authenticated(required_role="admin")
def admin_users_api(request):
    con = get_db_connection()
    with con:
        cur = con.cursor()
        cur.execute(
            """
            SELECT username, email, mobile, approved
            FROM users1
            WHERE role='user'
            """
        )
        users = [dict(row) for row in cur.fetchall()]

    return Response({"users": users})


# ================= ADMIN – APPROVE USER =================
@api_view(["POST"])
@firebase_authenticated(required_role="admin")
def approve_user_api(request):
    username = request.data.get("username")

    con = get_db_connection()
    with con:
        cur = con.cursor()
        cur.execute("UPDATE users1 SET approved=1 WHERE username=?", (username,))
        con.commit()

    return Response({"success": "User approved"})


# ================= USER – ADD ITEM =================
@api_view(["POST"])
@firebase_authenticated()
def add_item_api(request):
    username = request.data.get("username")
    item_name = request.data.get("item_name")
    description = request.data.get("description")
    item_price = request.data.get("item_price")
    listing_type = request.data.get("listing_type", "sale")
    late_fee_per_day = request.data.get("late_fee_per_day", 0)
    uploaded_image = request.FILES.get("image")

    if not all([username, item_name, description, item_price]):
        return Response({"error": "All fields are required"}, status=400)
    if listing_type not in {"sale", "rent"}:
        return Response({"error": "Choose sale or rent for this listing"}, status=400)

    try:
        item_price = float(item_price)
    except (TypeError, ValueError):
        return Response({"error": "Price must be a valid number"}, status=400)

    try:
        late_fee_per_day = float(late_fee_per_day)
    except (TypeError, ValueError):
        return Response({"error": "Late fee must be a valid amount"}, status=400)
    if listing_type == "rent" and late_fee_per_day <= 0:
        return Response({"error": "Set a positive late fee per overdue day"}, status=400)
    if listing_type == "sale":
        late_fee_per_day = 0

    if not uploaded_image:
        return Response({
            "error": "Upload an item photo so we can check it for prohibited items and verify it matches the item name."
        }, status=400)

    try:
        image_analysis = detect_prohibited_items(uploaded_image)
    except ValueError as exc:
        return Response({"error": str(exc)}, status=400)
    except VisionConfigurationError as exc:
        return Response({
            "error": str(exc),
            "image_check": "screening_unavailable",
        }, status=503)
    except VisionServiceError as exc:
        return Response({"error": str(exc)}, status=503)

    prohibited_items = image_analysis["prohibited_items"]
    if prohibited_items:
        labels = ", ".join(item["label"] for item in prohibited_items)
        return Response({
            "error": f"This photo appears to show a prohibited item ({labels}). It cannot be listed.",
            "prohibited_items": prohibited_items,
        }, status=400)

    image_labels = image_analysis["labels"]
    if not item_name_matches_image(item_name, image_labels):
        return Response({
            "error": "The item and it's image is not matched",
            "image_check": "name_mismatch",
            "detected_labels": image_labels,
        }, status=400)
    try:
        image_url = save_uploaded_image(uploaded_image)
    except StorageConfigurationError as exc:
        return Response({"error": str(exc)}, status=503)

    con = get_db_connection()
    with con:
        cur = con.cursor()
        cur.execute("SELECT id FROM users1 WHERE username=?", (username,))
        user = cur.fetchone()

        if not user:
            return Response({"error": "User not found"}, status=404)

        cur.execute(
            "INSERT INTO items (user_id, item_name, description, price, image_url, listing_type, late_fee_per_day) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (user["id"], item_name, description, item_price, image_url, listing_type, late_fee_per_day)
        )
        con.commit()

    return Response({
        "success": "Item added successfully",
        "image_check": "passed",
    })


# ================= USER – VIEW ITEMS =================
@api_view(["GET"])
def view_items_api(request):
    username = request.GET.get("username")

    con = get_db_connection()
    with con:
        cur = con.cursor()
        cur.execute(
            """
            SELECT items.id, item_name, description, price, image_url, listing_type, late_fee_per_day, username
            FROM items
            JOIN users1 ON items.user_id = users1.id
            WHERE items.status='active'
            """,
        )
        items = [dict(row) for row in cur.fetchall()]

    if username:
        items = [item for item in items if item["username"] != username]

    for item in items:
        item["image_url"] = resolve_image_url(item.get("image_url"))

    return Response({"items": items})


# ================= ADMIN – REMOVE ITEM =================
@api_view(["POST"])
@firebase_authenticated(required_role="admin")
def remove_item_api(request):
    item_id = request.data.get("item_id")

    if not item_id:
        return Response({"error": "Item ID required"})

    con = get_db_connection()
    with con:
        cur = con.cursor()
        cur.execute("UPDATE items SET status='removed' WHERE id=?", (item_id,))
        con.commit()

    return Response({"success": "Item removed"})


@api_view(["GET"])
@firebase_authenticated()
def user_my_items_api(request):
    username = request.GET.get("username")

    if not username:
        return Response({"error": "Username required"})

    con = get_db_connection()
    with con:
        cur = con.cursor()
        cur.execute(
            """
            SELECT items.id, item_name, description, price, image_url, listing_type, late_fee_per_day, status
            FROM items
            JOIN users1 ON items.user_id = users1.id
            WHERE users1.username=?
            """,
            (username,)
        )
        items = [dict(row) for row in cur.fetchall()]

    for item in items:
        item["image_url"] = resolve_image_url(item.get("image_url"))

    return Response({"items": items})


@api_view(["POST"])
@firebase_authenticated()
def request_item_api(request):
    username = request.data.get("username")
    item_id = request.data.get("item_id")
    rental_days = request.data.get("rental_days")

    if not username or not item_id:
        return Response({"error": "Invalid request"}, status=400)

    try:
        item_id = int(item_id)
    except (TypeError, ValueError):
        return Response({"error": "Invalid item id"}, status=400)

    con = get_db_connection()
    with con:
        cur = con.cursor()

        cur.execute("SELECT id FROM users1 WHERE username=?", (username,))
        requester = cur.fetchone()

        cur.execute("SELECT id, user_id, listing_type FROM items WHERE id=?", (item_id,))
        item = cur.fetchone()

        if not requester or not item:
            return Response({"error": "Invalid request"}, status=404)

        if item["user_id"] == requester["id"]:
            return Response({"error": "You cannot request your own item"}, status=400)

        if item["listing_type"] == "rent":
            try:
                rental_days = int(rental_days)
            except (TypeError, ValueError):
                return Response({"error": "Enter the number of rental days"}, status=400)
            if rental_days < 1:
                return Response({"error": "Rental must be for at least one day"}, status=400)
        else:
            rental_days = None

        cur.execute(
            "SELECT id FROM item_requests WHERE item_id=? AND requester_id=?",
            (item_id, requester["id"])
        )
        if cur.fetchone():
            return Response({"error": "Already requested"}, status=409)

        cur.execute(
            "INSERT INTO item_requests (item_id, requester_id, owner_id, rental_days) VALUES (?, ?, ?, ?)",
            (item_id, requester["id"], item["user_id"], rental_days)
        )
        con.commit()

    return Response({"success": "Item request sent"})


@api_view(["GET"])
@firebase_authenticated()
def view_item_requests_api(request):
    username = request.GET.get("username")

    con = get_db_connection()
    with con:
        cur = con.cursor()

        cur.execute("SELECT id FROM users1 WHERE username=?", (username,))
        owner = cur.fetchone()
        if not owner:
            return Response({"requests": []})

        cur.execute(
            """
                 SELECT r.id, i.item_name, i.price, i.listing_type, i.late_fee_per_day,
                     r.rental_days, r.approved_at, r.returned_at, r.late_fee_status,
                     CASE WHEN i.listing_type='rent' THEN i.price * r.rental_days ELSE i.price END AS total_price,
                     u.username AS requester, r.status, r.payment_status
            FROM item_requests r
            JOIN items i ON r.item_id = i.id
            JOIN users1 u ON r.requester_id = u.id
            WHERE r.owner_id = ?
            """,
            (owner["id"],)
        )
        requests = [rental_fee_summary(row) for row in cur.fetchall()]

    return Response({"requests": requests})


@api_view(["POST"])
@firebase_authenticated()
def update_item_request_api(request):
    request_id = request.data.get("request_id")
    status = request.data.get("status")
    username = request.data.get("username")

    if not request_id or not status or not username:
        return Response({"error": "Request ID, username, and status are required"}, status=400)

    valid_statuses = {"pending", "approved", "rejected"}
    if status not in valid_statuses:
        return Response({"error": "Invalid status"}, status=400)

    con = get_db_connection()
    with con:
        cur = con.cursor()
        cur.execute("SELECT id FROM users1 WHERE username=?", (username,))
        actor = cur.fetchone()
        cur.execute("SELECT owner_id, status FROM item_requests WHERE id=?", (request_id,))
        item_request = cur.fetchone()
        if not actor or not item_request:
            return Response({"error": "Request or user not found"}, status=404)
        if actor["id"] != item_request["owner_id"]:
            return Response({"error": "Only the owner can update this request"}, status=403)
        if item_request["status"] != "pending":
            return Response({"error": "Only pending requests can be updated"}, status=409)

        cur.execute(
            "UPDATE item_requests SET status=?, approved_at=CASE WHEN ?='approved' THEN CURRENT_TIMESTAMP ELSE approved_at END WHERE id=?",
            (status, status, request_id),
        )
        con.commit()

    return Response({"success": f"Request {status}"})


@api_view(["POST"])
@firebase_authenticated()
def update_payment_status_api(request):
    request_id = request.data.get("request_id")
    username = request.data.get("username")
    action = request.data.get("action")

    if not request_id or not username or action not in {"paid", "received"}:
        return Response({"error": "Request, username, and valid action are required"}, status=400)

    con = get_db_connection()
    with con:
        cur = con.cursor()
        cur.execute("SELECT id FROM users1 WHERE username=?", (username,))
        actor = cur.fetchone()
        cur.execute(
            "SELECT requester_id, owner_id, status, payment_status FROM item_requests WHERE id=?",
            (request_id,)
        )
        payment_request = cur.fetchone()

        if not actor or not payment_request:
            return Response({"error": "Request or user not found"}, status=404)
        if payment_request["status"] != "approved":
            return Response({"error": "Payment is only available for approved requests"}, status=409)

        if action == "paid":
            if actor["id"] != payment_request["requester_id"]:
                return Response({"error": "Only the requester can mark payment as paid"}, status=403)
            if payment_request["payment_status"] != "unpaid":
                return Response({"error": "Payment has already been updated"}, status=409)
        else:
            if actor["id"] != payment_request["owner_id"]:
                return Response({"error": "Only the owner can confirm payment"}, status=403)
            if payment_request["payment_status"] != "paid":
                return Response({"error": "The requester must mark payment as paid first"}, status=409)

        cur.execute(
            "UPDATE item_requests SET payment_status=? WHERE id=?",
            (action, request_id)
        )
        con.commit()

    return Response({"success": "Payment status updated", "payment_status": action})


@api_view(["POST"])
@firebase_authenticated()
def mark_rental_returned_api(request):
    request_id = request.data.get("request_id")
    username = request.data.get("username")
    if not request_id or not username:
        return Response({"error": "Request ID and username are required"}, status=400)

    con = get_db_connection()
    with con:
        cur = con.cursor()
        cur.execute("SELECT id FROM users1 WHERE username=?", (username,))
        actor = cur.fetchone()
        cur.execute(
            """
            SELECT r.owner_id, r.status, r.returned_at, i.listing_type
            FROM item_requests r JOIN items i ON r.item_id=i.id
            WHERE r.id=?
            """,
            (request_id,),
        )
        rental = cur.fetchone()
        if not actor or not rental:
            return Response({"error": "Request or user not found"}, status=404)
        if actor["id"] != rental["owner_id"]:
            return Response({"error": "Only the owner can confirm an item return"}, status=403)
        if rental["listing_type"] != "rent" or rental["status"] != "approved":
            return Response({"error": "Only approved rental requests can be returned"}, status=409)
        if rental["returned_at"]:
            return Response({"error": "This rental has already been marked returned"}, status=409)

        cur.execute("UPDATE item_requests SET returned_at=CURRENT_TIMESTAMP WHERE id=?", (request_id,))
        con.commit()

    return Response({"success": "Rental return recorded"})


@api_view(["POST"])
@firebase_authenticated()
def update_late_fee_status_api(request):
    request_id = request.data.get("request_id")
    username = request.data.get("username")
    action = request.data.get("action")
    if not request_id or not username or action not in {"paid", "received"}:
        return Response({"error": "Request, username, and valid action are required"}, status=400)

    con = get_db_connection()
    with con:
        cur = con.cursor()
        cur.execute("SELECT id FROM users1 WHERE username=?", (username,))
        actor = cur.fetchone()
        cur.execute(
            """
            SELECT r.requester_id, r.owner_id, r.status, r.returned_at, r.late_fee_status,
                   r.rental_days, r.approved_at, i.listing_type, i.late_fee_per_day
            FROM item_requests r JOIN items i ON r.item_id=i.id
            WHERE r.id=?
            """,
            (request_id,),
        )
        fee_request = cur.fetchone()
        if not actor or not fee_request:
            return Response({"error": "Request or user not found"}, status=404)
        if fee_request["status"] != "approved" or fee_request["listing_type"] != "rent" or not fee_request["returned_at"]:
            return Response({"error": "Late fees are settled after an approved rental is returned"}, status=409)
        if rental_fee_summary(fee_request)["late_fee_amount"] <= 0:
            return Response({"error": "No late fee is due for this rental"}, status=409)

        if action == "paid":
            if actor["id"] != fee_request["requester_id"]:
                return Response({"error": "Only the renter can mark a late fee paid"}, status=403)
            if fee_request["late_fee_status"] != "unpaid":
                return Response({"error": "Late fee has already been updated"}, status=409)
        else:
            if actor["id"] != fee_request["owner_id"]:
                return Response({"error": "Only the owner can confirm the late fee"}, status=403)
            if fee_request["late_fee_status"] != "paid":
                return Response({"error": "The renter must mark the late fee paid first"}, status=409)

        cur.execute("UPDATE item_requests SET late_fee_status=? WHERE id=?", (action, request_id))
        con.commit()

    return Response({"success": "Late fee status updated", "late_fee_status": action})


@api_view(["GET"])
@firebase_authenticated()
def chat_conversations_api(request):
    username = request.GET.get("username")
    if not username:
        return Response({"error": "Username required"}, status=400)

    con = get_db_connection()
    with con:
        cur = con.cursor()
        cur.execute("SELECT id FROM users1 WHERE username=?", (username,))
        user = cur.fetchone()
        if not user:
            return Response({"error": "User not found"}, status=404)

        cur.execute(
            """
            SELECT r.id AS request_id, i.item_name,
                   CASE WHEN r.owner_id=? THEN requester.username ELSE owner.username END AS other_user,
                   (SELECT message FROM chat_messages WHERE request_id=r.id ORDER BY id DESC LIMIT 1) AS latest_message,
                   (SELECT created_at FROM chat_messages WHERE request_id=r.id ORDER BY id DESC LIMIT 1) AS last_message_at
            FROM item_requests r
            JOIN items i ON r.item_id=i.id
            JOIN users1 requester ON r.requester_id=requester.id
            JOIN users1 owner ON r.owner_id=owner.id
            WHERE r.status='approved' AND (r.owner_id=? OR r.requester_id=?)
            ORDER BY COALESCE(last_message_at, r.created_at) DESC
            """,
            (user["id"], user["id"], user["id"]),
        )
        conversations = [dict(row) for row in cur.fetchall()]

    return Response({"conversations": conversations})


@api_view(["GET"])
@firebase_authenticated(required_role="admin")
def admin_chat_conversations_api(request):
    user = request.auth_user
    con = get_db_connection()
    with con:
        cur = con.cursor()
        cur.execute(
            """
            SELECT r.id AS request_id, i.item_name,
                   requester.username AS requester,
                   owner.username AS owner,
                   (SELECT message FROM chat_messages WHERE request_id=r.id ORDER BY id DESC LIMIT 1) AS latest_message,
                   (SELECT created_at FROM chat_messages WHERE request_id=r.id ORDER BY id DESC LIMIT 1) AS last_message_at
            FROM item_requests r
            JOIN items i ON r.item_id=i.id
            JOIN users1 requester ON r.requester_id=requester.id
            JOIN users1 owner ON r.owner_id=owner.id
            WHERE r.status='approved'
            ORDER BY COALESCE(last_message_at, r.created_at) DESC
            """
        )
        conversations = [dict(row) for row in cur.fetchall()]

    return Response({"conversations": conversations})


@api_view(["GET", "POST"])
@firebase_authenticated()
def chat_messages_api(request):
    user = request.auth_user
    request_id = request.data.get("request_id") if request.method == "POST" else request.GET.get("request_id")
    if not request_id:
        return Response({"error": "Request ID is required"}, status=400)

    con = get_db_connection()
    with con:
        cur = con.cursor()
        cur.execute(
            "SELECT requester_id, owner_id, status FROM item_requests WHERE id=?",
            (request_id,),
        )
        exchange = cur.fetchone()

        if not exchange:
            return Response({"error": "Conversation not found"}, status=404)
        is_admin_read = (
            user["role"] == "admin"
            and request.method == "GET"
        )
        if request.method == "POST" and user["role"] == "admin":
            return Response({"error": "Admins can view chats but cannot send messages"}, status=403)
        if not is_admin_read and user["id"] not in {exchange["requester_id"], exchange["owner_id"]}:
            return Response({"error": "You are not part of this conversation"}, status=403)
        if exchange["status"] != "approved":
            return Response({"error": "Chat is available only for approved requests"}, status=409)

        if request.method == "POST":
            message = (request.data.get("message") or "").strip()
            if not message:
                return Response({"error": "Message cannot be empty"}, status=400)
            if len(message) > 2000:
                return Response({"error": "Message must be 2000 characters or fewer"}, status=400)

            cur.execute(
                "INSERT INTO chat_messages (request_id, sender_id, message) VALUES (?, ?, ?)",
                (request_id, user["id"], message),
            )
            con.commit()

        cur.execute(
            """
            SELECT m.id, m.message, m.created_at, u.username AS sender
            FROM chat_messages m
            JOIN users1 u ON m.sender_id=u.id
            WHERE m.request_id=?
            ORDER BY m.id
            """,
            (request_id,),
        )
        messages = [dict(row) for row in cur.fetchall()]

    return Response({"messages": messages})


@api_view(["GET"])
@firebase_authenticated(required_role="admin")
def admin_items_api(request):
    con = get_db_connection()
    with con:
        cur = con.cursor()
        cur.execute(
            """
                     SELECT items.id,
                   items.item_name,
                   items.description,
                   items.price,
                     items.listing_type,
                         items.late_fee_per_day,
                   items.image_url,
                   items.status,
                   users1.username
            FROM items
            JOIN users1 ON items.user_id = users1.id
            """
        )
        items = [dict(row) for row in cur.fetchall()]

    for item in items:
        item["image_url"] = resolve_image_url(item.get("image_url"))

    return Response({"items": items})


@api_view(["GET"])
@firebase_authenticated()
def user_requested_items_api(request):
    username = request.GET.get("username")

    if not username:
        return Response({"error": "Username required"}, status=400)

    con = get_db_connection()
    with con:
        cur = con.cursor()

        cur.execute("SELECT id FROM users1 WHERE username=?", (username,))
        requester = cur.fetchone()

        if not requester:
            return Response({"items": []})

        cur.execute(
            """
            SELECT
                r.id AS request_id,
                i.id AS item_id,
                i.item_name,
                i.price,
                i.listing_type,
                i.late_fee_per_day,
                r.rental_days,
                r.approved_at,
                r.returned_at,
                r.late_fee_status,
                CASE WHEN i.listing_type='rent' THEN i.price * r.rental_days ELSE i.price END AS total_price,
                r.status,
                r.payment_status,
                u.username AS owner,
                CASE WHEN r.status='approved' THEN u.mobile ELSE NULL END AS owner_mobile,
                CASE WHEN r.status='approved' THEN u.address ELSE NULL END AS owner_address
            FROM item_requests r
            JOIN items i ON r.item_id = i.id
            JOIN users1 u ON r.owner_id = u.id
            WHERE r.requester_id = ?
            """,
            (requester["id"],)
        )
        items = [rental_fee_summary(row) for row in cur.fetchall()]

    return Response({"items": items})


@api_view(["GET"])
def health_check_api(request):
    return Response({"status": "ok", "service": "ExchangeHub backend"})
