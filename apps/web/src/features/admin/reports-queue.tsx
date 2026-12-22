"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { api, errorMessage, type Schemas } from "@/lib/api";
import { relativeTime } from "@/lib/time";
import { ACTIONS_FOR, ACTION_BUTTON, REASONS } from "@/features/moderation/rules";

type Item = Schemas["QueueItem"];

function Row({ item, onDone }: { item: Item; onDone: () => void }) {
  const [reason, setReason] = useState(item.reason as string);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const run = async (action: string) => {
    setBusy(true);
    setError(null);
    const { error: err } = await api.POST("/api/v1/admin/reports/{report_id}/action", { params: { path: { report_id: item.id } }, body: { action: action as Schemas["ActionIn"]["action"], reason_code: reason, note: note.trim() || null } });
    setBusy(false);
    if (err) return setError(errorMessage(err));
    onDone();
  };
  const [flags, setFlags] = useState<Schemas["AiFlagsOut"] | null>(null);
  const [flagError, setFlagError] = useState<string | null>(null);
  const checkText = async () => {
    setFlagError(null);
    const { data, error: err } = await api.GET("/api/v1/admin/reports/{report_id}/ai-flags", { params: { path: { report_id: item.id } } });
    if (err || !data) return setFlagError(errorMessage(err));
    setFlags(data);
  };
  const closed = item.status === "actioned" || item.status === "dismissed";
  return (
    <li className="space-y-2 border-b border-border px-4 py-3 text-sm">
      <p className="flex flex-wrap items-center gap-2"><span className="rounded-full bg-surface-2 px-2 py-0.5 text-xs font-semibold">{item.target_type}</span><span className="rounded-full border border-border px-2 py-0.5 text-xs">{item.target_state}</span><span className="text-ink-3">{item.reason.replace(/_/g, " ")} · {relativeTime(item.created_at)} · {item.people_reporting} {item.people_reporting === 1 ? "person" : "people"} reporting</span></p>
      <p className="whitespace-pre-wrap text-ink">{item.preview}</p>
      {item.detail && <p className="text-ink-2">Reporter says: {item.detail}</p>}
      {item.target_type !== "user" && (
        <div className="text-xs">
          {flags === null ? (
            <button type="button" className="text-brand hover:underline" onClick={() => void checkText()}>Show automatic suggestions</button>
          ) : (
            <div role="status" className="space-y-1 rounded-lg bg-surface-2 p-2">
              <p className="font-semibold text-ink-2">Automatic suggestions {flags.ai_enabled ? "(rules and AI)" : "(rules only; AI is off)"}</p>
              {flags.flags.length === 0 ? <p className="text-ink-3">Nothing flagged.</p> : <ul className="list-disc pl-4 text-ink-2">{flags.flags.map((f) => <li key={f.kind}>{f.kind.replace(/_/g, " ")} <span className="text-ink-3">({f.source === "ai" ? "AI" : "rule"})</span></li>)}</ul>}
              <p className="text-ink-3">{flags.notice}</p>
            </div>
          )}
          {flagError && <p role="alert" className="text-danger">{flagError}</p>}
        </div>
      )}
      {!closed && (
        <div className="space-y-2">
          <div className="flex flex-wrap gap-2">
            <label className="sr-only" htmlFor={`rs-${item.id}`}>Reason</label>
            <select id={`rs-${item.id}`} value={reason} onChange={(e) => setReason(e.target.value)} className="rounded-full border border-border bg-surface px-2.5 py-1">{REASONS.map((r) => <option key={r.value} value={r.value}>{r.label}</option>)}</select>
            <label className="sr-only" htmlFor={`nt-${item.id}`}>Explanation shown to the person</label>
            <input id={`nt-${item.id}`} value={note} onChange={(e) => setNote(e.target.value)} maxLength={1000} placeholder="Explanation the person will see" className="min-w-0 flex-1 rounded-full border border-border bg-surface px-3 py-1" />
          </div>
          <div className="flex flex-wrap gap-2">{(ACTIONS_FOR[item.target_type] ?? []).map((a) => <Button key={a} size="sm" variant={a === "dismiss" || a === "restore" ? "secondary" : "primary"} disabled={busy} onClick={() => void run(a)}>{ACTION_BUTTON[a]}</Button>)}</div>
        </div>
      )}
      {error && <p role="alert" className="text-danger">{error}</p>}
    </li>
  );
}

export function ReportsQueue() {
  const qc = useQueryClient();
  const [status, setStatus] = useState<"" | "open" | "in_review" | "actioned" | "dismissed">("");
  const q = useQuery({
    queryKey: ["admin", "reports", status],
    queryFn: async () => { const r = await api.GET("/api/v1/admin/reports", { params: { query: { status: status || undefined, limit: 50 } } }); if (r.error || !r.data) throw new Error(errorMessage(r.error)); return r.data.items; },
  });
  return (
    <>
      <div className="flex items-center gap-2 border-b border-border p-3 text-sm">
        <label htmlFor="rq-status" className="text-ink-2">Show</label>
        <select id="rq-status" value={status} onChange={(e) => setStatus(e.target.value as typeof status)} className="rounded-full border border-border bg-surface px-2.5 py-1">
          <option value="">Needs a decision</option><option value="in_review">On hold</option><option value="actioned">Actioned</option><option value="dismissed">Dismissed</option>
        </select>
        <span className="ml-auto text-xs text-ink-3">Oldest first. The number of reports never acts by itself.</span>
      </div>
      {q.isPending ? <p role="status" className="p-6 text-sm text-ink-2">Loading…</p> : q.isError ? <p role="alert" className="p-6 text-sm text-danger">{q.error.message}</p> : q.data.length === 0 ? <EmptyState title="Nothing waiting">No reports in this view.</EmptyState> : <ul>{q.data.map((i) => <Row key={i.id} item={i} onDone={() => void qc.invalidateQueries({ queryKey: ["admin"] })} />)}</ul>}
    </>
  );
}
