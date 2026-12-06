# ExchangeHub

ExchangeHub is a community marketplace for neighbours to share, sell, or rent useful items.

## Current app layout

- `1.ExchangeHub-Frontend/` — React and Vite frontend.
- `2..ExchangeHub-Backend/` — Django API with PostgreSQL in production.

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
   `DJANGO_DEBUG=true`. Add a Vision API key to allow photo uploads.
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
   `CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS`, `DATABASE_URL`, `FIREBASE_PROJECT_ID`,
   `ADMIN_EMAIL`, `GOOGLE_CLOUD_VISION_API_KEY`, `FIREBASE_STORAGE_BUCKET`, and
   `FIREBASE_SERVICE_ACCOUNT_JSON`. Use managed PostgreSQL and a remote image bucket. Do not
   use the local SQLite file or local uploads as Vercel production storage.
3. Set the frontend's `VITE_API_URL` to the deployed backend domain, and update the backend's
   CORS/CSRF origin lists to include the deployed frontend domain. Add the frontend domain to
   Firebase Authentication authorized domains.

Phone OTP and Firebase Storage require a billing-enabled Firebase project; Cloud Vision may
also incur Google Cloud charges. This project is on the no-cost Spark plan, so phone OTP and
production photo storage are not ready yet. Enabling billing requires the account owner or a
parent/guardian to review the current pricing and limits. Keep those features disabled until
that setup is approved. Vercel deployment also needs a signed-in Vercel account and the
production database, Vision, and storage environment values above.

### Sensitive values

Never commit `.env`, `.env.local`, Django secrets, the Vision key, database URLs, or service
account JSON. Firebase's web API key and app IDs are public configuration, but authorized
domains and API restrictions should still be configured.
