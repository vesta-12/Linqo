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
export type ComponentState = "up" | "degraded" | "down" | "unknown";
export type ComponentName =
  | "nginx"
  | "api-1"
  | "api-2"
  | "rabbitmq"
  | "mongodb"
  | "worker"
  | "report-generator"
  | "minio";
export type ComponentDetails = Record<
  string,
  string | number | boolean | null
>;
export type MonitoredComponent = {
  name: ComponentName;
  status: ComponentState;
  checked_at: string | null;
  duration_ms: number | null;
  error: string | null;
  details: ComponentDetails;
};
export type MonitoringEvent = {
  at: string;
  type: "status_changed" | "primary_changed";
  component: string;
  from: string | null;
  to: string | null;
};
export type SystemStatus = {
  status: ComponentState;
  generated_at: string;
  poll_interval_seconds: number;
  stale_after_seconds: number;
  components: MonitoredComponent[];
  events: MonitoringEvent[];
};
