"""Prometheus text exposition format 0.0.4, rendered from Monitor.snapshot()."""
from collections.abc import Iterable

from .monitor import MEMBER_PREFIX

CONTENT_TYPE = "text/plain; version=0.0.4; charset=utf-8"

STATE_VALUES = {"up": 2, "degraded": 1, "down": 0}
UNKNOWN_STATE_VALUE = -1
MEMBER_VALUES = {"primary": 2, "secondary": 1}  # any other role, or unreachable, is 0
QUEUES = {"clicks": "clicks_queued", "reports": "reports_queued", "dead_letters": "dead_letters"}

Sample = tuple[dict[str, str], float | int]


def state_value(status: str) -> int:
    return STATE_VALUES.get(status, UNKNOWN_STATE_VALUE)


def escape_label_value(value: str) -> str:
    """The format requires \\, " and newline to be escaped inside a label value."""
    return value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def render_sample(name: str, labels: dict[str, str], value: float | int) -> str:
    if not labels:
        return f"{name} {value}"
    pairs = ",".join(f'{key}="{escape_label_value(text)}"' for key, text in labels.items())
    return f"{name}{{{pairs}}} {value}"


def render_family(name: str, help_text: str, samples: Iterable[Sample]) -> list[str]:
    """HELP and TYPE are always written, even when no sample is left to export."""
    lines = [f"# HELP {name} {help_text}", f"# TYPE {name} gauge"]
    lines.extend(render_sample(name, labels, value) for labels, value in samples)
    return lines


def is_number(value: object) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)  # bool is an int in Python


def fresh_components(snapshot: dict) -> list[dict]:
    """Stale means status unknown. Their old facts must not be exported as current."""
    return [component for component in snapshot["components"] if component["status"] != "unknown"]


def duration_samples(snapshot: dict) -> list[Sample]:
    return [
        ({"component": component["name"]}, component["duration_ms"] / 1000)
        for component in fresh_components(snapshot)
        if is_number(component["duration_ms"])
    ]


def queue_samples(snapshot: dict) -> list[Sample]:
    samples = []
    for component in fresh_components(snapshot):
        if component["name"] != "rabbitmq":
            continue
        for queue, key in QUEUES.items():
            value = component["details"].get(key)
            if is_number(value):
                samples.append(({"queue": queue}, value))
    return samples


def mongodb_details(snapshot: dict) -> dict:
    for component in fresh_components(snapshot):
        if component["name"] == "mongodb":
            return component["details"]
    return {}


def member_samples(snapshot: dict) -> list[Sample]:
    details = mongodb_details(snapshot)
    return [
        ({"member": key}, MEMBER_VALUES.get(role, 0))
        for key, role in sorted(details.items())
        if key.startswith(MEMBER_PREFIX) and isinstance(role, str)
    ]


def majority_write_samples(snapshot: dict) -> list[Sample]:
    value = mongodb_details(snapshot).get("majority_write")
    if not isinstance(value, bool):
        return []
    return [({}, int(value))]


def render_metrics(snapshot: dict) -> str:
    lines = render_family(
        "linqo_system_state",
        "Overall state: 2 up, 1 degraded, 0 down, -1 unknown.",
        [({}, state_value(snapshot["status"]))],
    )
    lines += render_family(
        "linqo_component_state",
        "State of one component: 2 up, 1 degraded, 0 down, -1 unknown.",
        [({"component": c["name"]}, state_value(c["status"])) for c in snapshot["components"]],
    )
    lines += render_family(
        "linqo_component_check_duration_seconds",
        "Duration of the last finished check of a component.",
        duration_samples(snapshot),
    )
    lines += render_family(
        "linqo_queue_messages",
        "Messages in a RabbitMQ queue at the last fresh check.",
        queue_samples(snapshot),
    )
    lines += render_family(
        "linqo_mongodb_member_state",
        "Replica set member role: 2 primary, 1 secondary, 0 other or unreachable.",
        member_samples(snapshot),
    )
    lines += render_family(
        "linqo_mongodb_majority_write",
        "1 if the last majority write succeeded, 0 if it failed.",
        majority_write_samples(snapshot),
    )
    return "\n".join(lines) + "\n"
