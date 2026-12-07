# Backend image screening

## Firebase Spark compatibility

The application can use the free Firestore database and Firebase email/password
authentication on Spark. The Vercel backend is configured for keyless OIDC
federation: Vercel receives short-lived Firestore credentials for its production
deployment, without a downloaded service-account key. Local development can use
Google Application Default Credentials. Never put a service-account key in the
frontend or source control.

Spark does not provide Firebase phone-verification SMS or access to Firebase
Storage. Signup therefore verifies email and does not collect a phone number.
Listing and profile photo uploads remain unavailable until durable image storage
and the photo-screening service are configured. Uploads fail closed when the
scanner is unavailable; do not tell members a photo was screened when it was not.
Cloud Vision setup requires billing and API enablement. Review Google's current
pricing and quotas before enabling it. These are platform limits, not Firebase
code settings.

### Vercel keyless Firestore access

Configure a Google Cloud Workload Identity Federation pool/provider for the Vercel
team `elp13`, and create a service account with only the **Cloud Datastore User**
role. Bind the exact Vercel production subject
`owner:elp13:project:exchangehub-api:environment:production` to that service
account with **Workload Identity User**. On the Vercel project, enable Secure
Backend Access (OIDC) and set `GCP_PROJECT_NUMBER`,
`GCP_WORKLOAD_IDENTITY_POOL_ID`, `GCP_WORKLOAD_IDENTITY_POOL_PROVIDER_ID`, and
`GCP_SERVICE_ACCOUNT_EMAIL`. The project ID remains
`FIREBASE_PROJECT_ID=exchangehub-35e96`.

### Keyless image storage

After the Firebase account owner enables billing and provisions a Cloud Storage
bucket, set `FIREBASE_STORAGE_BUCKET` on the backend's Vercel Production
environment. Grant the backend service account **Storage Object User** on that
bucket only. The existing Vercel OIDC exchange supplies short-lived credentials;
do not create or upload a service-account key. Uploaded listing photos receive
Firebase download tokens because listing images are intentionally public. Keep
the frontend image feature flag off until both storage and screening are ready.

Item photos are screened with Google Cloud Vision label detection before the
backend saves or lists them. A photo upload is required; external image URLs
cannot substitute for an upload, so screening cannot be skipped. The backend
checks the returned labels for drugs, tobacco/nicotine, weapons, alcohol
products, and counterfeit goods. It also requires at least one meaningful word in the
item name to match a detected image label (including a small set of common
synonyms). Listings with a
prohibited label or a name/photo mismatch are rejected with detected labels so
the seller can correct the listing and retry.

To enable photo screening, enable the Cloud Vision API on the same Google Cloud
project. The backend calls it with the existing short-lived Vercel OIDC identity
and the Cloud Vision OAuth scope; no API key or service-account key is needed.
The caller may also need `serviceusage.services.use` on the project for quota
accounting, which is granted by the **Service Usage Consumer** role.

After both backend services are verified, set `VITE_MARKETPLACE_IMAGES_ENABLED=true`
on the frontend's Vercel Production environment and redeploy. If the key is
missing or the Vision service is unavailable, the item cannot be listed.

This is an automated label-based screen, not a guarantee of safety. Vision
models can miss prohibited items or mislabel allowed ones, and label matching
can reject legitimate listings when the image labels do not identify the item
clearly. An image label model cannot reliably determine whether a branded item
is counterfeit, so moderation and reports are still needed. The prohibited
categories and matching synonyms are configured in
`Hubapp/views.py`.
