import type {
  ComponentDetails,
  ComponentName,
  ComponentState,
  MonitoredComponent,
  MonitoringEvent,
  SystemStatus,
} from "../types/api";
// Contract: api/monitoring.yaml, GET /api/v1/status (same origin).
export const componentNames: ComponentName[] = [
  "nginx",
  "api-1",
  "api-2",
  "rabbitmq",
  "mongodb",
  "worker",
  "report-generator",
  "minio",
];
const states: ComponentState[] = ["up", "degraded", "down", "unknown"];
const eventTypes = ["status_changed", "primary_changed"];
const isObject = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);
const isState = (value: unknown): value is ComponentState =>
  states.includes(value as ComponentState);
const isTime = (value: unknown): value is string =>
  typeof value === "string" && !Number.isNaN(Date.parse(value));
const isTimeOrNull = (value: unknown) => value === null || isTime(value);
const isTextOrNull = (value: unknown) =>
  value === null || typeof value === "string";
function parseDetails(value: unknown): ComponentDetails {
  if (!isObject(value)) throw new Error("Monitoring details are malformed.");
  const details: ComponentDetails = {};
  for (const [key, item] of Object.entries(value))
    if (
      item === null ||
      ["string", "number", "boolean"].includes(typeof item)
    )
      details[key] = item as ComponentDetails[string];
  return details;
}
function parseComponent(value: unknown): MonitoredComponent {
  if (
    !isObject(value) ||
    !componentNames.includes(value.name as ComponentName) ||
    !isState(value.status) ||
    !isTimeOrNull(value.checked_at) ||
    !isTextOrNull(value.error ?? null)
  )
    throw new Error("Monitoring component is malformed.");
  return {
    name: value.name as ComponentName,
    status: value.status,
    checked_at: value.checked_at as string | null,
    duration_ms:
      typeof value.duration_ms === "number" ? value.duration_ms : null,
    error: (value.error ?? null) as string | null,
    details: parseDetails(value.details),
  };
}
function parseEvent(value: unknown): MonitoringEvent {
  if (
    !isObject(value) ||
    !isTime(value.at) ||
    !eventTypes.includes(value.type as string) ||
    typeof value.component !== "string" ||
    !isTextOrNull(value.from) ||
    !isTextOrNull(value.to)
  )
    throw new Error("Monitoring event is malformed.");
  return value as MonitoringEvent;
}
// Basic shape check: everything the page renders must be present and typed.
export function parseSystemStatus(body: unknown): SystemStatus {
  if (
    !isObject(body) ||
    !isState(body.status) ||
    !isTime(body.generated_at) ||
    typeof body.poll_interval_seconds !== "number" ||
    typeof body.stale_after_seconds !== "number" ||
    !Array.isArray(body.components) ||
    !Array.isArray(body.events)
  )
    throw new Error("Monitoring returned an unexpected shape.");
  const components = body.components.map(parseComponent);
  const names = new Set(components.map((c) => c.name));
  if (
    components.length !== componentNames.length ||
    names.size !== componentNames.length
  )
    throw new Error("Monitoring did not report every component.");
  return {
    status: body.status,
    generated_at: body.generated_at,
    poll_interval_seconds: body.poll_interval_seconds,
    stale_after_seconds: body.stale_after_seconds,
    components,
    events: body.events.map(parseEvent),
  };
}
// Rejects on any failure so the caller can fall back to API-side probes.
export async function fetchSystemStatus(
  signal?: AbortSignal,
): Promise<SystemStatus> {
  const timeout = AbortSignal.timeout(5000);
  const response = await fetch("/api/v1/status", {
    cache: "no-store",
    signal: signal ? AbortSignal.any([signal, timeout]) : timeout,
  });
  if (!response.ok)
    throw new Error(`Monitoring is unavailable (${response.status}).`);
  let body: unknown;
  try {
    body = await response.json();
  } catch {
    throw new Error("Monitoring returned a non-JSON response.");
  }
  return parseSystemStatus(body);
}
