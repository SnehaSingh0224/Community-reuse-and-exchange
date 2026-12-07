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
The existing Vision API scanner requires a billing-enabled Google Cloud project,
even though its first 1,000 label detections per month are priced at no charge.
These are platform limits, not Firebase code settings.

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

Item photos are screened with Google Cloud Vision label detection before the
backend saves or lists them. A photo upload is required; external image URLs
cannot substitute for an upload, so screening cannot be skipped. The backend
checks the returned labels for drugs, tobacco/nicotine, weapons, alcohol
products, and counterfeit goods. It also requires at least one meaningful word in the
item name to match a detected image label (including a small set of common
synonyms). Listings with a
prohibited label or a name/photo mismatch are rejected with detected labels so
the seller can correct the listing and retry.

To enable photo screening, enable the Cloud Vision API for a Google Cloud
project and set `GOOGLE_CLOUD_VISION_API_KEY` in the backend process environment
before starting Django, in the shell that launches the server:

```sh
export GOOGLE_CLOUD_VISION_API_KEY="your-key"
```

Restrict the key to the Cloud Vision API. Serverless egress IPs may vary, so
check your host's supported network restrictions before applying an IP allowlist.
Do not put the key in frontend code or commit it to the repository. If the key
is missing or the Vision service is unavailable, the item cannot be listed.

This is an automated label-based screen, not a guarantee of safety. Vision
models can miss prohibited items or mislabel allowed ones, and label matching
can reject legitimate listings when the image labels do not identify the item
clearly. An image label model cannot reliably determine whether a branded item
is counterfeit, so moderation and reports are still needed. The prohibited
categories and matching synonyms are configured in
`Hubapp/views.py`.
