"""Enforce the existing JSON media/error contract before framework body parsing."""
import json

from fastapi.routing import APIRoute
from .errors import ApiError


def reject_nonfinite(value):
    raise ValueError("Nonfinite numbers are not JSON")


class ContractJSONRoute(APIRoute):
    def get_route_handler(self):
        original = super().get_route_handler()

        async def handler(request):
            if request.method == "POST":
                media = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
                if media != "application/json":
                    raise ApiError(422, "INVALID_REQUEST", "Content-Type must be application/json.")
                body = await request.body()
                # Preserve the agreed distinction: an absent required body is 422.
                if body:
                    try:
                        json.loads(body.decode("utf-8-sig"), parse_constant=reject_nonfinite)
                    except (UnicodeError, ValueError, RecursionError):  # deep nesting overflows the parser stack
                        raise ApiError(400, "MALFORMED_JSON", "Malformed JSON.") from None
            return await original(request)

        return handler
