// Pure helpers that turn monitoring or API-probe data into what System shows.
import { timestamp } from "./api";
import type {
  ComponentDetails,
  ComponentName,
  MonitoredComponent,
  Readiness,
  SystemStatus,
} from "../types/api";
export type RowIcon =
  | "network"
  | "server"
  | "radio"
  | "database"
  | "layers"
  | "box"
  | "zap"
  | "activity";
export type SystemRow = {
  name: string;
  icon: RowIcon;
  state: string;
  detail: string;
  checkedAt?: string | null;
};
export type Summary = {
  eyebrow: string;
  heading: string;
  detail: string;
  state: string;
};
// What the API-side probes observed on one refresh.
export type Probes = {
  gatewayUp: boolean;
  servedBy?: string;
  ready?: Readiness;
  readyFailed: boolean;
};
export const eventLimit = 10;
const shown: { id: ComponentName; name: string; icon: RowIcon }[] = [
  { id: "nginx", name: "Nginx", icon: "network" },
  { id: "api-1", name: "API Instance 1", icon: "server" },
  { id: "api-2", name: "API Instance 2", icon: "server" },
  { id: "rabbitmq", name: "RabbitMQ", icon: "radio" },
  { id: "mongodb", name: "MongoDB replica set", icon: "database" },
  { id: "worker", name: "Analytics Worker", icon: "layers" },
  { id: "minio", name: "MinIO", icon: "box" },
  { id: "report-generator", name: "Serverless Function", icon: "zap" },
];
// Text comes from the network: keep it short. React renders it as plain text.
const clip = (value: unknown, max = 48) => String(value).slice(0, max);
export function formatUtc(value: string) {
  return new Date(value).toISOString().slice(0, 19).replace("T", " ") + " UTC";
}
const errorText: Record<string, string> = {
  timeout: "Check timed out",
  unreachable: "Could not be reached",
  not_ready: "Reported not ready",
  invalid_response: "Gave an unexpected response",
  check_failed: "A check failed",
  stale: "Observation is out of date",
};
// These errors mean the facts in `details` cannot be trusted or are missing.
const overridesFacts = ["timeout", "unreachable", "invalid_response", "stale"];
const count = (value: unknown) => (typeof value === "number" ? value : "?");
function aliveAndReady(d: ComponentDetails) {
  if (d.alive === undefined && d.ready === undefined) return "";
  if (d.alive === false) return "Not responding";
  if (d.alive !== true || typeof d.ready !== "boolean") return "";
  return d.ready === false ? "Alive, but not ready" : "Alive and ready";
}
const members = ["mongo1", "mongo2", "mongo3"];
function mongoFacts(d: ComponentDetails) {
  if (d.primary === undefined && d.mongo1 === undefined) return "";
  const healthy = members.filter(
    (m) => d[m] === "primary" || d[m] === "secondary",
  ).length;
  const parts = [
    d.primary ? "Primary " + clip(d.primary) : "No primary",
    `${healthy} of ${members.length} members healthy`,
  ];
  if (d.majority_write === false) parts.push("majority write failing");
  return parts.join(" · ");
}
function workerFacts(d: ComponentDetails) {
  if (d.alive === undefined) return "";
  if (d.alive === false) return "Not responding";
  const problems = [
    d.clicks_consumer === false && "clicks consumer stopped",
    d.reports_consumer === false && "reports consumer stopped",
    d.mongodb === false && "cannot reach MongoDB",
  ].filter(Boolean);
  if (problems.length) return "Alive, but " + problems.join(", ");
  return d.alive === true &&
    d.clicks_consumer === true &&
    d.reports_consumer === true &&
    d.mongodb === true
    ? "Alive and consuming clicks and reports"
    : "";
}
function rabbitFacts(d: ComponentDetails) {
  if (d.round_trip === undefined && d.clicks_queued === undefined) return "";
  const queues = `Clicks queued ${count(d.clicks_queued)} · reports ${count(d.reports_queued)} · dead letters ${count(d.dead_letters)}`;
  return d.round_trip === false ? "Round trip failed · " + queues : queues;
}
function facts(id: ComponentName, d: ComponentDetails) {
  switch (id) {
    case "nginx":
      if (d.routes_to_api === undefined) return "";
      if (!d.routes_to_api) return "Cannot route to the API";
      if (d.routes_to_frontend === undefined) return "Routes to the API";
      return d.routes_to_frontend
        ? "Routes to the API and frontend"
        : "Routes to the API, cannot route to the frontend";
    case "api-1":
    case "api-2":
    case "report-generator":
      return aliveAndReady(d);
    case "rabbitmq":
      return rabbitFacts(d);
    case "mongodb":
      return mongoFacts(d);
    case "worker":
      return workerFacts(d);
    case "minio":
      if (d.bucket_access === undefined) return "";
      return d.bucket_access ? "Bucket accessible" : "Bucket not accessible";
  }
}
export function describeComponent(component: MonitoredComponent) {
  const code = component.error ?? "";
  const reason = errorText[code] ?? (code ? "A check failed" : "");
  if (overridesFacts.includes(code)) return reason;
  const text = facts(component.name, component.details);
  if (text) return text;
  if (reason) return reason;
  return component.status === "unknown"
    ? "No recent observation"
    : "No details reported";
}
export function monitoringRows(status: SystemStatus): SystemRow[] {
  const rows: SystemRow[] = shown.map(({ id, name, icon }) => {
    const component = status.components.find((c) => c.name === id)!;
    return {
      name,
      icon,
      state: component.status,
      detail: describeComponent(component),
      checkedAt: component.checked_at,
    };
  });
  rows.push({
    name: "Monitoring Service",
    icon: "activity",
    state: "up",
    detail: `Reporting every ${status.poll_interval_seconds} s`,
    checkedAt: status.generated_at,
  });
  return rows;
}
const overall: Record<string, string> = {
  up: "All systems operational",
  degraded: "Some components are degraded",
  down: "Service outage",
  unknown: "No component observed yet",
};
export function monitoringSummary(status: SystemStatus): Summary {
  return {
    eyebrow: "System status",
    heading: overall[status.status],
    detail: "Last checked " + formatUtc(status.generated_at),
    state: status.status,
  };
}
// Fallback: what the API-side probes observe, unknown for everything else.
export function fallbackRows(
  probes: Probes | undefined,
  observedInstances: string[],
): SystemRow[] {
  const ready = probes?.ready;
  return [
    {
      name: "Nginx",
      icon: "network",
      state: probes ? (probes.gatewayUp ? "up" : "down") : "unknown",
      detail: "Public gateway process probe · /nginx-healthz",
    },
    ...["api-1", "api-2"].map((id): SystemRow => {
      const serving = probes?.servedBy === id;
      return {
        name: "API Instance " + id.slice(-1),
        icon: "server",
        state: serving ? "up" : "unknown",
        detail: serving
          ? "Liveness observed on this refresh"
          : observedInstances.includes(id)
            ? "Previously observed as serving · no direct current probe"
            : "Not observed on this refresh",
      };
    }),
    {
      name: "RabbitMQ",
      icon: "radio",
      state: ready?.dependencies.rabbitmq.status || "unknown",
      detail: "API transport probe · confirm, publish and consume",
    },
    {
      name: "MongoDB replica set",
      icon: "database",
      state: ready?.dependencies.mongodb.status || "unknown",
      detail: "API primary / majority write probe · member health unknown",
    },
    {
      name: "Analytics Worker",
      icon: "layers",
      state: "unknown",
      detail: "No monitoring observations available",
    },
    {
      name: "MinIO",
      icon: "box",
      state: "unknown",
      detail: "Object storage is not covered by the core API probe",
    },
    {
      name: "Serverless Function",
      icon: "zap",
      state: "unknown",
      detail: "No monitoring observations available",
    },
    {
      name: "Monitoring Service",
      icon: "activity",
      state: "unknown",
      detail: "Monitoring is not available · showing API-side probes only",
    },
  ];
}
export function fallbackSummary(
  probes: Probes | undefined,
  checkedAt: string,
): Summary {
  const ready = probes?.ready;
  return {
    eyebrow: "Core API readiness",
    heading: ready
      ? ready.status === "ready"
        ? "Ready to serve"
        : "Dependencies need attention"
      : "No readiness observation",
    detail: checkedAt
      ? "Last checked " + timestamp(checkedAt)
      : "Running bounded dependency checks…",
    state: ready?.status === "ready" ? "up" : ready ? "down" : "unknown",
  };
}
// Newest first, capped. Sorted again here so the order never depends on the server.
export function recentChanges(status: SystemStatus) {
  return [...status.events]
    .sort((a, b) => Date.parse(b.at) - Date.parse(a.at))
    .slice(0, eventLimit)
    .map((event, index) => ({
      key: `${event.at}-${event.component}-${index}`,
      at: event.at,
      time: formatUtc(event.at),
      text: describeEvent(event),
    }));
}
export function describeEvent(event: SystemStatus["events"][number]) {
  const component = clip(event.component);
  const from = event.from === null ? "none" : clip(event.from);
  const to = event.to === null ? "none" : clip(event.to);
  if (event.type === "primary_changed")
    return `${component} primary changed from ${from} to ${to}`;
  if (event.from === null) return `${component} first observed as ${to}`;
  return `${component} changed from ${from} to ${to}`;
}
