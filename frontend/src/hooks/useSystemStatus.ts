import { api, readiness } from "../lib/api";
import { fetchSystemStatus } from "../lib/monitoring";
import type { Probes } from "../lib/systemRows";
import type { SystemStatus } from "../types/api";
import { usePolling } from "./usePolling";
export const refreshInterval = 5000;
export type SystemView = {
  // Present only when monitoring answered with a valid snapshot.
  monitoring?: SystemStatus;
  // API-side probes, only run when monitoring is not available.
  probes?: Probes;
  checkedAt: string;
};
async function probeApi(signal: AbortSignal): Promise<Probes> {
  const [gateway, health, ready] = await Promise.allSettled([
    fetch("/nginx-healthz", {
      signal: AbortSignal.any([signal, AbortSignal.timeout(8000)]),
    }).then((r) => r.ok),
    api.health(signal),
    readiness(signal),
  ]);
  return {
    gatewayUp: gateway.status === "fulfilled" && gateway.value,
    servedBy: health.status === "fulfilled" ? health.value.served_by : undefined,
    ready: ready.status === "fulfilled" ? ready.value : undefined,
    readyFailed: ready.status === "rejected",
  };
}
// Monitoring is the source when it works. Any failure means fallback, never old data.
export async function loadSystemView(signal: AbortSignal): Promise<SystemView> {
  try {
    const monitoring = await fetchSystemStatus(signal);
    return { monitoring, checkedAt: new Date().toISOString() };
  } catch {
    if (signal.aborted) throw new DOMException("Aborted", "AbortError");
  }
  const probes = await probeApi(signal);
  return { probes, checkedAt: new Date().toISOString() };
}
export const useSystemStatus = () => usePolling(loadSystemView, refreshInterval);
