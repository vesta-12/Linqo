import type {
  Analytics,
  LinkRecord,
  Page,
  Readiness,
  Receipt,
  Report,
} from "../types/api";
export class ApiError extends Error {
  constructor(
    message: string,
    public status = 0,
    public code = "NETWORK_ERROR",
  ) {
    super(message);
  }
}
export const observedInstances = new Set<string>();
export async function request<T>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  const timeout = AbortSignal.timeout(8000);
  const signal = init.signal
    ? AbortSignal.any([init.signal, timeout])
    : timeout;
  let response: Response;
  try {
    response = await fetch(path, {
      cache: "no-store",
      ...init,
      signal,
      headers: {
        ...(init.body ? { "Content-Type": "application/json" } : {}),
        ...init.headers,
      },
    });
  } catch (error) {
    if (init.signal?.aborted) throw error;
    throw new ApiError("The service could not be reached. Please try again.");
  }
  let body;
  try {
    body = await response.json();
  } catch {
    throw new ApiError(
      `The gateway returned an unexpected response (${response.status}).`,
      response.status,
    );
  }
  if (typeof body.served_by === "string") observedInstances.add(body.served_by);
  if (!response.ok)
    throw new ApiError(
      body.error?.message || `Request failed (${response.status}).`,
      response.status,
      body.error?.code,
    );
  return body as T;
}
function query(cursor?: string | null, code?: string) {
  const p = new URLSearchParams({ limit: "20" });
  if (cursor) p.set("cursor", cursor);
  if (code) p.set("code", code);
  return p.toString();
}
export const api = {
  links: (cursor?: string | null, signal?: AbortSignal) =>
    request<Page<LinkRecord>>("/api/v1/links?" + query(cursor), { signal }),
  link: (code: string, signal?: AbortSignal) =>
    request<LinkRecord>("/api/v1/links/" + encodeURIComponent(code), {
      signal,
    }),
  create: (original_url: string) =>
    request<LinkRecord>("/api/v1/links", {
      method: "POST",
      body: JSON.stringify({ original_url }),
    }),
  analytics: (code: string, signal?: AbortSignal) =>
    request<Analytics>(`/api/v1/links/${encodeURIComponent(code)}/analytics`, {
      signal,
    }),
  reports: (cursor?: string | null, code?: string, signal?: AbortSignal) =>
    request<Page<Report>>("/api/v1/reports?" + query(cursor, code), { signal }),
  report: (id: string, signal?: AbortSignal) =>
    request<Report>("/api/v1/reports/" + encodeURIComponent(id), { signal }),
  generate: (code: string, key: string) =>
    request<Receipt>(`/api/v1/links/${encodeURIComponent(code)}/reports`, {
      method: "POST",
      headers: { "Idempotency-Key": key },
      body: JSON.stringify({ format: "csv" }),
    }),
  health: (signal?: AbortSignal) =>
    request<{ status: string; served_by: string }>("/healthz", { signal }),
};
export async function readiness(signal?: AbortSignal): Promise<Readiness> {
  // A 503 response contains the useful measured dependency states too.
  const response = await fetch("/readyz", {
    cache: "no-store",
    signal: signal
      ? AbortSignal.any([signal, AbortSignal.timeout(8000)])
      : AbortSignal.timeout(8000),
  });
  const body = await response.json();
  if (![200, 503].includes(response.status) || !body.dependencies)
    throw new ApiError("Readiness data is unavailable.");
  observedInstances.add(body.served_by);
  return body;
}
export async function download(id: string) {
  const response = await fetch(
    `/api/v1/reports/${encodeURIComponent(id)}/download`,
    { signal: AbortSignal.timeout(10000) },
  );
  if (!response.ok) {
    let message = "The report file is unavailable.";
    try {
      message = (await response.json()).error?.message || message;
    } catch {
      /* Gateway failure. */
    }
    throw new ApiError(message, response.status);
  }
  if (!response.headers.get("content-type")?.startsWith("text/csv"))
    throw new ApiError("Unexpected report file type.");
  const filename =
    response.headers
      .get("content-disposition")
      ?.match(/filename="([^"/\\]+)"/)?.[1] || `linqo-${id}.csv`;
  const url = URL.createObjectURL(await response.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
export function destination(value: string) {
  try {
    return new URL(value).hostname;
  } catch {
    return value;
  }
}
export function date(value: string) {
  return new Intl.DateTimeFormat("en", {
    month: "short",
    day: "numeric",
    year: "numeric",
    timeZone: "UTC",
  }).format(new Date(value));
}
export function timestamp(value: string) {
  return (
    new Intl.DateTimeFormat("en", {
      dateStyle: "medium",
      timeStyle: "short",
      timeZone: "UTC",
    }).format(new Date(value)) + " UTC"
  );
}
export const validCode = (value: string) => /^[A-Za-z0-9]{8}$/.test(value);
