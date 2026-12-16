"""Automated, isolated infrastructure smoke verification; not application pytest tests."""
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
import argparse
import base64
import json
import logging
import os
import platform
import secrets
import shlex
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import uuid

import pika

ROOT = Path(__file__).resolve().parents[2]
logging.getLogger("pika").setLevel(logging.CRITICAL)


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


class Verification:
    def __init__(self, env_path, project, username, password):
        self.project = project
        self.username = username
        self.password = password
        self.vhost = "linqo-smoke"
        self.started = time.perf_counter()
        self.port_cache = {}
        self.env = os.environ.copy()
        self.env.update(COMPOSE_PROJECT_NAME=project, RABBITMQ_DEFAULT_USER=username,
                        RABBITMQ_DEFAULT_PASS=password, RABBITMQ_DEFAULT_VHOST=self.vhost,
                        RABBITMQ_MANAGEMENT_PORT="0")
        self.base = ["docker", "compose", "--project-name", project,
                     "--env-file", str(env_path), "-f", "docker-compose.broker.yml"]
        self.overlay = [*self.base, "-f", "docker-compose.smoke.yml"]
        self.result = {"schema_version": "1.0", "phase": "Part B.0",
                       "started_at": datetime.now(timezone.utc).isoformat(),
                       "project": project, "status": "FAIL", "checks": [],
                       "commands": [], "runtime_pytest_tests": 0,
                       "scope": "Generic broker and test-only upstream fixtures; no Linqo API/worker/function/monitoring"}

    def scrub(self, text):
        return str(text).replace(self.password, "[REDACTED]")

    def run(self, command, timeout=180):
        self.result["commands"].append(shlex.join(command))
        proc = subprocess.run(command, cwd=ROOT, env=self.env, capture_output=True,
                              text=True, timeout=timeout)
        if proc.returncode:
            raise RuntimeError(self.scrub((proc.stderr + proc.stdout)[-5000:]))
        return proc.stdout.strip(), proc.stderr.strip()

    def compose(self, *args, base_only=False, timeout=180):
        return self.run([*(self.base if base_only else self.overlay), *args], timeout)

    def check(self, name, action):
        start = time.perf_counter()
        print(f"RUN {name}", flush=True)
        try:
            detail = action()
        except Exception as error:
            self.result["checks"].append({"name": name, "status": "FAIL",
                                          "seconds": round(time.perf_counter() - start, 3),
                                          "error": self.scrub(error)})
            print(f"FAIL {name}: {self.scrub(error)}", flush=True)
            raise
        self.result["checks"].append({"name": name, "status": "PASS",
                                      "seconds": round(time.perf_counter() - start, 3),
                                      "detail": detail})
        print(f"PASS {name}", flush=True)
        return detail

    def port(self, service, port, base_only=False):
        key = (service, port, base_only)
        if key in self.port_cache:
            return self.port_cache[key]
        address = self.compose("port", service, str(port), base_only=base_only)[0]
        require(address.startswith("127.0.0.1:"), "Published port must be loopback-only")
        self.port_cache[key] = int(address.rsplit(":", 1)[1])
        return self.port_cache[key]

    def healthy(self, expected, base_only=False):
        output = self.compose("ps", "--all", "--format", "json", base_only=base_only)[0]
        rows = json.loads(output) if output.startswith("[") else [json.loads(line) for line in output.splitlines()]
        require({row["Service"] for row in rows} == set(expected), "Unexpected container set")
        for row in rows:
            require(row["State"] == "running" and row["Health"] == "healthy",
                    f"Service {row['Service']} must be running and healthy")
        return {row["Service"]: row["Health"] for row in rows}

    def no_containers(self):
        output = self.run(["docker", "ps", "-a", "--filter",
                           f"label=com.docker.compose.project={self.project}", "--format", "{{.ID}}"])[0]
        require(not output, "Test containers remain after shutdown")
        return "No containers for this unique test project"

    def config(self):
        self.compose("config", "--quiet", base_only=True)
        self.compose("config", "--quiet")
        main = json.loads(self.compose("config", "--format", "json", base_only=True)[0])
        test = json.loads(self.compose("config", "--format", "json")[0])
        require(main["name"] == self.project, "Incorrect isolation project")
        require(set(main["services"]) == {"rabbitmq"}, "Base must contain only real broker")
        require(set(test["services"]) == {"rabbitmq", "nginx", "api-1", "api-2"}, "Unexpected test service")
        require(main["networks"]["linqo_internal"]["internal"], "Shared data network must be internal")
        for cfg in [main, test]:
            for service, body in cfg["services"].items():
                require("@sha256:" in body["image"], "Image must be immutable")
                require("latest" not in body["image"], "Mutable latest image forbidden")
                for binding in body.get("ports", []):
                    require(binding["host_ip"] == "127.0.0.1", "No public bindings allowed")
        require(all(port["target"] == 15672 for port in main["services"]["rabbitmq"]["ports"]),
                "Production foundation must not publish AMQP to host")
        require(not test["services"]["api-1"].get("ports") and not test["services"]["api-2"].get("ports"),
                "Fixtures must not expose host ports")
        for path in [".env", ".venv/bin/python", ".idea/workspace.xml"]:
            require(subprocess.run(["git", "check-ignore", "--no-index", "-q", path], cwd=ROOT).returncode == 0,
                    f"Local-only path is not ignored: {path}")
        for path in ["logs/infrastructure/run.json", ".env.example"]:
            require(subprocess.run(["git", "check-ignore", "--no-index", "-q", path], cwd=ROOT).returncode == 1,
                    f"Required template/evidence excluded: {path}")
        return {"base_services": ["rabbitmq"], "test_services": sorted(test["services"]),
                "all_pins_have_digests": True, "all_host_bindings": "127.0.0.1", "fixture_host_ports": 0}

    def up(self, base_only=False):
        self.port_cache.clear()
        self.compose("up", "-d", "--wait", "--wait-timeout", "120", base_only=base_only, timeout=160)
        return self.healthy(["rabbitmq"] if base_only else ["rabbitmq", "nginx", "api-1", "api-2"], base_only)

    def management(self, base_only=False):
        port = self.port("rabbitmq", 15672, base_only)
        req = urllib.request.Request(f"http://127.0.0.1:{port}/api/overview")
        token = base64.b64encode(f"{self.username}:{self.password}".encode()).decode()
        req.add_header("Authorization", "Basic " + token)
        with urllib.request.urlopen(req, timeout=5) as response:
            value = json.load(response)
        require(value["rabbitmq_version"] == "4.4.1", "Unexpected actual RabbitMQ version")
        return {"authenticated_management": True, "rabbitmq_version": value["rabbitmq_version"]}

    def connection(self, password=None):
        params = pika.ConnectionParameters(host="127.0.0.1", port=self.port("rabbitmq", 5672),
                    virtual_host=self.vhost, credentials=pika.PlainCredentials(self.username, password or self.password),
                    connection_attempts=1, socket_timeout=5, stack_timeout=10,
                    blocked_connection_timeout=5, heartbeat=30)
        return pika.BlockingConnection(params)

    def reject_wrong_password(self):
        try:
            connection = self.connection(password="invalid-" + uuid.uuid4().hex)
        except pika.exceptions.ProbableAuthenticationError:
            return "Incorrect AMQP password rejected"
        else:
            connection.close()
            raise RuntimeError("Broker accepted incorrect credentials")

    def publish(self):
        self.queue = "smoke_" + uuid.uuid4().hex
        self.payload = ("linqo isolated durable smoke " + uuid.uuid4().hex).encode()
        connection = self.connection()
        try:
            channel = connection.channel()
            channel.queue_declare(queue=self.queue, durable=True, auto_delete=False,
                                  arguments={"x-queue-type": "classic"})
            channel.confirm_delivery()
            channel.basic_publish(exchange="", routing_key=self.queue, body=self.payload,
                                  properties=pika.BasicProperties(delivery_mode=2, content_type="text/plain"),
                                  mandatory=True)
        finally:
            connection.close()
        return {"amqp_protocol": "0-9-1", "publisher_confirmed": True, "queue_durable": True,
                "delivery_mode": 2, "namespace": "isolated smoke vhost/project"}

    def request(self, path="/fixture", method="GET"):
        port = self.port("nginx", 8080)
        req = urllib.request.Request(f"http://127.0.0.1:{port}{path}",
                                     data=b"probe" if method == "POST" else None, method=method)
        try:
            with urllib.request.urlopen(req, timeout=8) as response:
                return response.status, json.load(response)
        except urllib.error.HTTPError as error:
            return error.code, None

    def distribution(self, count=24):
        counts = Counter()
        for _ in range(count):
            status, value = self.request()
            require(status == 200 and value["test_only"], "Fixture request failed or masquerades as API")
            counts[value["fixture_id"]] += 1
            require(value["forwarded_proto"] == "http" and value["forwarded_host"] and value["forwarded_for"],
                    "Forwarded headers missing")
        require(set(counts) == {"api-1", "api-2"} and min(counts.values()) >= count // 3,
                "Requests were not distributed across both fixtures")
        return {"requests": count, "distribution": dict(counts), "forwarded_headers": True, "test_only": True}

    def stats(self, service):
        code = "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8000/fixture/stats', timeout=2).read().decode())"
        return json.loads(self.compose("exec", "-T", service, "python", "-c", code)[0])

    def no_unsafe_retry(self):
        before = sum(self.stats(s)["dropped_posts"] for s in ["api-1", "api-2"])
        status, _ = self.request("/drop-response", "POST")
        require(status == 502, "Ambiguous dropped POST should reach client as a gateway error")
        after = sum(self.stats(s)["dropped_posts"] for s in ["api-1", "api-2"])
        require(after - before == 1, "Nginx replayed a POST after the upstream received it")
        self.await_both()
        return {"gateway_status": status, "upstream_side_effects": after - before, "automatic_replays": 0}

    def await_both(self):
        deadline = time.monotonic() + 20
        seen = set()
        while time.monotonic() < deadline:
            status, value = self.request()
            if status == 200:
                seen.add(value["fixture_id"])
            if seen == {"api-1", "api-2"}:
                return sorted(seen)
            time.sleep(0.2)
        raise RuntimeError("Both upstreams did not recover within twenty seconds")

    def stop_upstream(self):
        self.compose("stop", "--timeout", "5", "api-1")
        successes, errors = 0, []
        for _ in range(12):
            status, value = self.request()
            if status == 200:
                require(value["fixture_id"] == "api-2", "Stopped fixture served a request")
                successes += 1
            else:
                errors.append(status)
        require(successes >= 11 and len(errors) <= 1 and all(x in (502, 504) for x in errors),
                f"Sustained outage or excessive errors: successes={successes}, errors={errors}")
        return {"requests": 12, "successful_on_survivor": successes, "transient_errors": errors,
                "acceptance": "At least 11/12 successful; at most one initial 502/504 gateway error; no automatic request replay",
                "not_final_F6": True}

    def recover_upstream(self):
        self.compose("up", "-d", "--wait", "--wait-timeout", "30", "--force-recreate", "--no-deps", "api-1")
        self.await_both()
        return self.distribution(12)

    def consume_after_recreation(self):
        connection = self.connection()
        try:
            channel = connection.channel()
            channel.queue_declare(queue=self.queue, passive=True)
            method, props, body = channel.basic_get(queue=self.queue, auto_ack=False)
            require(method is not None and body == self.payload and props.delivery_mode == 2,
                    "Durable persistent message did not survive container removal/recreation")
            channel.basic_ack(method.delivery_tag)
            require(channel.basic_get(queue=self.queue, auto_ack=False)[0] is None, "ACK did not remove message")
            channel.queue_delete(queue=self.queue)
        finally:
            connection.close()
        return {"persisted_across": "compose down without -v, then compose up",
                "message_matches": True, "manual_ack_verified": True, "test_queue_deleted": True}

    def image_architectures(self):
        cfg = json.loads(self.compose("config", "--format", "json")[0])
        observed = {}
        engine_arch = self.run(["docker", "info", "--format", "{{.Architecture}}"])[0]
        expected_arch = {"aarch64": "arm64", "x86_64": "amd64"}.get(engine_arch, engine_arch)
        for image in sorted({body["image"] for body in cfg["services"].values()}):
            template = '{"architecture":"{{.Architecture}}","os":"{{.Os}}","digests":{{json .RepoDigests}}}'
            value = json.loads(self.run(["docker", "image", "inspect", image, "--format", template])[0])
            require(value["os"] == "linux" and value["architecture"] == expected_arch, "Image architecture must match the Docker Engine")
            observed[image] = value
        return observed

    def cleanup(self):
        self.compose("down", "--volumes", "--remove-orphans", "--timeout", "10")
        self.no_containers()
        for resource in ["volume", "network"]:
            output = self.run(["docker", resource, "ls", "--filter",
                               f"label=com.docker.compose.project={self.project}", "--format", "{{.Name}}"])[0]
            require(not output, f"Isolated test {resource} resources remain")
        return "Only this unique smoke project's containers, volumes and networks removed"

    def execute(self):
        try:
            self.check("compose_configuration_and_exposure", self.config)
            self.check("base_broker_startup_and_health", lambda: self.up(base_only=True))
            self.check("base_management_authentication", lambda: self.management(base_only=True))
            self.check("base_clean_shutdown", lambda: (self.compose("down", "--timeout", "10", base_only=True), self.no_containers())[1])
            self.check("test_stack_startup_and_all_healthchecks", self.up)
            self.check("actual_native_image_architectures", self.image_architectures)
            self.check("nginx_configuration", lambda: self.compose("exec", "-T", "nginx", "nginx", "-t")[1])
            self.check("management_authentication_and_version", self.management)
            self.check("amqp_rejects_incorrect_credentials", self.reject_wrong_password)
            self.check("amqp_confirmed_persistent_publish", self.publish)
            self.check("nginx_round_robin_and_forwarded_headers", self.distribution)
            self.check("nginx_no_ambiguous_post_replay", self.no_unsafe_retry)
            self.check("nginx_survivor_after_fixture_stop", self.stop_upstream)
            self.check("nginx_recovery_after_fixture_recreation", self.recover_upstream)
            self.check("shutdown_preserving_durable_volume", lambda: (self.compose("down", "--timeout", "10"), self.no_containers())[1])
            self.check("repeated_start_without_manual_corrections", self.up)
            self.check("durable_consume_after_container_recreation", self.consume_after_recreation)
            self.result["status"] = "PASS"
        except Exception as error:
            self.result["error"] = self.scrub(error)
        finally:
            try:
                self.check("isolated_test_resource_cleanup", self.cleanup)
            except Exception as error:
                self.result["status"] = "FAIL"
                self.result["cleanup_error"] = self.scrub(error)
            self.result["seconds"] = round(time.perf_counter() - self.started, 3)
            self.result["finished_at"] = datetime.now(timezone.utc).isoformat()
        return self.result


