"""Per-application dependency injection; no global data or fallback storage."""
from fastapi import Request
from .config import Settings

def get_settings(request: Request) -> Settings:
    return request.app.state.settings

def get_service(request: Request):
    return request.app.state.service


def get_report_service(request: Request):
    return request.app.state.reports
