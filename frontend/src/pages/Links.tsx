import { useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import {
  Plus,
  Search,
  ArrowUpRight,
  ChartNoAxesCombined,
  PanelRight,
  Link2,
  RefreshCw,
} from "lucide-react";
import { api, date, destination, validCode } from "../lib/api";
import { useData } from "../hooks/useData";
import type { LinkRecord } from "../types/api";
import {
  Button,
  CopyButton,
  EmptyState,
  ErrorState,
  IconButton,
  LoadMore,
  PageHeader,
  Skeleton,
} from "../components/ui";
import CreateLink from "../features/CreateLink";
import LinkDetails from "../features/LinkDetails";
export default function Links() {
  const list = useData((s) => api.links(null, s), []);
  const [items, setItems] = useState<LinkRecord[]>([]);
  const [cursor, setCursor] = useState<string | null>(null);
  const [more, setMore] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [create, setCreate] = useState(false);
  const [detail, setDetail] = useState<LinkRecord>();
  const [code, setCode] = useState("");
  useEffect(() => {
    if (list.data) {
      setItems(list.data.items);
      setCursor(list.data.next_cursor);
      setMore(list.data.has_more);
    }
  }, [list.data]);
  async function loadMore() {
    setBusy(true);
    setError("");
    try {
      const p = await api.links(cursor);
      setItems((v) => [
        ...v,
        ...p.items.filter((x) => !v.some((y) => y.code === x.code)),
      ]);
      setCursor(p.next_cursor);
      setMore(p.has_more);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  async function lookup(e: FormEvent) {
    e.preventDefault();
    if (!validCode(code)) {
      setError("Enter an eight-character, case-sensitive short code.");
      return;
    }
    setError("");
    setBusy(true);
    try {
      setDetail(await api.link(code));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <PageHeader
        title="Links"
        description="A little shorter. A lot more possibility."
        actions={
          <Button onClick={() => setCreate(true)}>
            <Plus size={16} />
            Create link
          </Button>
        }
      />
      <div className="workspace-surface">
        <div className="list-toolbar">
          <div className="toolbar-label">
            <Link2 size={16} />
            All links{" "}
            <span className="count">
              {items.length}
              {more ? "+" : ""}
            </span>
          </div>
          <form className="lookup" onSubmit={lookup}>
            <Search size={15} />
            <input
              aria-label="Look up short code"
              placeholder="Look up short code"
              value={code}
              maxLength={8}
              onChange={(e) => setCode(e.target.value)}
            />
            <button aria-label="Find link" disabled={busy}>
              ↵
            </button>
          </form>
          <IconButton label="Refresh links" onClick={list.refresh}>
            <RefreshCw size={15} />
          </IconButton>
        </div>
        {(list.error || error) && (
          <ErrorState message={list.error || error} retry={list.refresh} />
        )}
        <div className="list-caption">
          <span>Link / Destination</span>
          <span>Created · UTC</span>
          <span className="sr-only">Actions</span>
        </div>
        {list.loading && !list.data ? (
          <Skeleton />
        ) : !list.error && items.length === 0 ? (
          <EmptyState
            title="Your next great link starts here"
            description="Create your first short link, share it anywhere, and see what happens next."
            action={
              <Button onClick={() => setCreate(true)}>
                <Plus size={16} />
                Create your first link
              </Button>
            }
          />
        ) : (
          <div className="link-list">
            {items.map((link) => (
              <article className="link-row" key={link.code}>
                <div className="site-icon" aria-hidden="true">
                  {destination(link.original_url)
                    .replace(/^www\./, "")[0]
                    ?.toUpperCase()}
                </div>
                <div className="link-identity">
                  <button
                    className="link-title"
                    onClick={() => setDetail(link)}
                  >
                    {link.short_url.replace(/^https?:\/\//, "")}
                  </button>
                  <p className="truncate" title={link.original_url}>
                    {link.original_url}
                  </p>
                </div>
                <time className="row-date" dateTime={link.created_at}>
                  {date(link.created_at)}
                </time>
                <div className="row-actions">
                  <CopyButton value={link.short_url} />
                  <a
                    className="icon-button"
                    href={link.short_url}
                    target="_blank"
                    rel="noreferrer"
                    aria-label={"Open " + link.code}
                    title="Open short link"
                  >
                    <ArrowUpRight size={16} />
                  </a>
                  <Link
                    className="icon-button"
                    aria-label={"Analytics for " + link.code}
                    title="View analytics"
                    to={"/analytics?code=" + link.code}
                  >
                    <ChartNoAxesCombined size={16} />
                  </Link>
                  <IconButton
                    label={"Details for " + link.code}
                    onClick={() => setDetail(link)}
                  >
                    <PanelRight size={16} />
                  </IconButton>
                </div>
              </article>
            ))}
          </div>
        )}
        <LoadMore hasMore={more} busy={busy} onClick={loadMore} />
      </div>
      <p className="workspace-footnote">
        {items.length} {items.length === 1 ? "link" : "links"} loaded · Newest
        first
      </p>
      {create && (
        <CreateLink
          onClose={() => setCreate(false)}
          onCreated={() => list.refresh()}
        />
      )}
      {detail && (
        <LinkDetails link={detail} onClose={() => setDetail(undefined)} />
      )}
    </>
  );
}