def main():
    require(sys.version_info >= (3, 12), "Use Python 3.12 or newer for infrastructure verification")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Sanitized JSON evidence path")
    args = parser.parse_args()
    run_id = uuid.uuid4().hex[:10]
    project = "linqo-smoke-" + run_id
    username = "smoke_" + run_id
    password = secrets.token_urlsafe(32)
    with tempfile.TemporaryDirectory(prefix="linqo-smoke-") as folder:
        env_file = Path(folder) / ".env"
        fd = os.open(env_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as stream:
            stream.write(f"COMPOSE_PROJECT_NAME={project}\nRABBITMQ_DEFAULT_USER={username}\nRABBITMQ_DEFAULT_PASS={password}\nRABBITMQ_DEFAULT_VHOST=linqo-smoke\nRABBITMQ_MANAGEMENT_PORT=0\n")
        suite = Verification(env_file, project, username, password)
        suite.result["host"] = {"system": platform.system(), "architecture": platform.machine(),
                                "python": platform.python_version(), "pika": pika.__version__}
        result = suite.execute()
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    output = args.output or ROOT / "logs" / "infrastructure" / f"{timestamp}_{run_id}.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    serialized = json.dumps(result, indent=2) + "\n"
    require(password not in serialized, "Refusing to save evidence containing a password")
    output.write_text(serialized)
    print(f"{result['status']}: evidence saved to {output}", flush=True)
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
