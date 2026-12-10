import { useSearchParams } from "react-router-dom";
import { RefreshCw, ArrowUpRight, ChartNoAxesCombined } from "lucide-react";
import { api, timestamp, validCode } from "../lib/api";
import { useData } from "../hooks/useData";
import {
  Button,
  EmptyState,
  ErrorState,
  PageHeader,
  Skeleton,
} from "../components/ui";
import LinkPicker from "../components/LinkPicker";
import DailyChart from "../components/DailyChart";
export default function Analytics() {
  const [params, setParams] = useSearchParams();
  const code = params.get("code") || "";
  const result = useData(
    (s) =>
      validCode(code) ? api.analytics(code, s) : Promise.resolve(undefined),
    [code],
  );
  const data = result.data;
  return (
    <>
      <PageHeader
        title="Analytics"
        description="See where your links take you."
        actions={
          <Button secondary onClick={result.refresh}>
            <RefreshCw size={15} />
            Refresh
          </Button>
        }
      />
      <LinkPicker
        value={code}
        onChange={(v) => setParams(v ? { code: v } : {})}
      />
      {result.error && (
        <ErrorState message={result.error} retry={result.refresh} />
      )}
      {!code ? (
        <div className="workspace-surface">
          <EmptyState
            title="Every click tells a story"
            description="Select a link to explore its processed click activity."
          />
        </div>
      ) : !validCode(code) ? (
        <ErrorState message="Select a valid eight-character link code." />
      ) : result.loading ? (
        <Skeleton />
      ) : (
        data && (
          <>
            <section className="analytics-surface">
              <div className="metric-row">
                <div className="metric-main">
                  <span>
                    <ChartNoAxesCombined size={15} />
                    Total clicks
                  </span>
                  <strong>{data.total_clicks.toLocaleString()}</strong>
                  <small>All processed events</small>
                </div>
                <div className="metric-meta">
                  <span className="code-tag">/r/{code}</span>
                  <span>Last processed</span>
                  <strong>
                    {data.last_processed_at
                      ? timestamp(data.last_processed_at)
                      : "No events processed yet"}
                  </strong>
                </div>
              </div>
              <div className="chart-heading">
                <h2>Clicks over time</h2>
                <span>All available data · UTC</span>
              </div>
              <DailyChart points={data.daily_clicks} />
            </section>
            <p className="consistency-note">
              Recent clicks may take a moment to appear. Analytics are processed
              asynchronously.
              <br />
              <span>
                Snapshot {timestamp(data.as_of)} · Served by {data.served_by}
              </span>
            </p>
            <a className="text-link" href={"/reports?create=" + code}>
              Generate a CSV report <ArrowUpRight size={14} />
            </a>
          </>
        )
      )}
    </>
  );
}
