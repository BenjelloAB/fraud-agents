import type { ApiConfig, Case, CaseDetail, CasePage, CaseQuery, DecideResponse, Decision, Health, MetricsSummary,
  Neighborhood, Queue, ResumeRequest, TraceEvent } from "@/types/contracts";

export const API_URL = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/+$/, "");
const KEY = "fa.analystKey";
const KEY_USED = "fa.analystKeyUsedAt";
export const KEY_IDLE_MS = 30 * 60 * 1000;   // assumption, UI_SPEC 7.4
export const KEY_EVENT = "fa:analyst-key";

/* The analyst key lives in sessionStorage only: never localStorage, cookies, URLs or logs. */
export const analystKey = {
  get(): string | null {
    try {
      const value = sessionStorage.getItem(KEY);
      if (value && Date.now() - Number(sessionStorage.getItem(KEY_USED)) > KEY_IDLE_MS) { this.clear("idle"); return null; }
      return value;
    } catch { return null; }
  },
  set(value: string) {
    sessionStorage.setItem(KEY, value); sessionStorage.setItem(KEY_USED, String(Date.now()));
    window.dispatchEvent(new CustomEvent(KEY_EVENT, { detail: "set" }));
  },
  touch() { if (this.get()) sessionStorage.setItem(KEY_USED, String(Date.now())); },
  clear(reason: "lock" | "idle" | "rejected" = "lock") {
    try { sessionStorage.removeItem(KEY); sessionStorage.removeItem(KEY_USED); } catch { /* storage blocked */ }
    window.dispatchEvent(new CustomEvent(KEY_EVENT, { detail: reason }));
  },
  masked(): string | null { const k = this.get(); return k ? `••••••${k.slice(-2)}` : null; },
};

export class ApiError extends Error {
  constructor(public status: number, public errorType: string, message: string, public details?: unknown) {
    super(message); this.name = "ApiError";
  }
  get offline() { return this.status === 0; }
}

type Query = Record<string, string | number | boolean | undefined | null>;
interface Options { method?: "GET" | "POST"; query?: Query; body?: unknown; headers?: Record<string, string>; signal?: AbortSignal; timeoutMs?: number; }

export async function apiFetch<T>(path: string, opts: Options = {}): Promise<T> {
  const url = new URL(API_URL + path);
  for (const [k, v] of Object.entries(opts.query ?? {})) if (v !== undefined && v !== null && v !== "") url.searchParams.set(k, String(v));
  const timeout = AbortSignal.timeout(opts.timeoutMs ?? 15000);
  let res: Response;
  try {
    res = await fetch(url, {
      method: opts.method ?? "GET", cache: "no-store",
      signal: opts.signal ? AbortSignal.any([opts.signal, timeout]) : timeout,
      headers: { ...(opts.body ? { "Content-Type": "application/json" } : {}), ...opts.headers },
      body: opts.body ? JSON.stringify(opts.body) : undefined,
    });
  } catch {
    throw new ApiError(0, "network_error", `Can't reach the API at ${API_URL}.`);
  }
  const data = await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(res.status, data?.error?.type ?? "http_error", data?.error?.message ?? res.statusText, data?.error?.details);
  if (data === null) throw new ApiError(res.status, "bad_response", "The API returned a response that is not JSON.");
  return data as T;
}

const id = encodeURIComponent;

export const api = {
  health: (signal?: AbortSignal) => apiFetch<Health>("/health", { signal, timeoutMs: 6000 }),
  config: () => apiFetch<ApiConfig>("/config"),
  decide: (c: Case, idempotencyKey?: string) => apiFetch<DecideResponse>("/decide", {
    method: "POST", body: c, timeoutMs: 60000, headers: idempotencyKey ? { "Idempotency-Key": idempotencyKey } : {} }),
  cases: (query: CaseQuery = {}, signal?: AbortSignal) => apiFetch<CasePage>("/cases", { query: { ...query }, signal }),
  caseDetail: (caseId: string, signal?: AbortSignal) => apiFetch<CaseDetail>(`/cases/${id(caseId)}`, { signal }),
  neighborhood: (caseId: string, hops = 2, limit = 50) =>
    apiFetch<Neighborhood>(`/cases/${id(caseId)}/graph-neighborhood`, { query: { hops, limit } }),
  queue: (signal?: AbortSignal) => apiFetch<Queue>("/queue", { signal }),
  async resume(caseId: string, body: ResumeRequest): Promise<Decision> {
    const key = analystKey.get();
    if (!key) throw new ApiError(401, "no_key", "Enter the analyst key first.");
    try {
      const out = await apiFetch<Decision>(`/queue/${id(caseId)}/resume`, { method: "POST", body, headers: { "X-Analyst-API-Key": key } });
      analystKey.touch();
      return out;
    } catch (e) {
      if (e instanceof ApiError && (e.status === 401 || e.status === 403)) analystKey.clear("rejected");
      throw e;
    }
  },
  traces: (query: { case_id?: string; trace_id?: string }) => apiFetch<TraceEvent[]>("/traces", { query }),
  metricsSummary: () => apiFetch<MetricsSummary>("/metrics-summary"),
};
