"""Verify a built API image without adding public test endpoints."""
from datetime import datetime, timezone
from pathlib import Path
import argparse
import json
import subprocess
import time
import urllib.error
import urllib.request
import uuid

ROOT = Path(__file__).resolve().parents[2]
HTTP = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", default="linqo-api:b3")
    args = parser.parse_args()
    run_id = uuid.uuid4().hex[:10]
    names = []
    marker = "request-canary-" + run_id
    result = {"phase": "API process isolation", "status": "FAIL", "image": args.image,
              "started_at": datetime.now(timezone.utc).isoformat(), "checks": [], "commands": []}
    started = time.perf_counter()

    def run(command, timeout=30):
        result["commands"].append([str(part).replace(marker, "[CANARY]") for part in command])
        proc = subprocess.run(command, cwd=ROOT, text=True, capture_output=True, timeout=timeout)
        require(proc.returncode == 0, (proc.stderr + proc.stdout)[-3000:].replace(marker, "[CANARY]"))
        return (proc.stdout + proc.stderr).strip()

    def check(name, action):
        print("RUN " + name, flush=True)
        before = time.perf_counter()
        try:
            detail = action()
        except Exception as error:
            result["checks"].append({"name": name, "status": "FAIL", "error": str(error).replace(marker, "[CANARY]")})
            raise
        result["checks"].append({"name": name, "status": "PASS", "seconds": round(time.perf_counter() - before, 3), "detail": detail})
        print("PASS " + name, flush=True)

    def request(port, private=False):
        path = "/" + marker + "?token=" + marker if private else "/"
        req = urllib.request.Request(f"http://127.0.0.1:{port}{path}",
                                     data=marker.encode() if private else None,
                                     headers={"Authorization": "Bearer " + marker} if private else {})
        try:
            HTTP.open(req, timeout=2)
        except urllib.error.HTTPError as error:
            require(error.code == 404 and json.load(error)["error"]["code"] == "INVALID_REQUEST", "Expected sanitized contract-shaped route 404")
            return
        raise RuntimeError("Unknown route unexpectedly returned success")

    def startup():
        image = json.loads(run(["docker", "image", "inspect", args.image, "--format", "{{json .}} "]))
        engine = run(["docker", "version", "--format", "{{.Server.Arch}}"])
        require(image["Architecture"] == engine, f"Expected native {engine} build on this host")
        require(image["Config"]["User"] == "10001:10001", "Image user must be nonroot")
        observed = []
        probe = ("import os,json,platform,importlib.metadata as m; from pathlib import Path; "
                 "from app.main import create_app; a=create_app(); "
                 "print(json.dumps({'uid':os.getuid(),'instance_id':a.state.settings.instance_id,'routes':len(a.openapi()['paths']),"
                 "'python':platform.python_version(),'no_env_file':not Path('/app/.env').exists(),"
                 "'versions':{n:m.version(n) for n in ['fastapi','uvicorn','pydantic','starlette']}}))")
        for number in [1, 2]:
            name = "linqo-api-b3-" + run_id + "-" + str(number)
            names.append(name)
            run(["docker", "run", "-d", "--name", name, "--read-only", "--tmpfs", "/tmp:size=16m,mode=1777",
                 "--cap-drop", "ALL", "--security-opt", "no-new-privileges:true", "--memory", "256m", "--cpus", "1",
                 "--publish", "127.0.0.1::8000", "--env", f"LINQO_INSTANCE_ID=api-{number}",
                 "--env", "LINQO_ENVIRONMENT=test", "--env", "MONGODB_URI=mongodb://127.0.0.1:9/linqo",
                 "--env", "RABBITMQ_URL=amqp://127.0.0.1:9/", args.image])
            port = int(run(["docker", "port", name, "8000/tcp"]).rsplit(":", 1)[1])
            deadline = time.monotonic() + 20
            while True:
                try:
                    request(port)
                    break
                except (urllib.error.URLError, ConnectionError, TimeoutError):
                    require(time.monotonic() < deadline, "API process did not start within twenty seconds")
                    time.sleep(0.2)
            request(port, private=True)
            value = json.loads(run(["docker", "exec", name, "python", "-c", probe]))
            require(value["uid"] == 10001 and value["routes"] == 10 and value["no_env_file"], "Unexpected runtime privileges/routes/files")
            require(value["instance_id"] == f"api-{number}", "Instance configuration is not independent")
            observed.append(value)
        return {"image_id": image["Id"], "architecture": image["Architecture"], "instances": observed,
                "readonly_rootfs": True, "public_paths": 10}

    def log_privacy():
        observations = []
        for name in names:
            raw = run(["docker", "logs", name])
            require(marker not in raw, "Request path/query/header/body leaked into container logs")
            records = [json.loads(line) for line in raw.splitlines() if line.strip()]
            require(any(r["event"] == "application_started" for r in records), "Actual startup lifecycle log missing")
            requests = [r for r in records if r["event"] == "request_completed"]
            require(requests and all(r["status_code"] == 404 for r in requests), "Expected generic 404 request logs")
            observations.append({"container": name, "json_log_records": len(records), "request_canary_absent": True})
        return observations

    def shutdown():
        observed = []
        for name in names:
            run(["docker", "stop", "--time", "15", name], timeout=25)
            state = json.loads(run(["docker", "inspect", name, "--format", "{{json .State}} "]))
            require(not state["Running"] and state["ExitCode"] in (0, 143) and not state["OOMKilled"], "SIGTERM did not stop gracefully")
            logs = [json.loads(line) for line in run(["docker", "logs", name]).splitlines() if line.strip()]
            require(any(r["event"] == "application_stopped" for r in logs), "Actual shutdown lifecycle log missing")
            observed.append({"container": name, "exit_code": state["ExitCode"], "lifespan_shutdown": True})
        return observed

    def invalid_configuration():
        name = "linqo-api-b3-" + run_id + "-invalid"
        names.append(name)
        run(["docker", "run", "-d", "--name", name, "--network", "none", "--env", "LINQO_INSTANCE_ID=bad/" + marker, args.image])
        code = int(run(["docker", "wait", name], timeout=20))
        require(code != 0, "Invalid configuration unexpectedly started successfully")
        raw = run(["docker", "logs", name])
        require(marker not in raw, "Invalid configuration value leaked into startup logs")
        require("instance_id" in raw or "runtime_log" in raw, "Configuration failure was not observable")
        return {"exit_code": code, "sensitive_input_absent": True, "fails_closed": True}

    def cleanup():
        for name in names:
            run(["docker", "rm", "-f", name])
        remaining = run(["docker", "ps", "-a", "--filter", "name=linqo-api-b3-" + run_id, "--format", "{{.Names}} "])
        require(not remaining, "Temporary API verification containers remain")
        return "Only this run's uniquely named containers removed"

    try:
        check("native_nonroot_runtime_and_instance_isolation", startup)
        check("structured_request_log_privacy", log_privacy)
        check("sigterm_and_lifespan_shutdown", shutdown)
        check("invalid_configuration_fails_closed", invalid_configuration)
        result["status"] = "PASS"
    except Exception as error:
        result["error"] = str(error).replace(marker, "[CANARY]")
    finally:
        try:
            check("scoped_container_cleanup", cleanup)
        except Exception as error:
            result["status"] = "FAIL"
            result["cleanup_error"] = str(error)
    result["seconds"] = round(time.perf_counter() - started, 3)
    result["finished_at"] = datetime.now(timezone.utc).isoformat()
    output = ROOT / "logs" / "api" / (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "_container_" + run_id + ".json")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2) + "\n")
    print(result["status"] + ": " + str(output), flush=True)
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
