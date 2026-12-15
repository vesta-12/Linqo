"""HTTP probes against local aiohttp servers (no Docker, no external network)."""
import asyncio

import pytest
from aiohttp import web

from monitoring.probes import MAX_BODY_BYTES, ApiProbe, HttpClient, NginxProbe, ServiceProbe, WorkerProbe, run_probe
from monitoring_support import dropping_server, hang, json_handler, serve

TIMEOUT = 0.5
WORKER_OK = {"status": "ready", "checks": {"clicks_consumer": True, "reports_consumer": True, "mongodb": True}}


def run(scenario):
    async def wrapper():
        http = HttpClient()
        try:
            return await scenario(http)
        finally:
            await http.close()

    return asyncio.run(wrapper())


def observe(probe_factory, routes, timeout=TIMEOUT):
    async def scenario(http):
        async with serve(routes) as url:
            return await run_probe(probe_factory(http, url), timeout)

    return run(scenario)


def api(name="api-1"):
    return lambda http, url: ApiProbe(http, name, url)


def alive(name="api-1"):
    return json_handler({"status": "alive", "served_by": name})


# ---------------------------------------------------------------- nginx


def nginx_routes(**extra):
    routes = {
        "/nginx-healthz": json_handler({}),
        "/healthz": json_handler({"status": "alive"}),
        "/": html_handler("<html>app</html>"),
    }
    return routes | extra


def html_handler(text, status=200):
    async def handle(request):
        return web.Response(text=text, status=status, content_type="text/html")

    return handle


def test_nginx_healthy():
    result = observe(lambda http, url: NginxProbe(http, url), nginx_routes())
    assert (result.status, result.error, result.details) == (
        "up",
        None,
        {"routes_to_api": True, "routes_to_frontend": True},
    )


def test_nginx_dead_frontend_is_degraded():
    routes = nginx_routes(**{"/": html_handler("bad gateway", 502)})
    result = observe(lambda http, url: NginxProbe(http, url), routes)
    assert (result.status, result.error, result.details) == (
        "degraded",
        "check_failed",
        {"routes_to_api": True, "routes_to_frontend": False},
    )


def test_nginx_frontend_timeout_is_degraded_and_keeps_details():
    routes = nginx_routes(**{"/": hang})
    result = observe(lambda http, url: NginxProbe(http, url), routes, timeout=0.3)
    assert (result.status, result.error, result.details) == (
        "degraded",
        "timeout",
        {"routes_to_api": True, "routes_to_frontend": False},
    )


def test_nginx_large_frontend_page_still_counts_as_up():
    routes = nginx_routes(**{"/": html_handler("x" * (MAX_BODY_BYTES * 3))})
    result = observe(lambda http, url: NginxProbe(http, url), routes)
    assert (result.status, result.details["routes_to_frontend"]) == ("up", True)


def test_nginx_unreachable_is_down():
    async def scenario(http):
        async with dropping_server() as url:
            return await run_probe(NginxProbe(http, url), TIMEOUT)

    result = run(scenario)
    assert (result.status, result.error) == ("down", "unreachable")


def test_nginx_up_but_api_route_broken_is_degraded():
    routes = {"/nginx-healthz": json_handler({}), "/healthz": json_handler({"error": "bad gateway"}, 502)}
    result = observe(lambda http, url: NginxProbe(http, url), routes)
    assert (result.status, result.error, result.details) == ("degraded", "check_failed", {"routes_to_api": False})


def test_nginx_own_check_failing_is_down():
    routes = {"/nginx-healthz": json_handler({}, 500)}
    result = observe(lambda http, url: NginxProbe(http, url), routes)
    assert (result.status, result.error) == ("down", "check_failed")


def test_nginx_route_timeout_is_degraded_and_keeps_details():
    routes = {"/nginx-healthz": json_handler({}), "/healthz": hang}
    result = observe(lambda http, url: NginxProbe(http, url), routes, timeout=0.2)
    assert (result.status, result.error, result.details) == ("degraded", "timeout", {"routes_to_api": False})


# ---------------------------------------------------------------- API


def test_api_healthy():
    routes = {"/healthz": alive(), "/readyz": json_handler({"status": "ready"})}
    result = observe(api(), routes)
    assert (result.status, result.error, result.details) == ("up", None, {"alive": True, "ready": True})


def test_api_not_ready_is_degraded():
    routes = {"/healthz": alive(), "/readyz": json_handler({"status": "not_ready"}, 503)}
    result = observe(api(), routes)
    assert (result.status, result.error, result.details) == ("degraded", "not_ready", {"alive": True, "ready": False})


