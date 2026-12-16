import { describe, it, expect, vi } from "vitest";
import { act, render, renderHook, screen } from "@testing-library/react";
import { fetchSystemStatus, parseSystemStatus } from "../../src/lib/monitoring";
import {
  describeEvent,
  fallbackRows,
  monitoringRows,
  monitoringSummary,
  recentChanges,
} from "../../src/lib/systemRows";
import { usePolling } from "../../src/hooks/usePolling";
import { loadSystemView } from "../../src/hooks/useSystemStatus";
import System from "../../src/pages/System";
import type { ComponentName, SystemStatus } from "../../src/types/api";
const at = "2026-12-15T10:20:30Z";
const healthyDetails: Record<ComponentName, object> = {
  nginx: { routes_to_api: true, routes_to_frontend: true },
  "api-1": { alive: true, ready: true },
  "api-2": { alive: true, ready: true },
  rabbitmq: {
    round_trip: true,
    clicks_queued: 0,
    reports_queued: 0,
    dead_letters: 0,
  },
  mongodb: {
    primary: "mongo2",
    majority_write: true,
    mongo1: "secondary",
    mongo2: "primary",
    mongo3: "secondary",
  },
  worker: {
    alive: true,
    clicks_consumer: true,
    reports_consumer: true,
    mongodb: true,
  },
  "report-generator": { alive: true, ready: true },
  minio: { bucket_access: true },
};
const snapshot = (
  status: string,
  patch: Record<string, object> = {},
  events: object[] = [],
) => ({
  status,
  generated_at: at,
  poll_interval_seconds: 5,
  stale_after_seconds: 15,
  components: Object.entries(healthyDetails).map(([name, details]) => ({
    name,
    status: "up",
    checked_at: at,
    duration_ms: 12,
    error: null,
    details,
    ...patch[name],
  })),
  events,
});
const row = (status: SystemStatus, name: string) =>
  monitoringRows(status).find((r) => r.name === name)!;
