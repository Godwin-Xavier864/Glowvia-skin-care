# skincare/asgi.py
import os
import django
from channels.routing import ProtocolTypeRouter, URLRouter
from channels.auth import AuthMiddlewareStack
from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "skincare.settings")

django.setup()

import core.routing

django_app = get_asgi_application()

application = ProtocolTypeRouter({
    "http": django_app,
    "websocket": AuthMiddlewareStack(   # ✅ REQUIRED for session auth
        URLRouter(core.routing.websocket_urlpatterns)
    ),
})
