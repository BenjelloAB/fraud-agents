"use client";
import { Inbox, Lock } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { EmptyState, ErrorBanner, SkeletonBlock, useToast } from "@/components/atoms";
import { ApiKeyDialog } from "@/components/queue/ApiKeyDialog";
import { QueueList } from "@/components/queue/QueueList";
import { ReviewPanel, type Review } from "@/components/queue/ReviewPanel";
import { useShell } from "@/components/shell";
import { useHotkeys } from "@/hooks/useHotkeys";
import { analystKey, api, ApiError, KEY_EVENT } from "@/lib/api";
import type { CaseDetail, PendingReview } from "@/types/contracts";

export default function QueuePage() {
  const { apiDown, refresh, setView } = useShell();
  const { toast } = useToast();
  const [items, setItems] = useState<PendingReview[] | null>(null);
  const [details, setDetails] = useState<Record<string, CaseDetail>>({});
  const [selected, setSelected] = useState("");
  const [resolved, setResolved] = useState<string[]>([]);
  const [error, setError] = useState("");
  const [masked, setMasked] = useState<string | null>(null);
  const [waiting, setWaiting] = useState<{ id: string; review: Review } | null>(null);
  const [keyError, setKeyError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const load = useCallback(async () => {
    setError("");
    try {
      const q = await api.queue();
      setItems([...q.items].sort((a, b) => b.expected_exposure - a.expected_exposure));
      const found = await Promise.allSettled(q.items.map((i) => api.caseDetail(i.case_id)));
      setDetails(Object.fromEntries(found.flatMap((f) => f.status === "fulfilled" ? [[f.value.case_id, f.value]] : [])));
    } catch (e) { setError((e as Error).message); }
  }, []);
  useEffect(() => {
    void load();
    const sync = () => setMasked(analystKey.masked());
    sync();
    window.addEventListener(KEY_EVENT, sync);
    return () => window.removeEventListener(KEY_EVENT, sync);
  }, [load]);

  const current = items?.find((i) => i.case_id === selected) ?? items?.[0];
  const tag = current && details[current.case_id]?.tag;
  useEffect(() => { setView({ tag }); return () => setView({}); }, [tag, setView]);
  const move = (d: number) => { if (!items?.length || !current) return; const i = items.indexOf(current) + d; setSelected(items[Math.max(0, Math.min(items.length - 1, i))].case_id); };
  useHotkeys({ next: () => move(1), prev: () => move(-1) });

  const remove = (id: string) => { setItems((l) => l && l.filter((i) => i.case_id !== id)); refresh(); };
  async function submit(id: string, review: Review) {
    if (!analystKey.get()) { setKeyError(""); setWaiting({ id, review }); return; }
    setSubmitting(true);
    try {
      const out = await api.resume(id, review);
      toast({ kind: "success", text: `Case ${id} resumed. Final action: ${out.action}.` });
      setResolved((l) => [`${id}: ${out.human_outcome}, final action ${out.action}${review.analyst_note ? `, note: ${review.analyst_note}` : ""}`, ...l]);
      remove(id);
    } catch (e) {
      const status = e instanceof ApiError ? e.status : 0;
      if (status === 401 || status === 403) { setKeyError("The key was rejected. Check it and try again."); setWaiting({ id, review }); }
      else if (status === 409 || (e as Error).message.includes("no pending human review")) { toast({ kind: "info", text: "This case was already resolved." }); remove(id); }
      else toast({ kind: "error", text: status >= 500 ? "Couldn't submit. Nothing was changed." : status === 0 ? "No response from the API. Reload the queue to check this case." : (e as Error).message, action: { label: "Retry", onClick: () => void submit(id, review) } });
    } finally { setSubmitting(false); }
  }

  if (error) return <ErrorBanner title="Couldn't load the queue" detail={error} onRetry={() => void load()} />;
  if (!items) return <SkeletonBlock height={64} lines={4} />;
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-4">
        <p>Pending ({items.length}), resolved this session ({resolved.length})</p>
        {masked && <span className="flex items-center gap-2">Analyst key: set {masked}<button type="button" className="btn" onClick={() => analystKey.clear()}><Lock size={14} aria-hidden />Lock</button></span>}
      </div>
      {!current ? <><EmptyState icon={<Inbox aria-hidden />} title="No cases are waiting for review." /><Link className="btn" href="/cases?human_required=true">View cases that needed a human</Link></> : (
        <div className="grid gap-4 lg:grid-cols-[360px_1fr]">
          <QueueList items={items} details={details} selectedId={current.case_id} onSelect={setSelected} />
          <ReviewPanel key={current.case_id} item={current} detail={details[current.case_id]} submitting={submitting || !!waiting} disabledReason={apiDown ? "The API is offline." : undefined} onSubmit={(r) => submit(current.case_id, r)} />
        </div>)}
      <p className="text-text-muted">If nobody reviews a case in time, it resolves as <code>timeout_challenge</code>: the customer is challenged, never blocked automatically.</p>
      {resolved.length > 0 && <ul>{resolved.map((r) => <li key={r}>{r}</li>)}</ul>}
      <ApiKeyDialog open={!!waiting} error={keyError} onCancel={() => setWaiting(null)} onSubmit={(k) => { const w = waiting; analystKey.set(k); setWaiting(null); if (w) void submit(w.id, w.review); }} />
    </div>
  );
}
