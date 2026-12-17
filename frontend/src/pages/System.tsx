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
import { observedInstances } from "../lib/api";
import { useSystemStatus } from "../hooks/useSystemStatus";
import {
  fallbackRows,
  fallbackSummary,
  monitoringRows,
  monitoringSummary,
  recentChanges,
  formatUtc,
  type RowIcon,
} from "../lib/systemRows";
import {
  Button,
  ErrorState,
  PageHeader,
  Skeleton,
  Status,
} from "../components/ui";
const icons: Record<RowIcon, typeof Server> = {
  network: Network,
  server: Server,
  radio: Radio,
  database: Database,
  layers: Layers,
  box: Box,
  zap: Zap,
  activity: Activity,
};
export default function System() {
  const result = useSystemStatus();
  const view = result.data;
  const monitoring = view?.monitoring;
  const instances = [...observedInstances];
  const rows = monitoring
    ? monitoringRows(monitoring)
    : fallbackRows(view?.probes, instances);
  const summary = monitoring
    ? monitoringSummary(monitoring)
    : fallbackSummary(view?.probes, view?.checkedAt ?? "");
  const changes = monitoring ? recentChanges(monitoring) : [];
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
          <span className="eyebrow">{summary.eyebrow}</span>
          <h2>{summary.heading}</h2>
          <p>{summary.detail}</p>
        </div>
        <Status state={summary.state} />
      </div>
      {result.error && (
        <ErrorState message={result.error} retry={result.refresh} />
      )}
      {view?.probes?.readyFailed && (
        <ErrorState
          message="The API readiness endpoint could not be reached."
          retry={result.refresh}
        />
      )}
      <section className="workspace-surface">
        <div className="section-heading">
          <h2>Components</h2>
          <span>
            {monitoring ? "Independent monitoring" : "Observed, not assumed"}
          </span>
        </div>
        {result.loading && !view ? (
          <Skeleton />
        ) : (
          rows.map(({ name, icon, state, detail, checkedAt }) => {
            const Icon = icons[icon];
            return (
              <div className="system-row" key={name}>
                <div className="component-icon">
                  <Icon size={18} />
                </div>
                <div>
                  <strong>{name}</strong>
                  <p>{detail}</p>
                  {monitoring && (
                    <p>
                      {checkedAt ? (
                        <>
                          Checked <time dateTime={checkedAt}>{formatUtc(checkedAt)}</time>
                        </>
                      ) : (
                        "Not checked yet"
                      )}
                    </p>
                  )}
                </div>
                <Status state={state} />
              </div>
            );
          })
        )}
      </section>
      {monitoring ? (
        <section className="workspace-surface system-changes">
          <div className="section-heading">
            <h2>Recent changes</h2>
            <span>Newest first · UTC</span>
          </div>
          {changes.length ? (
            <ul>
              {changes.map((change) => (
                <li key={change.key}>
                  <strong>{change.text}</strong>
                  <time dateTime={change.at}>{change.time}</time>
                </li>
              ))}
            </ul>
          ) : (
            <p className="system-changes-empty">
              No changes recorded since monitoring started.
            </p>
          )}
        </section>
      ) : (
        <div className="notice system-notice">
          <Info size={17} />
          <div>
            <strong>Limited monitoring coverage</strong>
            <p>
              These are API-side probes, not independent system monitoring. One
              healthy response does not verify both instances or every
              dependency. Observed serving identities:{" "}
              {instances.length ? instances.join(", ") : "none yet"}.
            </p>
          </div>
        </div>
      )}
    </>
  );
}
