import { Link, useNavigate } from "react-router-dom";
import { ArrowUpRight, ChartNoAxesCombined, FileText } from "lucide-react";
import type { LinkRecord } from "../types/api";
import { api, timestamp } from "../lib/api";
import { useData } from "../hooks/useData";
import { Button, CopyButton, Dialog, ErrorState } from "../components/ui";
export default function LinkDetails({
  link,
  onClose,
}: {
  link: LinkRecord;
  onClose: () => void;
}) {
  const analytics = useData((s) => api.analytics(link.code, s), [link.code]);
  const navigate = useNavigate();
  return (
    <Dialog
      panel
      title="Link details"
      description={link.code}
      onClose={onClose}
    >
      <div className="dialog-body">
        <label>Short link</label>
        <div className="copy-field">
          <a href={link.short_url} target="_blank" rel="noreferrer">
            {link.short_url}
          </a>
          <CopyButton value={link.short_url} />
        </div>
        <dl className="details">
          <dt>Destination</dt>
          <dd>
            <a href={link.original_url} target="_blank" rel="noreferrer">
              {link.original_url} <ArrowUpRight size={13} />
            </a>
          </dd>
          <dt>Created</dt>
          <dd>{timestamp(link.created_at)}</dd>
          <dt>Served by</dt>
          <dd>{link.served_by}</dd>
        </dl>
        <div className="detail-stat">
          <span>Total clicks</span>
          <strong>
            {analytics.data?.total_clicks.toLocaleString() ?? "—"}
          </strong>
          <small>Processed events · eventually consistent</small>
        </div>
        {analytics.error && (
          <ErrorState message={analytics.error} retry={analytics.refresh} />
        )}
        <Link
          className="button secondary full"
          to={"/analytics?code=" + link.code}
          onClick={onClose}
        >
          <ChartNoAxesCombined size={16} /> View analytics
        </Link>
        <Button
          className="full"
          onClick={() => {
            onClose();
            navigate("/reports?create=" + link.code);
          }}
        >
          <FileText size={16} />
          Generate report
        </Button>
      </div>
    </Dialog>
  );
}
