import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Plus, Download, RefreshCw, FileText } from "lucide-react";
import { api, date, download, timestamp, validCode } from "../lib/api";
import { useData } from "../hooks/useData";
import type { Report } from "../types/api";
import {
  Button,
  EmptyState,
  ErrorState,
  IconButton,
  LoadMore,
  PageHeader,
  Skeleton,
  Status,
  useToast,
} from "../components/ui";
import GenerateReport, { storedIntent } from "../features/GenerateReport";
import { useReportPoll } from "../hooks/useReportPoll";
export default function Reports() {
  const [params, setParams] = useSearchParams();
  const filter = params.get("code") || "";
  const valid = !filter || validCode(filter);
  const list = useData(
    (s) =>
      valid
        ? api.reports(null, filter, s)
        : Promise.reject(Error("Use an eight-character link code.")),
    [filter],
  );
  const [items, setItems] = useState<Report[]>([]);
  const [cursor, setCursor] = useState<string | null>(null);
  const [more, setMore] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [filterInput, setFilterInput] = useState(filter);
  const [show, setShow] = useState(params.has("create"));
  const [selected, setSelected] = useState<Report>();
  const toast = useToast();
  useEffect(() => {
    if (list.data) {
      setItems(list.data.items);
      setCursor(list.data.next_cursor);
      setMore(list.data.has_more);
    }
  }, [list.data]);
  const update = useCallback((job: Report) => {
    setSelected(job);
    setItems((v) => v.map((x) => (x.job_id === job.job_id ? job : x)));
  }, []);
  const polling = useReportPoll(params.get("job") || "", update);
  const [resumeIntent, setResumeIntent] = useState(storedIntent);
  useEffect(() => setSelected(undefined), [params.get("job")]);
  async function getFile(id: string) {
    setError("");
    try {
      await download(id);
      toast("Report downloaded");
    } catch (e) {
      setError((e as Error).message);
    }
  }
  return (
    <>
      <PageHeader
        title="Reports"
        description="Your insights, ready to take with you."
        actions={
          <Button onClick={() => setShow(true)}>
            <Plus size={16} />
            Generate report
          </Button>
        }
      />
      {resumeIntent && !show && (
        <div className="notice">
          <span>An earlier report request is preserved for safe retry.</span>
          <Button secondary onClick={() => setShow(true)}>
            Resume request
          </Button>
        </div>
      )}
      {params.get("job") && (
        <div className="selected-report">
          <div>
            <span className="eyebrow">Selected report</span>
            <strong className="mono">{params.get("job")}</strong>
            <small>{polling.state || "Latest status received"}</small>
            {selected && (
              <dl className="report-metadata">
                <div>
                  <dt>Link</dt>
                  <dd>{selected.code} · CSV</dd>
                </div>
                <div>
                  <dt>Requested</dt>
                  <dd>{timestamp(selected.requested_at)}</dd>
                </div>
                {selected.snapshot_at && (
                  <div>
                    <dt>Snapshot</dt>
                    <dd>{timestamp(selected.snapshot_at)}</dd>
                  </div>
                )}
                {selected.completed_at && (
                  <div>
                    <dt>Completed</dt>
                    <dd>{timestamp(selected.completed_at)}</dd>
                  </div>
                )}
              </dl>
            )}
            {selected?.error && <small>{selected.error.message}</small>}
          </div>
          <div className="row-actions">
            {selected && <Status state={selected.status} />}
            {selected?.status === "completed" && (
              <Button secondary onClick={() => getFile(selected.job_id)}>
                <Download size={15} />
                Download CSV
              </Button>
            )}
            <IconButton label="Resume status checks" onClick={polling.resume}>
              <RefreshCw size={16} />
            </IconButton>
            <button
              className="text-button"
              onClick={() => setParams(filter ? { code: filter } : {})}
            >
              Dismiss
            </button>
          </div>
        </div>
      )}
      <div className="workspace-surface">
        <div className="list-toolbar">
          <div className="toolbar-label">
            <FileText size={16} />
            All reports
          </div>
          <form
            className="report-filter"
            onSubmit={(e) => {
              e.preventDefault();
              setParams(filterInput ? { code: filterInput } : {});
            }}
          >
            <input
              aria-label="Filter reports by code"
              value={filterInput}
              placeholder="Filter by short code"
              maxLength={8}
              onChange={(e) => setFilterInput(e.target.value)}
            />
            <Button secondary>Apply</Button>
            {filter && (
              <button
                type="button"
                className="text-button"
                onClick={() => {
                  setFilterInput("");
                  setParams({});
                }}
              >
                Clear
              </button>
            )}
          </form>
          <IconButton label="Refresh reports" onClick={list.refresh}>
            <RefreshCw size={15} />
          </IconButton>
        </div>
        {(list.error || error) && (
          <ErrorState message={list.error || error} retry={list.refresh} />
        )}
        {list.loading && !list.data ? (
          <Skeleton />
        ) : !list.error && items.length === 0 ? (
          <EmptyState
            title="Good insights travel well"
            description="Generate a CSV report to keep or share a snapshot of your link activity."
            action={
              <Button onClick={() => setShow(true)}>
                <Plus size={16} />
                Generate a report
              </Button>
            }
          />
        ) : (
          <div className="report-list">
            {items.map((job) => (
              <article className="report-row" key={job.job_id}>
                <span className="file-icon">
                  <FileText size={19} />
                </span>
                <div className="report-identity">
                  <button
                    className="link-title mono"
                    title={job.job_id}
                    onClick={() =>
                      setParams({
                        ...Object.fromEntries(params),
                        job: job.job_id,
                      })
                    }
                  >
                    {job.job_id.slice(0, 8)}
                    <span className="muted">…{job.job_id.slice(-4)}</span>
                  </button>
                  <small>
                    {job.code} <span>· CSV · {date(job.requested_at)}</span>
                  </small>
                </div>
                <Status state={job.status} />
                <div className="report-action">
                  {job.status === "completed" ? (
                    <IconButton
                      label={"Download report " + job.job_id}
                      onClick={() => getFile(job.job_id)}
                    >
                      <Download size={17} />
                    </IconButton>
                  ) : (
                    <button
                      className="text-button"
                      onClick={() =>
                        setParams({
                          ...Object.fromEntries(params),
                          job: job.job_id,
                        })
                      }
                    >
                      View status
                    </button>
                  )}
                </div>
              </article>
            ))}
          </div>
        )}
        <LoadMore
          hasMore={more}
          busy={busy}
          onClick={async () => {
            setBusy(true);
            try {
              const p = await api.reports(cursor, filter);
              setItems((v) => [
                ...v,
                ...p.items.filter((x) => !v.some((y) => x.job_id === y.job_id)),
              ]);
              setCursor(p.next_cursor);
              setMore(p.has_more);
            } catch (e) {
              setError((e as Error).message);
            } finally {
              setBusy(false);
            }
          }}
        />
      </div>
      <p className="workspace-footnote">
        Reports reflect an analytics snapshot. Pending jobs need an active
        Worker.
      </p>
      {show && (
        <GenerateReport
          initialCode={params.get("create") || filter}
          onAccepted={() => {
            setResumeIntent(null);
            list.refresh();
          }}
          onClose={() => {
            setShow(false);
            setResumeIntent(storedIntent());
            if (params.has("create")) {
              params.delete("create");
              setParams(params);
            }
          }}
        />
      )}
    </>
  );
}
