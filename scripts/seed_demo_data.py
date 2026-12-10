"""Opt-in, owned visual fixtures for the verified local Docker preview only.

This inserts labeled snapshots/CSV fixtures; no Worker or function is invoked.
Credentials stay in memory and are discovered from this project's test containers.
"""

import argparse
import asyncio
from collections import Counter
import csv
from datetime import datetime, timedelta, timezone
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import quote, urlsplit
from uuid import UUID

from aiobotocore.session import get_session
from botocore.config import Config
from bson import json_util
import httpx2 as httpx
from pymongo import AsyncMongoClient, ReadPreference, ReturnDocument
from pymongo.read_concern import ReadConcern
from pymongo.write_concern import WriteConcern

ROOT = Path(__file__).resolve().parents[1]
OWNER = "linqo.visual-demo.b6.v1"
REGISTRY = "_linqo_demo_registry"
COLLECTIONS = ("links", "link_totals", "daily_counts", "report_jobs")
ORIGIN = "Manually seeded visual fixture; no Worker or Serverless Function executed"
DESTINATIONS = [
    "https://linear.app/features",
    "https://www.notion.com/product",
    "https://www.figma.com/design/",
    "https://docs.python.org/3/tutorial/",
    "https://fastapi.tiangolo.com/tutorial/",
    "https://www.mongodb.com/docs/manual/replication/",
    "https://www.rabbitmq.com/docs/reliability",
    "https://developer.mozilla.org/en-US/docs/Web/Accessibility/ARIA/Reference/Roles/listbox_role",
    "https://www.docker.com/resources/what-container/",
    "https://github.com/fastapi/fastapi",
    "https://github.com/microsoft/TypeScript",
    "https://github.com/vitejs/vite",
    "https://web.dev/articles/learn-accessibility",
    "https://martinfowler.com/articles/patterns-of-distributed-systems/",
    "https://aws.amazon.com/builders-library/timeouts-retries-and-backoff-with-jitter/",
    "https://www.nngroup.com/articles/ten-usability-heuristics/",
    "https://www.joshwcomeau.com/",
    "https://www.swyx.io/",
    "https://www.brittanychiang.com/",
    "https://www.julian.com/",
    "https://www.khanacademy.org/computing/computer-science",
    "https://ocw.mit.edu/courses/6-824-distributed-computer-systems-engineering-spring-2006/",
    "https://missing.csail.mit.edu/",
    "https://www.freecodecamp.org/news/tag/distributed-systems/",
    "https://example.org/launch/introducing-linqo?utm_source=portfolio&utm_medium=case-study&utm_campaign=distributed-cloud-computing-final-project&resource=architecture-and-reliability-notes#small-links-big-insights",
]


class DemoError(Exception):
    """Safe diagnostic: never include raw driver errors, URLs or credentials."""


def utc(value):
    return (
        value.astimezone(timezone.utc)
        .isoformat(timespec="microseconds")
        .replace("+00:00", "Z")
    )


