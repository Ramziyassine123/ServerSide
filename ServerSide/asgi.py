"""
ASGI config for ServerSide project
"""

import os
from django.core.asgi import get_asgi_application
from channels.routing import ProtocolTypeRouter, URLRouter
from channels.middleware import BaseMiddleware
from websocket_alerts.routing import websocket_urlpatterns

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'ServerSide.settings')


# Simple middleware that doesn't require authentication
class NoAuthMiddleware(BaseMiddleware):
    """Middleware that allows all WebSocket connections without authentication"""

    async def __call__(self, scope, receive, send):
        return await super().__call__(scope, receive, send)


application = ProtocolTypeRouter({
    "http": get_asgi_application(),
    "websocket": NoAuthMiddleware(
        URLRouter(
            websocket_urlpatterns
        )
    ),
})
