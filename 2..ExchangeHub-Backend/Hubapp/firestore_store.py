"""Small server-side Firestore repository for ExchangeHub records."""

from functools import lru_cache
import json
import os
from contextvars import ContextVar

_vercel_oidc_token = ContextVar("vercel_oidc_token", default=None)


def set_vercel_oidc_token(token):
    return _vercel_oidc_token.set(token)


def reset_vercel_oidc_token(token):
    _vercel_oidc_token.reset(token)


class _VercelSubjectTokenSupplier:
    """Supply Vercel's per-request OIDC token to Google's STS exchange."""

    def get_subject_token(self, context, request):
        from google.auth import exceptions

        token = _vercel_oidc_token.get()
        if not token:
            raise exceptions.RefreshError("No Vercel OIDC token is available for this request.")
        return token


class StoreConfigurationError(Exception):
    pass


@lru_cache(maxsize=1)
def client():
    project_id = os.environ.get("FIREBASE_PROJECT_ID", "").strip()
    if not project_id:
        raise StoreConfigurationError("Set FIREBASE_PROJECT_ID for the backend.")

    credential_json = os.environ.get("FIREBASE_SERVICE_ACCOUNT_JSON", "").strip()
    try:
        from google.cloud import firestore
        if credential_json:
            from google.oauth2 import service_account
            info = json.loads(credential_json)
            credentials = service_account.Credentials.from_service_account_info(info)
            return firestore.Client(project=project_id, credentials=credentials, database=os.environ.get("FIRESTORE_DATABASE", "(default)"))
        project_number = os.environ.get("GCP_PROJECT_NUMBER", "").strip()
        pool_id = os.environ.get("GCP_WORKLOAD_IDENTITY_POOL_ID", "").strip()
        provider_id = os.environ.get("GCP_WORKLOAD_IDENTITY_POOL_PROVIDER_ID", "").strip()
        service_account_email = os.environ.get("GCP_SERVICE_ACCOUNT_EMAIL", "").strip()
        if any([project_number, pool_id, provider_id, service_account_email]):
            if not all([project_number, pool_id, provider_id, service_account_email]):
                raise StoreConfigurationError("Complete the Vercel OIDC environment variables for Firestore access.")
            from google.auth import identity_pool

            audience = f"//iam.googleapis.com/projects/{project_number}/locations/global/workloadIdentityPools/{pool_id}/providers/{provider_id}"
            credentials = identity_pool.Credentials(
                audience=audience,
                subject_token_type="urn:ietf:params:oauth:token-type:jwt",
                subject_token_supplier=_VercelSubjectTokenSupplier(),
                service_account_impersonation_url=(
                    f"https://iamcredentials.googleapis.com/v1/projects/-/serviceAccounts/"
                    f"{service_account_email}:generateAccessToken"
                ),
                scopes=["https://www.googleapis.com/auth/cloud-platform"],
            )
            return firestore.Client(project=project_id, credentials=credentials, database=os.environ.get("FIRESTORE_DATABASE", "(default)"))
        return firestore.Client(project=project_id, database=os.environ.get("FIRESTORE_DATABASE", "(default)"))
    except StoreConfigurationError:
        raise
    except (ValueError, TypeError, KeyError) as exc:
        raise StoreConfigurationError("FIREBASE_SERVICE_ACCOUNT_JSON is not valid service-account JSON.") from exc
    except Exception as exc:
        raise StoreConfigurationError("The backend needs a Firebase service account with Firestore access.") from exc


def _record(snapshot):
    if not snapshot or not snapshot.exists:
        return None
    data = snapshot.to_dict() or {}
    data.setdefault("_doc_id", snapshot.id)
    return data


def get(collection, document_id):
    return _record(client().collection(collection).document(str(document_id)).get())


def all_records(collection):
    return [_record(snapshot) for snapshot in client().collection(collection).stream()]


def find(collection, field, value):
    matches = client().collection(collection).where(field, "==", value).limit(1).stream()
    return next((_record(snapshot) for snapshot in matches), None)


def find_all(collection, field, value):
    return [_record(snapshot) for snapshot in client().collection(collection).where(field, "==", value).stream()]


def save(collection, document_id, data, merge=False):
    client().collection(collection).document(str(document_id)).set(data, merge=merge)
    return {**data, "_doc_id": str(document_id)}


def update(collection, document_id, data):
    client().collection(collection).document(str(document_id)).update(data)


def next_id(collection):
    from google.cloud import firestore

    db = client()
    counter = db.collection("_counters").document(collection)
    transaction = db.transaction()

    @firestore.transactional
    def increment(tx):
        snapshot = counter.get(transaction=tx)
        next_value = int((snapshot.to_dict() or {}).get("value", 0)) + 1 if snapshot.exists else 1
        tx.set(counter, {"value": next_value})
        return next_value

    return increment(transaction)


def create_user(data):
    """Reserve username, email, and phone atomically before creating the profile."""
    from google.cloud import firestore

    db = client()
    uid = data["firebase_uid"]
    user_ref = db.collection("users1").document(uid)
    key_values = [
        ("username", (data.get("username") or "").strip().casefold()),
        ("email", (data.get("email") or "").strip().casefold()),
    ]
    if data.get("mobile"):
        key_values.append(("mobile", data["mobile"]))
    unique_refs = [db.collection("_unique").document(f"{kind}:{value}") for kind, value in key_values]
    counter_ref = db.collection("_counters").document("users1")
    transaction = db.transaction()

    @firestore.transactional
    def reserve(tx):
        existing_profile = user_ref.get(transaction=tx)
        if existing_profile.exists:
            return "profile"
        for ref in unique_refs:
            if ref.get(transaction=tx).exists:
                return "duplicate"
        counter = counter_ref.get(transaction=tx)
        user_id = int((counter.to_dict() or {}).get("value", 0)) + 1 if counter.exists else 1
        tx.set(counter_ref, {"value": user_id})
        tx.set(user_ref, {**data, "id": user_id})
        for ref, (kind, value) in zip(unique_refs, key_values):
            tx.set(ref, {"uid": uid, "kind": kind, "value": value})
        return "created"

    return reserve(transaction)
