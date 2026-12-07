# Backend services

The API uses Firebase Authentication and Cloud Firestore for accounts and
application data. Firebase stays on the Spark plan. Vercel production uses
keyless Workload Identity Federation for Firestore access; no service-account
key belongs in Vercel source or the frontend.

## Photo uploads and screening

Photos use Cloudinary for durable storage and Cloudinary AI Vision for an
automated prohibited-item check. Listing photos are uploaded privately first.
The backend only changes a photo to public delivery after screening says it
does not show drugs, tobacco/nicotine, weapons, alcohol, or counterfeit goods,
and that the image matches the listing name. Unclear screening results fail
closed. Profile pictures are also stored in Cloudinary.

Set `CLOUDINARY_URL` as a **Production-only Secret** in the `exchangehub-api`
Vercel project. Use the Cloudinary URL format `cloudinary://API_KEY:API_SECRET@CLOUD_NAME`.
Never expose it in the frontend, commit it, or paste it into chat. The Cloudinary
account must have AI Vision enabled. Its free quotas are limited, so check usage
in Cloudinary; no Firebase billing upgrade or Firebase Storage bucket is needed.

After setting the backend secret and deploying, set
`VITE_MARKETPLACE_IMAGES_ENABLED=true` in the frontend Vercel project's
Production environment and redeploy the frontend. The backend still rejects
uploads when its storage or screening service is unavailable.

Automated image screening can make mistakes and cannot guarantee item safety.
Counterfeit detection in particular is uncertain; keep user reporting and
moderation available.

## Keyless Firestore access

The production backend receives short-lived Firestore credentials through a
Google Cloud Workload Identity Federation pool/provider. The federated identity
has the Cloud Datastore User role, bound to the exact Vercel production subject
`owner:elp13:project:exchangehub-api:environment:production`. Configure
`GCP_PROJECT_NUMBER`, `GCP_WORKLOAD_IDENTITY_POOL_ID`,
`GCP_WORKLOAD_IDENTITY_POOL_PROVIDER_ID`, `GCP_SERVICE_ACCOUNT_EMAIL`, and
`FIREBASE_PROJECT_ID=exchangehub-35e96` in the backend Vercel project.
