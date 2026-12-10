"""Allowlisted JSON logging: omit raw messages, paths, headers, bodies and exception text."""
from datetime import datetime, timezone
import json
import logging
import re
import time

from starlette.types import ASGIApp, Message, Receive, Scope, Send

LOGGER = logging.getLogger("linqo.api")
EVENTS = {"application_started", "application_stopped", "request_completed", "request_failed"}
METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS", "TRACE", "CONNECT"}


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        event = getattr(record, "event", "runtime_log")
        value = {"timestamp": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
                 "level": record.levelname,
                 "logger": record.name if record.name in {"linqo.api", "uvicorn", "uvicorn.error", "uvicorn.access"} else "runtime",
                 "event": event if isinstance(event, str) and event in EVENTS else "runtime_log"}
        identity = getattr(record, "instance_id", None)
        if isinstance(identity, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", identity):
            value["instance_id"] = identity
        method = getattr(record, "method", None)
        if isinstance(method, str) and (method in METHODS or method == "OTHER"):
            value["method"] = method
        status = getattr(record, "status_code", None)
        if isinstance(status, int) and 100 <= status <= 599:
            value["status_code"] = status
        duration = getattr(record, "duration_ms", None)
        if isinstance(duration, (float, int)) and 0 <= duration < 1e12:
            value["duration_ms"] = round(duration, 3)
        error_type = getattr(record, "error_type", None)
        if record.exc_info and record.exc_info[0]:
            error_type = record.exc_info[0].__name__
        if isinstance(error_type, str) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,63}", error_type):
            value["error_type"] = error_type
        return json.dumps(value, sort_keys=True, allow_nan=False)


class RequestLoggingMiddleware:
    def __init__(self, app: ASGIApp, instance_id: str):
        self.app = app
        self.instance_id = instance_id

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = time.perf_counter()
        status = 500
        method = scope.get("method", "OTHER")
        method = method if method in METHODS else "OTHER"

        async def observed_send(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                headers = list(message.get("headers", []))
                headers = [(k,v) for k,v in headers if k.lower() != b"x-served-by"]
                headers.append((b"x-served-by",self.instance_id.encode("ascii")))
                message = {**message,"headers":headers}
            await send(message)

        try:
            await self.app(scope, receive, observed_send)
        except Exception as error:
            LOGGER.error("request_failed", extra={"event": "request_failed", "instance_id": self.instance_id,
                         "method": method, "status_code": status, "error_type": type(error).__name__,
                         "duration_ms": (time.perf_counter() - started) * 1000})
            raise
        else:
            LOGGER.info("request_completed", extra={"event": "request_completed", "instance_id": self.instance_id,
                        "method": method, "status_code": status,
                        "duration_ms": (time.perf_counter() - started) * 1000})
