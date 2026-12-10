import { useState } from "react";
import {
  RefreshCw,
  Server,
  Network,
  Database,
  Layers,
  Box,
  Radio,
  Activity,
  Zap,
  Info,
} from "lucide-react";
import { api, observedInstances, readiness, timestamp } from "../lib/api";
import { unconfiguredMonitoring } from "../lib/monitoring";
import { useData } from "../hooks/useData";
import {
  Button,
  ErrorState,
  PageHeader,
  Skeleton,
  Status,
} from "../components/ui";
export default function System() {
  const [last, setLast] = useState("");
  const result = useData(async (signal) => {
    const [gateway, health, ready] = await Promise.allSettled([
      fetch("/nginx-healthz", {
        signal: AbortSignal.any([signal, AbortSignal.timeout(8000)]),
      }).then((r) => r.ok),
      api.health(signal),
      readiness(signal),
    ]);
    await unconfiguredMonitoring.observe(signal);
    setLast(new Date().toISOString());
    return { gateway, health, ready };
  }, []);
  const data = result.data;
  const ready =
    data?.ready.status === "fulfilled" ? data.ready.value : undefined;
  const health =
    data?.health.status === "fulfilled" ? data.health.value : undefined;
  const instances = [...observedInstances];
  const rows = [
    {
      name: "Nginx",
      icon: Network,
      state:
        data?.gateway.status === "fulfilled" && data.gateway.value
          ? "up"
          : data
            ? "down"
            : "unknown",
      detail: "Public gateway process probe · /nginx-healthz",
    },
    ...["api-1", "api-2"].map((id) => ({
      name: "API Instance " + id.slice(-1),
      icon: Server,
      state: health?.served_by === id ? "up" : "unknown",
      detail:
        health?.served_by === id
          ? "Liveness observed on this refresh"
          : instances.includes(id)
            ? "Previously observed as serving · no direct current probe"
            : "Not observed on this refresh",
    })),
    {
      name: "RabbitMQ",
      icon: Radio,
      state: ready?.dependencies.rabbitmq.status || "unknown",
      detail: "API transport probe · confirm, publish and consume",
    },
    {
      name: "MongoDB replica set",
      icon: Database,
      state: ready?.dependencies.mongodb.status || "unknown",
      detail: "API primary / majority write probe · member health unknown",
    },
    {
      name: "Analytics Worker",
      icon: Layers,
      state: "unknown",
      detail: "No monitoring observations available",
    },
    {
      name: "MinIO",
      icon: Box,
      state: "unknown",
      detail: "Object storage is not covered by the core API probe",
    },
    {
      name: "Serverless Function",
      icon: Zap,
      state: "unknown",
      detail: "No monitoring observations available",
    },
    {
      name: "Monitoring Service",
      icon: Activity,
      state: "unknown",
      detail: "Monitoring integration is not configured",
    },
  ];
  return (
    <>
      <PageHeader
        title="System"
        description="A clear view of what we can actually observe."
        actions={
          <Button secondary onClick={result.refresh} busy={result.loading}>
            <RefreshCw size={15} />
            Refresh checks
          </Button>
        }
      />
      <div className="system-summary">
        <div>
          <span className="eyebrow">Core API readiness</span>
          <h2>
            {ready
              ? ready.status === "ready"
                ? "Ready to serve"
                : "Dependencies need attention"
              : "No readiness observation"}
          </h2>
          <p>
            {last
              ? "Last checked " + timestamp(last)
              : "Running bounded dependency checks…"}
          </p>
        </div>
        <Status
          state={ready?.status === "ready" ? "up" : ready ? "down" : "unknown"}
        />
      </div>
      {result.error && (
        <ErrorState message={result.error} retry={result.refresh} />
      )}
      {data?.ready.status === "rejected" && (
        <ErrorState
          message="The API readiness endpoint could not be reached."
          retry={result.refresh}
        />
      )}
      <section className="workspace-surface">
        <div className="section-heading">
          <h2>Components</h2>
          <span>Observed, not assumed</span>
        </div>
        {result.loading && !data ? (
          <Skeleton />
        ) : (
          rows.map(({ name, icon: Icon, state, detail }) => (
            <div className="system-row" key={name}>
              <div className="component-icon">
                <Icon size={18} />
              </div>
              <div>
                <strong>{name}</strong>
                <p>{detail}</p>
              </div>
              <Status state={state} />
            </div>
          ))
        )}
      </section>
      <div className="notice system-notice">
        <Info size={17} />
        <div>
          <strong>Limited monitoring coverage</strong>
          <p>
            These are API-side probes, not independent system monitoring. One
            healthy response does not verify both instances or every dependency.
            Observed serving identities:{" "}
            {instances.length ? instances.join(", ") : "none yet"}.
          </p>
        </div>
      </div>
    </>
  );
}
