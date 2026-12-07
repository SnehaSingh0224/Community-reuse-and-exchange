from Hubapp import firestore_store


class VercelOIDCMiddleware:
    """Expose Vercel's short-lived OIDC token to Firestore's credential supplier."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        token = request.headers.get("x-vercel-oidc-token")
        context_token = firestore_store.set_vercel_oidc_token(token)
        try:
            return self.get_response(request)
        finally:
            firestore_store.reset_vercel_oidc_token(context_token)
