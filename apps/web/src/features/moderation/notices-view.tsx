"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { api, errorMessage, type Schemas } from "@/lib/api";
import { relativeTime } from "@/lib/time";
import { ACTION_LABEL } from "./rules";

function Notice({ n, onDone }: { n: Schemas["ActionOut"]; onDone: () => void }) {
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const send = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const { error: err } = await api.POST("/api/v1/appeals", { body: { moderation_action_id: n.id, statement: text.trim() } });
    setBusy(false);
    if (err) return setError(errorMessage(err));
    onDone();
  };
  return (
    <li className="space-y-1 border-b border-border px-4 py-3 text-sm">
      <p><strong className="text-ink">{ACTION_LABEL[n.action] ?? n.action}</strong> <span className="text-ink-3">· {n.target_type} · {relativeTime(n.created_at)}</span></p>
      <p className="text-ink-2">Reason: {n.reason_code.replace(/_/g, " ")}</p>
      {n.note && <p className="text-ink-2">Moderator&apos;s explanation: {n.note}</p>}
      {n.appeal_status && <p className="text-ink-3">Appeal: {n.appeal_status === "open" ? "waiting for a different moderator to review it" : n.appeal_status === "upheld" ? "reviewed, the decision stands" : "accepted, this was reversed"}</p>}
      {n.appealable && !open && <Button variant="secondary" size="sm" onClick={() => setOpen(true)}>Appeal this decision</Button>}
      {open && (
        <form onSubmit={send} className="space-y-2" aria-label="Appeal">
          <label className="block font-semibold text-ink" htmlFor={`ap-${n.id}`}>Why do you think this was a mistake?</label>
          <textarea id={`ap-${n.id}`} value={text} onChange={(e) => setText(e.target.value)} rows={4} minLength={20} maxLength={2000} className="w-full rounded-lg border border-border bg-surface p-2" />
          <p className="text-xs text-ink-3">A different moderator will read this. You have 30 days from the decision.</p>
          {error && <p role="alert" className="text-danger">{error}</p>}
          <Button type="submit" size="sm" disabled={busy || text.trim().length < 20}>{busy ? "Sending…" : "Send appeal"}</Button>
        </form>
      )}
    </li>
  );
}

export function NoticesView() {
  const qc = useQueryClient();
  const q = useQuery({
    queryKey: ["moderation", "notices"],
    retry: false,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/me/moderation");
      if (error || !data) throw new Error(errorMessage(error, "Sign in to see your notices."));
      return data.items;
    },
  });
  if (q.isPending) return <p role="status" className="p-6 text-sm text-ink-2">Loading…</p>;
  if (q.isError) return <p role="alert" className="p-6 text-sm text-ink-2">{q.error.message}</p>;
  if (q.data.length === 0) return <EmptyState title="No moderation notices">If a moderator ever acts on something of yours, it appears here with the reason, and you can appeal.</EmptyState>;
  return <ul>{q.data.map((n) => <Notice key={n.id} n={n} onDone={() => void qc.invalidateQueries({ queryKey: ["moderation", "notices"] })} />)}</ul>;
}
