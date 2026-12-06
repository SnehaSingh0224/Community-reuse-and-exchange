# Backend image screening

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
