"""Create local-only broker credentials without printing or overwriting them."""
from pathlib import Path
import os
import secrets
import subprocess


def main():
    root = Path(__file__).resolve().parents[1]
    target = root / ".env"
    ignored = subprocess.run(
        ["git", "check-ignore", "--no-index", "-q", ".env"], cwd=root
    ).returncode == 0
    tracked = subprocess.check_output(
        ["git", "ls-files", "--", ".env"], cwd=root, text=True
    ).strip()
    if not ignored or tracked:
        raise SystemExit("Refusing to create credentials: .env must be ignored and untracked.")
    values = (
        "COMPOSE_PROJECT_NAME=linqo\n"
        "RABBITMQ_DEFAULT_USER=linqo_local\n"
        f"RABBITMQ_DEFAULT_PASS={secrets.token_urlsafe(32)}\n"
        "RABBITMQ_DEFAULT_VHOST=linqo\n"
        "RABBITMQ_MANAGEMENT_PORT=15672\n"
    )
    try:
        fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        raise SystemExit("Existing .env preserved. No credentials were changed.")
    with os.fdopen(fd, "w") as stream:
        stream.write(values)
    print("Created ignored .env with mode 0600. Credentials are not printed.")


if __name__ == "__main__":
    main()
