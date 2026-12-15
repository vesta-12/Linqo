import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { FileText, ArrowRight } from "lucide-react";
import { ApiError, api, validCode } from "../lib/api";
import { Button, Dialog, ErrorState } from "../components/ui";
import LinkPicker from "../components/LinkPicker";
type Intent = { code: string; key: string };
export function storedIntent(): Intent | null {
  try {
    const v = JSON.parse(
      sessionStorage.getItem("linqo-report-intent") || "null",
    );
    return v &&
      validCode(v.code) &&
      /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/.test(
        v.key,
      )
      ? v
      : null;
  } catch {
    return null;
  }
}
export default function GenerateReport({
  initialCode,
  onClose,
  onAccepted,
}: {
  initialCode: string;
  onClose: () => void;
  onAccepted: () => void;
}) {
  const navigate = useNavigate();
  const [intent, setIntent] = useState<Intent | null>(storedIntent);
  const [code, setCode] = useState(intent?.code || initialCode);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function submit() {
    if (!validCode(code)) {
      setError("Select an existing link.");
      return;
    }
    const current = intent || { code, key: crypto.randomUUID() };
    setIntent(current);
    try {
      sessionStorage.setItem("linqo-report-intent", JSON.stringify(current));
    } catch {
      /* Memory state still preserves this retry key. */
    }
    setBusy(true);
    setError("");
    try {
      const receipt = await api.generate(current.code, current.key);
      sessionStorage.removeItem("linqo-report-intent");
      setIntent(null);
      onAccepted();
      onClose();
      navigate("/reports?job=" + receipt.job_id);
    } catch (e) {
      // 404/409/422: the API refused the request, so no job exists to resume.
      if (e instanceof ApiError && [404, 409, 422].includes(e.status)) {
        sessionStorage.removeItem("linqo-report-intent");
        setIntent(null);
        setError(e.message);
      } else {
        setError(
          (e as Error).message + " Retry will reuse the same request key.",
        );
      }
    } finally {
      setBusy(false);
    }
  }
  function discard() {
    sessionStorage.removeItem("linqo-report-intent");
    setIntent(null);
    setCode(initialCode);
    setError("");
  }
  return (
    <Dialog
      title={intent ? "Resume report request" : "Generate a report"}
      description="A downloadable snapshot of your link analytics."
      onClose={onClose}
    >
      <div>
        <div className="dialog-body">
          {intent ? (
            <div className="notice">
              <FileText size={17} />
              <div>
                <strong>Request preserved for {intent.code}</strong>
                <p>
                  Its acceptance may be uncertain. Retrying safely reuses the
                  original idempotency key.
                </p>
              </div>
            </div>
          ) : (
            <LinkPicker value={code} onChange={setCode} />
          )}
          <div className="format-row">
            <span className="file-icon">
              <FileText size={20} />
            </span>
            <div>
              <strong>CSV spreadsheet</strong>
              <small>Daily clicks · UTC</small>
            </div>
            <span className="code-tag">.csv</span>
          </div>
          <p className="field-hint">
            The report runs in the background. Completion requires the analytics
            Worker and report function.
          </p>
          {error && <ErrorState message={error} />}
        </div>
        <div className="dialog-footer">
          <Button secondary type="button" onClick={onClose}>
            Close
          </Button>
          {intent && (
            <Button secondary type="button" onClick={discard} disabled={busy}>
              Discard and start new
            </Button>
          )}
          <Button type="button" onClick={submit} busy={busy}>
            {intent ? "Retry same request" : "Generate report"}
            <ArrowRight size={15} />
          </Button>
        </div>
      </div>
    </Dialog>
  );
}
