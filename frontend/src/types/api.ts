export type LinkRecord = {
  code: string;
  original_url: string;
  short_url: string;
  created_at: string;
  served_by: string;
};
export type Page<T> = {
  items: T[];
  next_cursor: string | null;
  has_more: boolean;
  served_by: string;
};
export type Analytics = {
  code: string;
  total_clicks: number;
  daily_clicks: { date: string; clicks: number }[];
  as_of: string;
  last_processed_at: string | null;
  served_by: string;
};
export type Report = {
  job_id: string;
  code: string;
  status: "pending" | "processing" | "completed" | "failed";
  requested_at: string;
  updated_at: string;
  completed_at?: string;
  snapshot_at?: string;
  error?: { code: string; message: string };
  served_by: string;
};
export type Receipt = {
  job_id: string;
  code: string;
  status_url: string;
  served_by: string;
};
export type Readiness = {
  status: "ready" | "not_ready";
  dependencies: Record<
    "mongodb" | "rabbitmq",
    { status: "up" | "down"; checked_at: string }
  >;
  served_by: string;
};
