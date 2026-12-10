import { useEffect, useState, type FormEvent } from "react";
import { api, validCode, destination } from "../lib/api";
import type { LinkRecord } from "../types/api";
import { Button, ErrorState } from "./ui";
import Select from "./Select";
export default function LinkPicker({
  value,
  onChange,
}: {
  value: string;
  onChange: (code: string) => void;
}) {
  const [links, setLinks] = useState<LinkRecord[]>([]);
  const [cursor, setCursor] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [direct, setDirect] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    const c = new AbortController();
    api
      .links(null, c.signal)
      .then((p) => {
        setLinks(p.items);
        setCursor(p.next_cursor);
      })
      .catch((e) => {
        if (!c.signal.aborted) setError(e.message);
      });
    return () => c.abort();
  }, []);
  async function lookup(e: FormEvent) {
    e.preventDefault();
    if (!validCode(direct)) {
      setError("Use an eight-character short code.");
      return;
    }
    setBusy(true);
    try {
      const link = await api.link(direct);
      setLinks((v) => (v.some((x) => x.code === link.code) ? v : [link, ...v]));
      onChange(link.code);
      setError("");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="link-picker">
      <div className="picker-controls">
        <Select
          label="Link"
          value={value}
          onChange={onChange}
          options={[
            { value: "", label: "Select a link" },
            ...(value && !links.some((link) => link.code === value)
              ? [{ value, label: value }]
              : []),
            ...links.map((link) => ({
              value: link.code,
              label: link.code,
              description: destination(link.original_url),
            })),
          ]}
        />
        {cursor && (
          <Button
            secondary
            busy={busy}
            onClick={async () => {
              setBusy(true);
              try {
                const p = await api.links(cursor);
                setLinks((v) => [
                  ...v,
                  ...p.items.filter((x) => !v.some((y) => x.code === y.code)),
                ]);
                setCursor(p.next_cursor);
              } catch (e) {
                setError((e as Error).message);
              } finally {
                setBusy(false);
              }
            }}
          >
            More links
          </Button>
        )}
        <form onSubmit={lookup} className="direct-code">
          <input
            aria-label="Find by short code"
            placeholder="Or enter short code"
            maxLength={8}
            value={direct}
            onChange={(e) => setDirect(e.target.value)}
          />
          <Button secondary busy={busy}>
            Find
          </Button>
        </form>
      </div>
      {error && <ErrorState message={error} />}
    </div>
  );
}
