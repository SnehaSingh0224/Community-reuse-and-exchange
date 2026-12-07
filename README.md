# ExchangeHub

ExchangeHub is a community marketplace for neighbours to share, sell, or rent useful items.

## Current app layout

- `1.ExchangeHub-Frontend/` — React and Vite frontend.
- `2..ExchangeHub-Backend/` — Django API backed by Cloud Firestore.

The site now uses Firebase Authentication for email/password sign-in, email verification,
password reset, and verified phone enrollment. The backend validates Firebase ID tokens and
enforces user/admin roles. Listing photos pass through Google Cloud Vision label screening;
the rules cover drugs, tobacco/nicotine, weapons, alcohol, and counterfeit goods. Automated
photo labels can miss prohibited content or flag allowed items, so this is a screening aid,
not a safety guarantee.

## Local setup

1. Copy `1.ExchangeHub-Frontend/.env.example` to `.env.local` in that folder. Its Firebase
   public values are prefilled for the registered `exchangehub-35e96` web app. Set
   `VITE_API_URL` to the backend address (for example `http://127.0.0.1:8000`).
2. Copy `2..ExchangeHub-Backend/.env.example` to `.env` in the backend folder. Set a private
   `DJANGO_SECRET_KEY`, `FIREBASE_PROJECT_ID=exchangehub-35e96`, `ADMIN_EMAIL`, and a local
   `DJANGO_DEBUG=true`. Use Application Default Credentials locally or set a server-only
   `FIREBASE_SERVICE_ACCOUNT_JSON` with Firestore access. Add a Vision API key to allow scans.
3. Install frontend packages with `npm install` and start Vite with `npm run dev`.
4. Create a Python virtual environment, install `requirements.txt`, then run
   `python manage.py runserver` from the backend folder.

The Firebase Console must have **Authentication → Sign-in method → Email/Password** enabled.
It is enabled for this project. Add `localhost` and both deployed site domains under Firebase
Authentication authorized domains before production sign-in.

## Deploying to Vercel

Create two Vercel projects from the same Git repository:

1. Frontend project root: `1.ExchangeHub-Frontend`. Vercel detects Vite; the included
   `vercel.json` sends client-side routes to `index.html`. Set `VITE_API_URL`,
   `VITE_FIREBASE_API_KEY`, `VITE_FIREBASE_AUTH_DOMAIN`, `VITE_FIREBASE_PROJECT_ID`, and
   `VITE_FIREBASE_APP_ID` in the project environment. The Firebase web config values are
   client-visible identifiers; never place private keys in frontend variables.
2. Backend project root: `2..ExchangeHub-Backend`. Vercel detects Django from `manage.py` and
   `requirements.txt`. Set `DJANGO_SECRET_KEY`, `DJANGO_DEBUG=false`, `DJANGO_ALLOWED_HOSTS`,
   `CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS`, `FIREBASE_PROJECT_ID`,
   `FIRESTORE_DATABASE=(default)`, `ADMIN_EMAIL`, `FIREBASE_SERVICE_ACCOUNT_JSON`,
   `GOOGLE_CLOUD_VISION_API_KEY`, and `FIREBASE_STORAGE_BUCKET`. Firestore is the persistent
   application database. Vercel's local filesystem is not used for production data or uploads.
3. Set the frontend's `VITE_API_URL` to the deployed backend domain, and update the backend's
   CORS/CSRF origin lists to include the deployed frontend domain. Add the frontend domain to
   Firebase Authentication authorized domains.

Phone authentication is enabled on this Spark project, with Firebase currently showing a
10-SMS-per-day quota. Registrations and sign-ins require a verified email and phone; existing
email-only accounts are prompted to link a phone on their next successful sign-in. Firebase Storage requires
a billing-enabled project (Blaze), and Cloud Vision may incur Google Cloud charges. Listing
photos stay disabled until the account owner reviews billing, creates the Storage bucket, and
enables/configures Vision. The Firestore database was created in `asia-south1` (Mumbai) with
production rules that deny client reads and writes. The backend service account must access
Firestore only from the server; never add its JSON to the frontend or repository.

### Sensitive values

Never commit `.env`, `.env.local`, Django secrets, the Vision key, or service-account JSON.
Firebase's web API key and app IDs are public configuration, but authorized
domains and API restrictions should still be configured.