def digest(value):
    return hashlib.sha256(
        json_util.dumps(
            value,
            json_options=json_util.CANONICAL_JSON_OPTIONS,
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()


def identifier(name):
    return str(
        UUID(hashlib.sha256((OWNER + ":" + name).encode()).hexdigest()[:32], version=4)
    )


def owned(document):
    return (
        isinstance(document, dict) and document.get("_demo", {}).get("owner") == OWNER
    )


def tagged(document):
    return dict(
        document, _demo={"owner": OWNER, "origin": ORIGIN, "digest": digest(document)}
    )


def intact(document):
    return owned(document) and document["_demo"].get("digest") == digest(
        {k: v for k, v in document.items() if k != "_demo"}
    )


def require_same(existing, expected):
    if existing is not None and (not intact(existing) or existing != expected):
        raise DemoError(
            "Reserved demo identity is occupied or modified; existing data was not overwritten."
        )


def recipe(anchor):
    """Pure deterministic recipe: dates/IDs remain stable across reruns."""
    docs = {name: [] for name in COLLECTIONS}
    snapshots = {}
    for index, url in enumerate(DESTINATIONS):
        code = f"Dm6A{index+1:04d}"
        age = 29 if index < 6 else max(2, 29 - (index - 5))
        created = (
            anchor - timedelta(days=age, hours=index % 5)
            if index < 24
            else anchor - timedelta(minutes=8)
        )
        docs["links"].append(
            tagged({"_id": code, "original_url": url, "created_at": created})
        )
        days = []
        if index < 24:
            for offset in range(age + 1):
                kind = index % 6
                if kind == 0:
                    count = 30 + offset * 7 + (offset % 4) * 4
                elif kind == 1:
                    count = 74 + ((offset * 13 + index) % 31)
                elif kind == 2:
                    count = 16 + (210 if offset % 7 in (2, 3) else 0) + offset % 9
                elif kind == 3:
                    count = 1 if offset % 4 == 0 else 0
                elif kind == 4:
                    count = 0 if offset % 6 in (0, 1) else 15 + offset % 12
                else:
                    count = 4 + offset // 3 + offset % 3
                day = (anchor - timedelta(days=age - offset)).date().isoformat()
                days.append({"date": day, "clicks": count})
                docs["daily_counts"].append(
                    tagged(
                        {
                            "_id": f"{OWNER}:{code}:{day}",
                            "code": code,
                            "date": day,
                            "clicks": count,
                        }
                    )
                )
            docs["link_totals"].append(
                tagged(
                    {
                        "_id": code,
                        "total_clicks": sum(d["clicks"] for d in days),
                        "last_processed_at": anchor - timedelta(seconds=90),
                    }
                )
            )
        snapshots[code] = {
            "code": code,
            "snapshot_at": utc(anchor - timedelta(seconds=60)),
            "total_clicks": sum(d["clicks"] for d in days),
            "daily_clicks": days,
        }
    objects = {}
    for index in range(12):
        job = identifier(f"report:{index}")
        code = docs["links"][index]["_id"]
        requested = anchor - timedelta(minutes=37 * (index + 1))
        state = ("pending", "processing", "completed", "failed")[index % 4]
        event = {
            "schema_version": "1.0",
            "event_type": "report.requested",
            "event_id": job,
            "occurred_at": utc(requested),
            "correlation_id": identifier(f"correlation:{index}"),
            "payload": {
                "job_id": job,
                "code": code,
                "format": "csv",
                "requested_at": utc(requested),
            },
        }
        fingerprint = hashlib.sha256(
            json.dumps(
                {"code": code, "format": "csv"}, sort_keys=True, separators=(",", ":")
            ).encode()
        ).hexdigest()
        record = {
            "_id": job,
            "job_id": job,
            "idempotency_key": job,
            "code": code,
            "format": "csv",
            "request_fingerprint": fingerprint,
            "status": state,
            "requested_at": requested,
            "updated_at": requested,
            "event": event,
            "accepted_at": requested,
        }
        if state != "pending":
            record.update(
                started_at=requested + timedelta(minutes=2),
                updated_at=requested + timedelta(minutes=2),
            )
        if state == "failed":
            record.update(
                failed_at=requested + timedelta(minutes=3),
                updated_at=requested + timedelta(minutes=3),
                error={
                    "code": (
                        "REPORT_RETRY_EXHAUSTED"
                        if index % 2
                        else "REPORT_PROCESSING_FAILED"
                    ),
                    "message": "Demonstration failure fixture.",
                },
            )
        if state == "completed":
            snapshot = snapshots[code]
            buffer = io.StringIO(newline="")
            writer = csv.writer(buffer, lineterminator="\n")
            writer.writerow(
                ["job_id", "code", "snapshot_at", "date", "clicks", "total_clicks"]
            )
            for day in snapshot["daily_clicks"] or [{"date": "", "clicks": 0}]:
                writer.writerow(
                    [
                        job,
                        code,
                        snapshot["snapshot_at"],
                        day["date"],
                        day["clicks"],
                        snapshot["total_clicks"],
                    ]
                )
            body = buffer.getvalue().encode()
            key = f"reports/{job}.csv"
            snapshot_hash = hashlib.sha256(
                json.dumps(
                    snapshot, sort_keys=True, separators=(",", ":"), ensure_ascii=False
                ).encode()
            ).hexdigest()
            record.update(
                completed_at=anchor - timedelta(seconds=10),
                updated_at=anchor - timedelta(seconds=10),
                snapshot_at=anchor - timedelta(seconds=60),
                snapshot=snapshot,
                snapshot_hash=snapshot_hash,
                object_key=key,
                content_type="text/csv",
                size_bytes=len(body),
                sha256=hashlib.sha256(body).hexdigest(),
            )
            objects[key] = {"body": body, "job_id": job, "sha256": record["sha256"]}
        docs["report_jobs"].append(tagged(record))
    return docs, objects


def docker(*args):
    result = subprocess.run(
        ["docker", *args], capture_output=True, text=True, timeout=20
    )
    if result.returncode:
        raise DemoError(
            "Docker inspection failed; verify Engine availability and the explicit preview project."
        )
    return result.stdout.strip()


def inspect_preview(project, base_url):
    if not re.fullmatch(r"linqo-b[0-9]+-[0-9a-f]{10}", project):
        raise DemoError(
            "Only explicitly named Linqo isolated preview projects are allowed."
        )
    url = urlsplit(base_url)
    if (
        url.scheme != "http"
        or url.hostname not in ("127.0.0.1", "localhost")
        or url.path not in ("", "/")
        or url.username
        or url.query
        or url.fragment
    ):
        raise DemoError("Preview URL must be an HTTP loopback origin.")
    ids = docker(
        "ps", "-q", "--filter", "label=com.docker.compose.project=" + project
    ).splitlines()
    if not ids:
        raise DemoError("The selected preview project is not running.")
    services = {}
    for container in json.loads(docker("inspect", *ids)):
        labels = container["Config"]["Labels"]
        if (
            labels.get("com.docker.compose.project") != project
            or Path(labels.get("com.docker.compose.project.working_dir", "")).resolve()
            != ROOT
        ):
            raise DemoError("Compose project provenance does not match this checkout.")
        configured = {
            Path(p).name
            for p in labels.get("com.docker.compose.project.config_files", "").split(
                ","
            )
        }
        if (
            not {
                "docker-compose.integration.yml",
                "docker-compose.reports-test.yml",
                "docker-compose.frontend.yml",
            }
            <= configured
        ):
            raise DemoError("Required explicit test-only preview overlays are absent.")
        service = labels.get("com.docker.compose.service")
        if service in services:
            raise DemoError("Ambiguous preview service identity.")
        services[service] = container
    if not {"mongodb-test", "minio-test", "nginx", "api-1", "api-2"} <= services.keys():
        raise DemoError("Expected isolated preview components are missing.")
    for service in ("mongodb-test", "minio-test"):
        if services[service]["Config"]["Labels"].get("linqo.test-only") != "true":
            raise DemoError("Refusing an unmarked database or object store.")

    def port(service, number):
        values = (
            services[service]["NetworkSettings"]["Ports"].get(str(number) + "/tcp")
            or []
        )
        if len(values) != 1 or values[0]["HostIp"] != "127.0.0.1":
            raise DemoError("Preview dependency port must be loopback-only.")
        return int(values[0]["HostPort"])

    if port("nginx", 8080) != (url.port or 80):
        raise DemoError("Preview URL does not identify the selected project's gateway.")

    def env(service):
        return dict(
            item.split("=", 1)
            for item in services[service]["Config"]["Env"]
            if "=" in item
        )

    mongo = env("mongodb-test")
    storage = env("minio-test")
    api = env("api-1")
    if (
        api.get("MONGODB_DATABASE") != "linqo"
        or api.get("MONGODB_LINKS_COLLECTION") != "links"
        or api.get("S3_ENDPOINT") != "http://minio-test:9000"
    ):
        raise DemoError("Preview API storage configuration is unexpected.")
    return {
        "mongo_uri": f"mongodb://{quote(mongo['MONGO_INITDB_ROOT_USERNAME'],safe='')}:{quote(mongo['MONGO_INITDB_ROOT_PASSWORD'],safe='')}@127.0.0.1:{port('mongodb-test',27017)}/linqo?authSource=admin&directConnection=true",
        "s3_endpoint": "http://127.0.0.1:" + str(port("minio-test", 9000)),
        "s3_user": storage["MINIO_ROOT_USER"],
        "s3_password": storage["MINIO_ROOT_PASSWORD"],
        "bucket": api["REPORT_BUCKET"],
    }


async def foreign_snapshot(db):
    result = {}
    for name in COLLECTIONS:
        result[name] = {}
        async for doc in db[name].find({"_demo.owner": {"$ne": OWNER}}):
            result[name][doc["_id"]] = digest(doc)
    return result


async def check_preserved(db, before):
    for name, documents in before.items():
        async for doc in db[name].find({"_id": {"$in": list(documents)}}):
            if documents.pop(doc["_id"], None) != digest(doc):
                raise DemoError(
                    "A pre-existing record changed during verification; no rollback was attempted."
                )
        if documents:
            raise DemoError(
                "A pre-existing record disappeared during verification; no rollback was attempted."
            )


async def existing_object(s3, bucket, key):
    try:
        obj = await s3.get_object(Bucket=bucket, Key=key)
    except s3.exceptions.ClientError as error:
        if error.response.get("Error", {}).get("Code") in (
            "NoSuchKey",
            "NoSuchBucket",
            "404",
        ):
            return None
        raise
    async with obj["Body"] as stream:
        if obj.get("ContentLength", 0) > 4 * 1024 * 1024:
            raise DemoError(
                "Reserved object exceeds the demo read bound; it was left untouched."
            )
        body = await stream.read()
    return {
        "metadata": obj.get("Metadata", {}),
        "sha256": hashlib.sha256(body).hexdigest(),
        "etag": obj["ETag"],
    }


def check_object(actual, expected):
    if actual is not None and (
        actual["metadata"].get("linqo-demo-owner") != OWNER
        or actual["sha256"] != expected["sha256"]
    ):
        raise DemoError(
            "A reserved object is occupied or modified; it was not overwritten or deleted."
        )


async def seed(db, s3, bucket, docs, objects):
    # Preflight every reserved identity before creating anything.
    for name, rows in docs.items():
        for row in rows:
            require_same(await db[name].find_one({"_id": row["_id"]}), row)
    for key, obj in objects.items():
        check_object(await existing_object(s3, bucket, key), obj)
    try:
        await s3.create_bucket(Bucket=bucket)
    except s3.exceptions.BucketAlreadyOwnedByYou:
        pass
    for key, obj in objects.items():
        if await existing_object(s3, bucket, key) is None:
            await s3.put_object(
                Bucket=bucket,
                Key=key,
                Body=obj["body"],
                ContentType="text/csv",
                IfNoneMatch="*",
                Metadata={
                    "linqo-demo-owner": OWNER,
                    "linqo-demo-sha256": obj["sha256"],
                },
            )
    created = Counter()
    async with db.client.start_session() as session:
        async with await session.start_transaction(
            read_concern=ReadConcern("snapshot"), write_concern=WriteConcern("majority")
        ):
            for name, rows in docs.items():
                for row in rows:
                    old = await db[name].find_one({"_id": row["_id"]}, session=session)
                    require_same(old, row)
                    if old is None:
                        await db[name].insert_one(row, session=session)
                        created[name] += 1
    return dict(created)


async def cleanup(db, s3, bucket, docs, objects):
    removed = Counter()
    retained = []
    # User-created reports referring to a demo link keep that link/analytics intact.
    protected = set(
        await db.report_jobs.distinct(
            "code",
            {
                "_demo.owner": {"$ne": OWNER},
                "code": {"$in": [r["_id"] for r in docs["links"]]},
            },
        )
    )
    for key, obj in objects.items():
        job = await db.report_jobs.find_one({"_id": obj["job_id"]})
        actual = await existing_object(s3, bucket, key)
        if job is not None and not intact(job):
            retained.append("modified-or-foreign-report-object")
            continue
        try:
            check_object(actual, obj)
        except DemoError:
            retained.append("modified-or-foreign-object")
            continue
        if actual is not None:
            await s3.delete_object(Bucket=bucket, Key=key, IfMatch=actual["etag"])
            removed["objects"] += 1
    for name in reversed(COLLECTIONS):
        for expected in docs[name]:
            current = await db[name].find_one({"_id": expected["_id"]})
            if current is None:
                continue
            code = current.get("code", current["_id"])
            if not intact(current) or (name != "report_jobs" and code in protected):
                retained.append("modified-foreign-or-referenced-record")
                continue
            # Exact observed record predicate prevents deleting a concurrent modification.
            result = await db[name].delete_one(current)
            removed[name] += result.deleted_count
    return {"removed": dict(removed), "retained": len(retained)}


async def verify_api(base, docs, objects):
    result = {
        "links": 0,
        "analytics_records": 0,
        "reports": dict(Counter(r["status"] for r in docs["report_jobs"])),
        "downloads": [],
    }
    async with httpx.AsyncClient(base_url=base, trust_env=False, timeout=8) as client:
        for row in docs["links"]:
            code = row["_id"]
            response = await client.get("/api/v1/links/" + code)
            if (
                response.status_code != 200
                or response.json()["original_url"] != row["original_url"]
            ):
                raise DemoError("Demo link API verification failed.")
            result["links"] += 1
            response = await client.get(f"/api/v1/links/{code}/analytics")
            expected = [
                {"date": d["date"], "clicks": d["clicks"]}
                for d in docs["daily_counts"]
                if d["code"] == code
            ]
            if (
                response.status_code != 200
                or response.json()["daily_clicks"] != expected
                or response.json()["total_clicks"] != sum(d["clicks"] for d in expected)
            ):
                raise DemoError(
                    "Demo analytics API totals or dates do not match the seeded snapshot."
                )
            result["analytics_records"] += len(expected)
        seen = set()
        cursor = None
        pages = 0
        while True:
            response = await client.get(
                "/api/v1/links",
                params={"limit": 20, **({"cursor": cursor} if cursor else {})},
            )
            if response.status_code != 200:
                raise DemoError("Link pagination verification failed.")
            body = response.json()
            seen.update(x["code"] for x in body["items"])
            pages += 1
            cursor = body["next_cursor"]
            if cursor is None:
                break
            if pages > 1000:
                raise DemoError("Pagination exceeded the preview verification bound.")
        if not {r["_id"] for r in docs["links"]} <= seen:
            raise DemoError("Demo links are missing from real paginated history.")
        result["link_pages"] = pages
        for row in docs["report_jobs"]:
            response = await client.get("/api/v1/reports/" + row["job_id"])
            if (
                response.status_code != 200
                or response.json()["status"] != row["status"]
            ):
                raise DemoError("Report state verification failed.")
        for key, obj in objects.items():
            response = await client.get(f"/api/v1/reports/{obj['job_id']}/download")
            if (
                response.status_code != 200
                or hashlib.sha256(response.content).hexdigest() != obj["sha256"]
            ):
                raise DemoError("Demo CSV download integrity verification failed.")
            result["downloads"].append(
                {
                    "job_id": obj["job_id"],
                    "sha256": obj["sha256"],
                    "bytes": len(response.content),
                }
            )
    result.update(window_days=30, analytics_links=24, origin=ORIGIN)
    return result


async def execute(args):
    config = inspect_preview(args.project, args.url)
    client = AsyncMongoClient(
        config["mongo_uri"],
        tz_aware=True,
        serverSelectionTimeoutMS=2000,
        timeoutMS=5000,
        retryWrites=False,
    )
    try:
        hello = await client.admin.command("hello")
        if hello.get("setName") != "linqo-test" or not hello.get("isWritablePrimary"):
            raise DemoError(
                "Refusing a database outside the writable test replica set."
            )
        db = client.get_database(
            "linqo",
            read_preference=ReadPreference.PRIMARY,
            write_concern=WriteConcern("majority"),
        )
        before = await foreign_snapshot(db)
        if args.action == "inspect":
            return {
                "status": "PASS",
                "project": args.project,
                "test_only": True,
                "business_records": {
                    name: await db[name].count_documents({}) for name in COLLECTIONS
                },
                "owned_records": {
                    name: await db[name].count_documents({"_demo.owner": OWNER})
                    for name in COLLECTIONS
                },
            }
        registry = await db[REGISTRY].find_one({"_id": OWNER})
        if registry is None:
            if args.action != "seed":
                return {
                    "status": "PASS",
                    "action": args.action,
                    "message": "No owned demo dataset exists.",
                }
            now = datetime.now(timezone.utc)
            now = now.replace(microsecond=now.microsecond // 1000 * 1000)
            registry = await db[REGISTRY].find_one_and_update(
                {"_id": OWNER},
                {"$setOnInsert": {"owner": OWNER, "anchor": now, "origin": ORIGIN}},
                upsert=True,
                return_document=ReturnDocument.AFTER,
            )
        if registry.get("owner") != OWNER:
            raise DemoError("Demo registry identity is occupied; refusing to adopt it.")
        docs, objects = recipe(registry["anchor"])
        async with get_session().create_client(
            "s3",
            endpoint_url=config["s3_endpoint"],
            region_name="us-east-1",
            aws_access_key_id=config["s3_user"],
            aws_secret_access_key=config["s3_password"],
            config=Config(
                connect_timeout=2,
                read_timeout=3,
                retries={"total_max_attempts": 1},
                s3={"addressing_style": "path"},
                proxies={},
            ),
        ) as s3:
            if args.action == "cleanup":
                result = await cleanup(db, s3, config["bucket"], docs, objects)
            else:
                created = (
                    await seed(db, s3, config["bucket"], docs, objects)
                    if args.action == "seed"
                    else {}
                )
                if args.action == "verify":
                    for name, rows in docs.items():
                        for expected in rows:
                            current = await db[name].find_one({"_id": expected["_id"]})
                            if current is None:
                                raise DemoError("An owned demo record is missing.")
                            require_same(current, expected)
                    for key, expected in objects.items():
                        current = await existing_object(s3, config["bucket"], key)
                        if current is None:
                            raise DemoError("An owned demo object is missing.")
                        check_object(current, expected)
                result = await verify_api(args.url, docs, objects)
                result["created"] = created
        await check_preserved(db, before)
        return dict(
            result,
            status="PASS",
            action=args.action,
            project=args.project,
            namespace=OWNER,
            preexisting_records_preserved=True,
            anchor_utc=utc(registry["anchor"]),
        )
    finally:
        await client.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("inspect", "seed", "verify", "cleanup"))
    parser.add_argument(
        "--project",
        required=True,
        help="Explicit running isolated Compose project; production is refused",
    )
    parser.add_argument("--url", default="http://127.0.0.1:8080")
    args = parser.parse_args()
    try:
        result = asyncio.run(execute(args))
    except DemoError as error:
        raise SystemExit(str(error)) from None
    except Exception:
        raise SystemExit(
            "Demo operation failed safely; inspect service availability/permissions. Credentials and raw driver errors are intentionally not printed."
        ) from None
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