describe("monitoring snapshots", () => {
  it("healthy: every component and the monitoring row are up", () => {
    const status = parseSystemStatus(snapshot("up"));
    const rows = monitoringRows(status);
    expect(rows).toHaveLength(9);
    expect(rows.every((r) => r.state === "up")).toBe(true);
    expect(row(status, "MongoDB replica set").detail).toBe(
      "Primary mongo2 · 3 of 3 members healthy",
    );
    expect(row(status, "RabbitMQ").detail).toBe(
      "Clicks queued 0 · reports 0 · dead letters 0",
    );
    expect(monitoringSummary(status).heading).toBe("All systems operational");
    expect(row(status, "Nginx").checkedAt).toBe(at);
    expect(row(status, "Nginx").detail).toBe("Routes to the API and frontend");
  });
  it("degraded: explains what is wrong in plain English", () => {
    const status = parseSystemStatus(
      snapshot("degraded", {
        "api-2": {
          status: "degraded",
          error: "not_ready",
          details: { alive: true, ready: false },
        },
        mongodb: {
          status: "degraded",
          details: {
            primary: "mongo2",
            majority_write: true,
            mongo1: "unreachable",
            mongo2: "primary",
            mongo3: "secondary",
          },
        },
      }),
    );
    expect(row(status, "API Instance 2")).toMatchObject({
      state: "degraded",
      detail: "Alive, but not ready",
    });
    expect(row(status, "MongoDB replica set").detail).toBe(
      "Primary mongo2 · 2 of 3 members healthy",
    );
    expect(monitoringSummary(status).state).toBe("degraded");
  });
  it("does not infer consumers or readiness from liveness alone", () => {
    const partial = {
      status: "degraded",
      error: "check_failed",
      details: { alive: true },
    };
    const status = parseSystemStatus(
      snapshot("degraded", { worker: partial, "api-1": partial }),
    );
    expect(row(status, "Analytics Worker").detail).toBe("A check failed");
    expect(row(status, "API Instance 1").detail).toBe("A check failed");
  });
  it("outage: errors and missing observations are readable", () => {
    const status = parseSystemStatus(
      snapshot("down", {
        rabbitmq: {
          status: "down",
          error: "unreachable",
          details: {},
        },
        worker: {
          status: "unknown",
          checked_at: null,
          error: "stale",
          details: {},
        },
        minio: { status: "unknown", checked_at: null, details: {} },
      }),
    );
    expect(row(status, "RabbitMQ")).toMatchObject({
      state: "down",
      detail: "Could not be reached",
    });
    expect(row(status, "Analytics Worker").detail).toBe(
      "Observation is out of date",
    );
    expect(row(status, "MinIO").detail).toBe("No recent observation");
    expect(monitoringSummary(status).heading).toBe("Service outage");
  });
  it("describes a primary change and lists at most 10 newest events first", () => {
    expect(
      describeEvent({
        at,
        type: "primary_changed",
        component: "mongodb",
        from: "mongo2",
        to: "mongo1",
      }),
    ).toBe("mongodb primary changed from mongo2 to mongo1");
    const events = Array.from({ length: 12 }, (_, i) => ({
      at: `2026-12-15T10:00:${String(i).padStart(2, "0")}Z`,
      type: "status_changed",
      component: "nginx",
      from: "up",
      to: "down",
    }));
    const changes = recentChanges(
      parseSystemStatus(snapshot("up", {}, events)),
    );
    expect(changes).toHaveLength(10);
    expect(changes[0].time).toBe("2026-12-15 10:00:11 UTC");
  });
});
describe("fetchSystemStatus", () => {
  it("returns a valid snapshot with no-store caching", async () => {
    const fetcher = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValue(Response.json(snapshot("up")));
    expect((await fetchSystemStatus()).status).toBe("up");
    expect(fetcher.mock.calls[0][0]).toBe("/api/v1/status");
    expect(fetcher.mock.calls[0][1]).toMatchObject({ cache: "no-store" });
  });
  it.each([
    ["502", () => new Response("bad gateway", { status: 502 })],
    ["non-JSON", () => new Response("<html></html>", { status: 200 })],
    ["wrong shape", () => Response.json({ status: "up" })],
    [
      "missing components",
      () => Response.json({ ...snapshot("up"), components: [] }),
    ],
    [
      "unknown state",
      () => Response.json(snapshot("up", { nginx: { status: "great" } })),
    ],
  ])("rejects %s", async (_name, make) => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(make());
    await expect(fetchSystemStatus()).rejects.toThrow();
  });
  it("rejects on network error", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new TypeError("offline"));
    await expect(fetchSystemStatus()).rejects.toThrow();
  });
});
describe("fallback", () => {
  it("falls back to API probes when monitoring fails or is malformed", async () => {
    const ready = {
      status: "not_ready",
      served_by: "api-1",
      dependencies: {
        mongodb: { status: "up", checked_at: at },
        rabbitmq: { status: "down", checked_at: at },
      },
    };
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url === "/api/v1/status") return Response.json({ nope: true });
      if (url === "/nginx-healthz") return new Response("ok");
      if (url === "/healthz")
        return Response.json({ status: "ok", served_by: "api-1" });
      return Response.json(ready, { status: 503 });
    });
    const view = await loadSystemView(new AbortController().signal);
    expect(view.monitoring).toBeUndefined();
    const rows = fallbackRows(view.probes, ["api-1"]);
    const state = (name: string) => rows.find((r) => r.name === name)!.state;
    expect(state("RabbitMQ")).toBe("down");
    expect(state("Nginx")).toBe("up");
    expect(state("API Instance 1")).toBe("up");
    expect(state("Analytics Worker")).toBe("unknown");
    expect(state("Monitoring Service")).toBe("unknown");
  });
  it("page shows monitoring data, then fallback when a refresh fails", async () => {
    vi.useFakeTimers();
    let monitoringWorks = true;
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url === "/api/v1/status")
        return monitoringWorks
          ? Response.json(snapshot("up"))
          : new Response("", { status: 502 });
      if (url === "/nginx-healthz") return new Response("ok");
      if (url === "/healthz") return new Response("{}", { status: 500 });
      return new Response("{}", { status: 500 });
    });
    render(<System />);
    await act(async () => vi.advanceTimersByTimeAsync(0));
    expect(screen.getByText("All systems operational")).toBeTruthy();
    expect(screen.getByText("Recent changes")).toBeTruthy();
    expect(screen.getByText(/No changes recorded/)).toBeTruthy();
    monitoringWorks = false;
    await act(async () => vi.advanceTimersByTimeAsync(5000));
    expect(screen.queryByText("All systems operational")).toBeNull();
    expect(screen.getByText("No readiness observation")).toBeTruthy();
    expect(screen.getByText("Limited monitoring coverage")).toBeTruthy();
  });
});
describe("usePolling", () => {
  it("repeats without overlap, keeps data while loading, and stops on unmount", async () => {
    vi.useFakeTimers();
    let release!: (value: number) => void;
    const load = vi
      .fn<(signal: AbortSignal) => Promise<number>>()
      .mockResolvedValueOnce(1)
      .mockImplementationOnce(
        () => new Promise<number>((resolve) => (release = resolve)),
      )
      .mockResolvedValue(3);
    const hook = renderHook(() => usePolling(load, 5000));
    await act(async () => {});
    expect(hook.result.current.data).toBe(1);
    await act(async () => vi.advanceTimersByTimeAsync(5000));
    expect(load).toHaveBeenCalledTimes(2);
    expect(hook.result.current.data).toBe(1);
    expect(hook.result.current.loading).toBe(true);
    await act(async () => vi.advanceTimersByTimeAsync(20000));
    expect(load).toHaveBeenCalledTimes(2);
    await act(async () => release(2));
    expect(hook.result.current.data).toBe(2);
    await act(async () => vi.advanceTimersByTimeAsync(5000));
    expect(load).toHaveBeenCalledTimes(3);
    const signal = load.mock.calls[2][0];
    hook.unmount();
    expect(signal.aborted).toBe(true);
    await act(async () => vi.advanceTimersByTimeAsync(30000));
    expect(load).toHaveBeenCalledTimes(3);
  });
  it("waits while the tab is hidden and resumes when visible", async () => {
    vi.useFakeTimers();
    const hidden = vi.spyOn(document, "hidden", "get").mockReturnValue(false);
    const load = vi.fn().mockResolvedValue(1);
    renderHook(() => usePolling(load, 5000));
    await act(async () => {});
    hidden.mockReturnValue(true);
    await act(async () => vi.advanceTimersByTimeAsync(20000));
    expect(load).toHaveBeenCalledTimes(1);
    hidden.mockReturnValue(false);
    await act(async () => {
      document.dispatchEvent(new Event("visibilitychange"));
    });
    expect(load).toHaveBeenCalledTimes(2);
  });
});
