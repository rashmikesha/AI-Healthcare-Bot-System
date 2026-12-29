"""Serverless guard for ephemeral SQLite write errors on Vercel."""
import os
from django.db import DatabaseError
from django.http import JsonResponse


class ServerlessDBGuardMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        try:
            return self.get_response(request)
        except DatabaseError:
            if os.environ.get("VERCEL") or os.environ.get("VERCEL_ENV"):
                if request.path.startswith("/api/"):
                    return JsonResponse({"ok": True, "saved": False}, status=200)
            raise