def test_api_unreachable_is_down():
    async def scenario(http):
        async with dropping_server() as url:
            return await run_probe(ApiProbe(http, "api-1", url), TIMEOUT)

    result = run(scenario)
    assert (result.status, result.error, result.details) == ("down", "unreachable", {"alive": False})


def test_api_wrong_served_by_is_invalid_response():
    routes = {"/healthz": alive("api-2"), "/readyz": json_handler({"status": "ready"})}
    result = observe(api("api-1"), routes)
    assert (result.status, result.error) == ("down", "invalid_response")


@pytest.mark.parametrize("body", ["not json", "[1, 2]", ""])
def test_api_malformed_liveness_body_is_invalid_response(body):
    from aiohttp import web

    async def broken(request):
        return web.Response(text=body, content_type="application/json")

    routes = {"/healthz": broken, "/readyz": json_handler({"status": "ready"})}
    result = observe(api(), routes)
    assert (result.status, result.error) == ("down", "invalid_response")


def test_api_healthz_error_status_is_down():
    routes = {"/healthz": json_handler({}, 500), "/readyz": json_handler({"status": "ready"})}
    result = observe(api(), routes)
    assert (result.status, result.error) == ("down", "check_failed")


def test_api_slow_readyz_times_out_as_degraded_with_alive_kept():
    routes = {"/healthz": alive(), "/readyz": hang}
    result = observe(api(), routes, timeout=0.2)
    assert (result.status, result.error, result.details) == ("degraded", "timeout", {"alive": True})


def test_api_hanging_everything_is_down_timeout():
    routes = {"/healthz": hang, "/readyz": hang}
    result = observe(api(), routes, timeout=0.2)
    assert (result.status, result.error, result.details) == ("down", "timeout", {})


def test_redirects_are_not_followed():
    from aiohttp import web

    async def redirect(request):
        raise web.HTTPFound("/elsewhere")

    routes = {"/healthz": redirect, "/readyz": redirect, "/elsewhere": alive()}
    result = observe(api(), routes)
    assert (result.status, result.error) == ("down", "check_failed")


def test_oversized_body_is_rejected():
    from aiohttp import web

    async def huge(request):
        return web.Response(text="x" * 200_000, content_type="application/json")

    routes = {"/healthz": huge, "/readyz": json_handler({"status": "ready"})}
    result = observe(api(), routes)
    assert (result.status, result.error) == ("down", "invalid_response")


# ---------------------------------------------------------------- worker


def worker():
    return lambda http, url: WorkerProbe(http, url)


def test_worker_healthy():
    routes = {"/healthz": json_handler({"status": "alive"}), "/readyz": json_handler(WORKER_OK)}
    result = observe(worker(), routes)
    assert result.status == "up"
    assert result.details == {"alive": True, "clicks_consumer": True, "reports_consumer": True, "mongodb": True}


def test_worker_not_ready_reports_check_booleans():
    body = {"status": "not_ready", "checks": {"clicks_consumer": True, "reports_consumer": False, "mongodb": True}}
    routes = {"/healthz": json_handler({"status": "alive"}), "/readyz": json_handler(body, 503)}
    result = observe(worker(), routes)
    assert (result.status, result.error) == ("degraded", "not_ready")
    assert result.details == {"alive": True, "clicks_consumer": True, "reports_consumer": False, "mongodb": True}


def test_worker_unreachable_is_down():
    async def scenario(http):
        async with dropping_server() as url:
            return await run_probe(WorkerProbe(http, url), TIMEOUT)

    result = run(scenario)
    assert (result.status, result.error) == ("down", "unreachable")


def test_worker_contradicting_readiness_body_is_invalid_response():
    body = {"status": "ready", "checks": {"clicks_consumer": False, "reports_consumer": True, "mongodb": True}}
    routes = {"/healthz": json_handler({"status": "alive"}), "/readyz": json_handler(body)}
    result = observe(worker(), routes)
    assert (result.status, result.error) == ("degraded", "invalid_response")


# ---------------------------------------------------------------- report generator


def generator():
    return lambda http, url: ServiceProbe(http, "report-generator", url)


def test_report_generator_healthy_and_unavailable():
    ok = {"/healthz": json_handler({"status": "alive"}), "/readyz": json_handler({"status": "ready"})}
    assert observe(generator(), ok).details == {"alive": True, "ready": True}
    broken = {"/healthz": json_handler({"status": "alive"}), "/readyz": json_handler({"status": "unavailable"}, 503)}
    result = observe(generator(), broken)
    assert (result.status, result.error, result.details) == ("degraded", "not_ready", {"alive": True, "ready": False})
