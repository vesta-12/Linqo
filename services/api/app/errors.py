"""Stable public errors, with no underlying dependency diagnostics."""
from fastapi.responses import JSONResponse

class ApiError(Exception):
    def __init__(self, status, code, message):
        self.status, self.code, self.message = status, code, message

def error_response(identity, status, code, message):
    headers = {"X-Served-By": identity, "Cache-Control": "no-store"}
    if status == 503:
        headers["Retry-After"] = "2"
    return JSONResponse({"error":{"code":code,"message":message},"served_by":identity},
                        status_code=status, headers=headers)
