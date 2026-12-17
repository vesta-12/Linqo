import { useState, type FormEvent } from "react";
import { ArrowUpRight, Check, Link2 } from "lucide-react";
import { api } from "../lib/api";
import type { LinkRecord } from "../types/api";
import { Button, CopyButton, Dialog, ErrorState } from "../components/ui";
// The API accepts only ASCII URLs: send punycode host and percent-encoded rest.
export function apiUrl(url: string) {
  return /[^\x00-\x7f]/.test(url) ? new URL(url).href : url;
}
export default function CreateLink({
  onClose,
  onCreated,
}: {
  onClose: () => void;
  onCreated: (link: LinkRecord) => void;
}) {
  const [url, setUrl] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<LinkRecord>();
  async function submit(e: FormEvent) {
    e.preventDefault();
    setError("");
    try {
      const parsed = new URL(url);
      if (!["http:", "https:"].includes(parsed.protocol)) throw Error();
    } catch {
      setError("Enter a complete http:// or https:// URL.");
      return;
    }
    setBusy(true);
    try {
      const link = await api.create(apiUrl(url));
      setResult(link);
      onCreated(link);
    } catch (e) {
      setError(
        (e as Error).message +
          " Creation is not retried automatically. Check your links before trying again.",
      );
    } finally {
      setBusy(false);
    }
  }
  return (
    <Dialog
      title={result ? "Your link is ready" : "Create a link"}
      description={
        result
          ? "A shorter way to share something great."
          : "Turn a destination into a link worth sharing."
      }
      onClose={onClose}
    >
      {result ? (
        <div className="dialog-body">
          <div className="success-mark">
            <Check size={22} />
          </div>
          <label>Short link</label>
          <div className="copy-field">
            <a href={result.short_url} target="_blank" rel="noreferrer">
              {result.short_url}
            </a>
            <CopyButton value={result.short_url} />
          </div>
          <p className="muted truncate">{result.original_url}</p>
          <div className="dialog-footer">
            <a
              className="button secondary"
              href={result.short_url}
              target="_blank"
              rel="noreferrer"
            >
              Open link <ArrowUpRight size={15} />
            </a>
            <Button onClick={onClose}>Done</Button>
          </div>
        </div>
      ) : (
        <form onSubmit={submit}>
          <div className="dialog-body">
            <label htmlFor="destination">Destination URL</label>
            <div className="input-icon">
              <Link2 size={16} />
              <input
                id="destination"
                autoFocus
                type="url"
                placeholder="https://example.com/something-great"
                required
                maxLength={2048}
                value={url}
                onChange={(e) => setUrl(e.target.value)}
                disabled={busy}
              />
            </div>
            <p className="field-hint">Use a complete HTTP or HTTPS address.</p>
            {error && <ErrorState message={error} />}
          </div>
          <div className="dialog-footer">
            <Button secondary type="button" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" busy={busy}>
              Create link
            </Button>
          </div>
        </form>
      )}
    </Dialog>
  );
}
