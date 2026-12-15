"""Functional, negative and boundary checks with explicit isolated test dependencies."""
import asyncio
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import time
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator, FormatChecker
from pamqp.commands import Basic

from app.config import Settings, ConfigurationError
from fakes import create_test_app as create_app
from app.links import generate_code
from app.messaging import RabbitClickPublisher, PublicationUnavailable
from app.repository import Link
from app.schemas import ClickEvent, ClickPayload
from fakes import MemoryLinks, RecordingPublisher

SCHEMAS=Path(__file__).resolve().parents[1]/"contracts"
def schema(name, value):
    Draft202012Validator(json.loads((SCHEMAS/(name+".json")).read_text()),format_checker=FormatChecker()).validate(value)

@pytest.mark.parametrize("url",["http://example.org","https://EXAMPLE.org/a/%2f?q=a+b&x=2#Frag","https://xn--e1afmkfd.xn--p1ai/%D0%BF","http://[::1]:8080/a"])
def test_create_and_retrieve_preserve_url_and_match_schema(client,url):
    response=client.post("/api/v1/links",json={"original_url":url})
    assert response.status_code==201
    body=response.json();schema("link",body)
    assert body["original_url"]==url and body["served_by"]=="api-test"
    assert body["short_url"]=="http://localhost:8080/r/"+body["code"]
    assert response.headers["location"]=="http://localhost:8080/api/v1/links/"+body["code"]
    assert response.headers["x-served-by"]=="api-test"
    found=client.get("/api/v1/links/"+body["code"])
    assert found.status_code==200 and found.json()==body

def test_only_scheme_case_is_normalized(client):
    body=client.post("/api/v1/links",json={"original_url":"HTTPS://EXAMPLE.org/a/../b?b=2&a=1#F"}).json()
    assert body["original_url"]=="https://EXAMPLE.org/a/../b?b=2&a=1#F"

@pytest.mark.parametrize("url",["", "example.org", "http:/example.org", "ftp://example.org", "javascript:alert(1)",
    "https://user:pass@example.org", "https://", "https://bad host/a", "https://example.org/%GG", "https://example.org:99999",
    "https://example.org\\path", "https://bad_host/a", "https://example.org/\r\nx:y", "https://example.org/"+"a"*2048,
    "https://example.org/a#x#x", "http://[::1]evil/", "http://example.org/a[b]",
    "https://example.org:", "https://example.org..", "https://пример.рф/путь"])
def test_invalid_destinations_are_422_without_echoing_values(client,url):
    response=client.post("/api/v1/links",json={"original_url":url})
    assert response.status_code==422;schema("error",response.json())
    assert response.json()["error"]["code"]=="INVALID_REQUEST"

@pytest.mark.parametrize("body",[{}, {"original_url":123}, {"original_url":None}, {"original_url":"https://example.org","extra":True}])
def test_invalid_input_schema(client,body):
    assert client.post("/api/v1/links",json=body).status_code==422

def test_malformed_json_distinguished_from_schema_and_size(client):
    assert client.post("/api/v1/links",content='{"original_url":',headers={"content-type":"application/json"}).status_code==400
    oversized=client.post("/api/v1/links",content=b"x"*8193,headers={"content-type":"application/json"})
    assert oversized.status_code==422 and oversized.json()["error"]["code"]=="INVALID_REQUEST"

def test_deeply_nested_json_is_malformed_not_500(client):
    response=client.post("/api/v1/links",content="["*8000,headers={"content-type":"application/json"})
    assert response.status_code==400 and response.json()["error"]["code"]=="MALFORMED_JSON"

def test_code_generator_and_custom_public_base(repository,publisher):
    assert all(re.fullmatch(r"[A-Za-z0-9]{8}",generate_code()) for _ in range(100))
    app=create_app(Settings(instance_id="api-other",public_base_url="https://short.example/base/"),repository=repository,publisher=publisher)
    with TestClient(app) as client:
        r=client.post("/api/v1/links",json={"original_url":"https://example.org"})
    assert r.json()["short_url"]=="https://short.example/base/r/"+r.json()["code"]
    assert r.json()["served_by"]=="api-other"

def test_collision_retry_is_bounded_and_does_not_overwrite(repository,publisher):
    repository.items["Ab3dE9xZ"]=Link("Ab3dE9xZ","https://old.example",datetime.now(timezone.utc))
    codes=iter(["Ab3dE9xZ","Z9xY8wV7"])
    app=create_app(Settings(),repository=repository,publisher=publisher,code_generator=lambda:next(codes))
    with TestClient(app) as client:
        assert client.post("/api/v1/links",json={"original_url":"https://new.example"}).json()["code"]=="Z9xY8wV7"
    assert repository.items["Ab3dE9xZ"].original_url=="https://old.example" and repository.inserts==2

def test_collision_exhaustion_returns_safe_503(repository,publisher):
    repository.items["Ab3dE9xZ"]=Link("Ab3dE9xZ","https://old.example",datetime.now(timezone.utc))
    app=create_app(Settings(),repository=repository,publisher=publisher,code_generator=lambda:"Ab3dE9xZ")
    with TestClient(app) as client:r=client.post("/api/v1/links",json={"original_url":"https://example.org"})
    assert r.status_code==503 and repository.inserts==5;schema("error",r.json())

