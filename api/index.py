"""Vercel serverless adapter for GreenQuanta's versioned API."""
from urllib.parse import parse_qs, urlparse
from app import Handler as LocalHandler


class handler(LocalHandler):
    """Route Vercel's single `/api/index` function to the shared API handler."""

    def _restore_route(self):
        route = parse_qs(urlparse(self.path).query).get("route", [""])[0]
        if not route.startswith("/api/v1/"):
            self.send(404, {"error": "Unknown endpoint"})
            return False
        self.path = route
        return True

    def do_GET(self):
        if self._restore_route():
            return LocalHandler.do_GET(self)

    def do_POST(self):
        if self._restore_route():
            return LocalHandler.do_POST(self)

    def do_OPTIONS(self):
        return self.send(204, b"")
