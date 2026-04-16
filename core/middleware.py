from channels.middleware import BaseMiddleware
from django.contrib.auth.models import AnonymousUser
from rest_framework_simplejwt.authentication import JWTAuthentication
from django.db import close_old_connections
from urllib.parse import parse_qs

class JWTAuthMiddleware(BaseMiddleware):

    async def __call__(self, scope, receive, send):
        close_old_connections()

        token = None
        query_string = scope.get("query_string", b"").decode()
        params = parse_qs(query_string)

        if "token" in params:
            token = params["token"][0]

        scope["user"] = AnonymousUser()

        if token:
            try:
                jwt_auth = JWTAuthentication()
                validated = jwt_auth.get_validated_token(token)
                user = jwt_auth.get_user(validated)
                scope["user"] = user
            except Exception:
                pass

        return await super().__call__(scope, receive, send)