def test_missing_and_invalid_codes_never_publish(client,publisher):
    for path in ["/api/v1/links/Ab3dE9xZ","/r/Ab3dE9xZ"]:assert client.get(path).status_code==404
    for code in ["short","Ab3dE9x_","123456789"]:
        for prefix in ["/api/v1/links/","/r/"]:assert client.get(prefix+code).status_code==422
    assert publisher.events==[]

def test_repository_failure_is_safe_for_all_operations(client,repository):
    repository.fail=True
    for response in [client.post("/api/v1/links",json={"original_url":"https://example.org"}),client.get("/api/v1/links/Ab3dE9xZ"),client.get("/r/Ab3dE9xZ")]:
        assert response.status_code==503 and "location" not in response.headers;schema("error",response.json())

def test_redirect_waits_for_event_and_sets_no_store(client,publisher):
    url="https://example.org/a?b=1#F"
    code=client.post("/api/v1/links",json={"original_url":url}).json()["code"]
    response=client.get("/r/"+code,follow_redirects=False)
    assert response.status_code==302 and response.headers["location"]==url
    assert response.headers["x-served-by"]=="api-test" and response.headers["cache-control"]=="no-store"
    assert len(publisher.events)==1
    event=publisher.events[0].model_dump();schema("click",event)
    assert event["payload"]["code"]==code and event["occurred_at"]==event["payload"]["clicked_at"]
    assert url not in json.dumps(event)

def test_failed_or_timed_out_publish_never_redirects(repository,publisher):
    repository.items["Ab3dE9xZ"]=Link("Ab3dE9xZ","https://example.org",datetime.now(timezone.utc))
    app=create_app(Settings(publisher_timeout=0.03),repository=repository,publisher=publisher)
    with TestClient(app) as client:
        publisher.fail=True
        assert client.get("/r/Ab3dE9xZ",follow_redirects=False).status_code==503
        publisher.fail=False;publisher.delay=10
        start=time.monotonic();response=client.get("/r/Ab3dE9xZ",follow_redirects=False)
        assert response.status_code==503 and time.monotonic()-start<1
        assert "location" not in response.headers
    assert publisher.events==[]

def test_repository_operation_timeout(repository,publisher):
    repository.delay=10
    app=create_app(Settings(database_timeout=0.03),repository=repository,publisher=publisher)
    with TestClient(app) as client:
        start=time.monotonic();assert client.get("/api/v1/links/Ab3dE9xZ").status_code==503
        assert time.monotonic()-start<1

def test_no_production_memory_fallback():
    with pytest.raises(ConfigurationError):create_app(Settings())

@pytest.mark.parametrize("confirmation",["ack","nack","none","error"])
def test_real_producer_requires_ack_and_sets_amqp_properties(monkeypatch,confirmation):
    exchange=AsyncMock();channel=AsyncMock();connection=AsyncMock()
    channel.get_exchange.return_value=exchange;connection.channel.return_value=channel
    connector=AsyncMock(return_value=connection);monkeypatch.setattr("app.messaging.aio_pika.connect",connector)
    exchange.publish.return_value=Basic.Ack(delivery_tag=1) if confirmation=="ack" else Basic.Nack(delivery_tag=1) if confirmation=="nack" else None
    if confirmation=="error":exchange.publish.side_effect=ConnectionError("private-broker-error")
    event=ClickEvent(event_id="3ef857a6-5e21-4ad8-96fe-9d91940e4f36",occurred_at="2026-12-10T12:00:00Z",correlation_id="7651a866-c10b-41c3-9695-24847c08aa5a",payload=ClickPayload(code="Ab3dE9xZ",clicked_at="2026-12-10T12:00:00Z"))
    producer=RabbitClickPublisher(Settings(rabbitmq_url="amqp://test:unused@localhost/"))
    if confirmation=="ack":asyncio.run(producer.publish(event))
    else:
        with pytest.raises(PublicationUnavailable):asyncio.run(producer.publish(event))
    connection.channel.assert_awaited_once_with(publisher_confirms=True,on_return_raises=True)
    args=exchange.publish.call_args
    assert args.kwargs["mandatory"] is True and args.kwargs["routing_key"]=="click.recorded"
    message=args.args[0]
    assert int(message.delivery_mode)==2 and message.message_id==event.event_id and message.correlation_id==event.correlation_id


def test_destination_length_boundary(client):
    prefix = "https://example.org/"
    url = prefix + "a" * (2048 - len(prefix))
    assert client.post("/api/v1/links", json={"original_url": url}).status_code == 201
    assert client.post("/api/v1/links", json={"original_url": url + "a"}).status_code == 422


def test_request_body_receive_is_bounded_by_total_deadline():
    from app.request_policy import RequestPolicyMiddleware
    sent = []
    async def exercise():
        async def downstream(scope, receive, send):
            raise AssertionError("Incomplete body must not reach the application")
        async def receive():
            await asyncio.sleep(10)
        async def send(message):
            sent.append(message)
        policy = RequestPolicyMiddleware(downstream, "api-test", timeout=.02)
        await policy({"type":"http", "method":"POST"}, receive, send)
    start = time.monotonic()
    asyncio.run(exercise())
    assert time.monotonic() - start < 1
    assert sent[0]["status"] == 503
    schema("error",json.loads(sent[1]["body"]))
