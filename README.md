# ExchangeHub

ExchangeHub is a community marketplace for neighbours to share, sell, or rent useful items.

## Current app layout

- `1.ExchangeHub-Frontend/` — React and Vite frontend.
- `2..ExchangeHub-Backend/` — Django API backed by Cloud Firestore.

The site uses Firebase Authentication for email/password sign-in, email verification, and
password reset. A phone number is optional contact information; SMS is not part of sign-in
or account creation. Verified-email members can sign in immediately; admin approval is not
required. The backend validates Firebase ID tokens and enforces user/admin roles.
Listing photos are screened through Cloudinary AI Vision for
drugs, tobacco/nicotine, weapons, alcohol, and counterfeit goods. Automated screening can
miss prohibited content or flag allowed items, so it is a screening aid, not a safety
guarantee.

## Local setup

1. Copy `1.ExchangeHub-Frontend/.env.example` to `.env.local` in that folder. Its Firebase
   public values are prefilled for the registered `exchangehub-35e96` web app. Set
   `VITE_API_URL` to the backend address (for example `http://127.0.0.1:8000`).
2. Copy `2..ExchangeHub-Backend/.env.example` to `.env` in the backend folder. Set a private
   `DJANGO_SECRET_KEY`, `FIREBASE_PROJECT_ID=exchangehub-35e96`, `ADMIN_EMAIL`, and a local
   `DJANGO_DEBUG=true`. Configure Cloudinary with a server-only `CLOUDINARY_URL` to allow
   photo uploads and screening.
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
   `FIRESTORE_DATABASE=(default)`, `ADMIN_EMAIL`, and `CLOUDINARY_URL` (Production Secret).
   Firestore is the persistent application database; Cloudinary stores uploaded photos.
3. Set the frontend's `VITE_API_URL` to the deployed backend domain, and update the backend's
   CORS/CSRF origin lists to include the deployed frontend domain. Add the frontend domain to
   Firebase Authentication authorized domains.

Firebase remains on the Spark plan. Firestore is in `asia-south1` (Mumbai) with production
rules that deny client reads and writes. Listing photos are stored and screened by Cloudinary;
Firebase Storage and Google Cloud Vision are not used.

### Sensitive values

Never commit `.env`, `.env.local`, Django secrets, Cloudinary API secrets, or service-account JSON.
Firebase's web API key and app IDs are public configuration, but authorized
domains and API restrictions should still be configured.
