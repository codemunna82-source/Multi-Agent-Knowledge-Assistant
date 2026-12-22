"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { api, errorMessage } from "@/lib/api";
import { safeHref } from "@/lib/safe-url";
import { relativeTime } from "@/lib/time";

function useList<T>(key: string, load: () => Promise<{ data?: { items: T[] }; error?: unknown }>) {
  return useQuery({ queryKey: ["admin", key], queryFn: async () => { const r = await load(); if (r.error || !r.data) throw new Error(errorMessage(r.error)); return r.data.items; } });
}

export function AppealsQueue() {
  const qc = useQueryClient();
  const q = useList("appeals", () => api.GET("/api/v1/admin/appeals", { params: { query: { limit: 50 } } }));
  const [error, setError] = useState<string | null>(null);
  const decide = async (id: string, decision: "upheld" | "overturned") => {
    setError(null);
    const { error: err } = await api.POST("/api/v1/admin/appeals/{appeal_id}/decide", { params: { path: { appeal_id: id } }, body: { decision } });
    if (err) return setError(errorMessage(err));
    await qc.invalidateQueries({ queryKey: ["admin"] });
  };
  if (q.isPending) return <p role="status" className="p-6 text-sm text-ink-2">Loading…</p>;
  if (q.isError) return <p role="alert" className="p-6 text-sm text-danger">{q.error.message}</p>;
  if (!q.data.length) return <EmptyState title="No open appeals">Appeals appear here for someone other than the original moderator.</EmptyState>;
  return (
    <>
      {error && <p role="alert" className="p-3 text-sm text-danger">{error}</p>}
      <ul>{q.data.map((a) => (
        <li key={a.id} className="space-y-2 border-b border-border px-4 py-3 text-sm">
          <p className="text-ink-3">{a.action.replace(/_/g, " ")} · {a.target_type} · {a.reason_code.replace(/_/g, " ")} · filed {relativeTime(a.created_at)}</p>
          <p className="text-ink">{a.preview}</p>
          <p className="whitespace-pre-wrap text-ink-2">Their appeal: {a.statement}</p>
          <div className="flex gap-2"><Button size="sm" onClick={() => void decide(a.id, "overturned")}>Reverse the decision</Button><Button size="sm" variant="secondary" onClick={() => void decide(a.id, "upheld")}>Keep the decision</Button></div>
        </li>
      ))}</ul>
    </>
  );
}

export function CorrectionsQueue() {
  const qc = useQueryClient();
  const q = useList("corrections", () => api.GET("/api/v1/admin/corrections", { params: { query: { limit: 50 } } }));
  const [error, setError] = useState<string | null>(null);
  const decide = async (id: string, accept: boolean) => {
    setError(null);
    const { error: err } = await api.POST("/api/v1/admin/corrections/{correction_id}/decide", { params: { path: { correction_id: id } }, body: { accept } });
    if (err) return setError(errorMessage(err));
    await qc.invalidateQueries({ queryKey: ["admin"] });
  };
  if (q.isPending) return <p role="status" className="p-6 text-sm text-ink-2">Loading…</p>;
  if (q.isError) return <p role="alert" className="p-6 text-sm text-danger">{q.error.message}</p>;
  if (!q.data.length) return <EmptyState title="No correction requests">People named in or affected by a post can ask for a reply to be shown.</EmptyState>;
  return (
    <>
      {error && <p role="alert" className="p-3 text-sm text-danger">{error}</p>}
      <ul>{q.data.map((c) => {
        const href = safeHref(c.evidence_url);
        return (
          <li key={c.id} className="space-y-2 border-b border-border px-4 py-3 text-sm">
            <p className="text-ink-3">On post: {c.preview}</p>
            <p className="whitespace-pre-wrap text-ink">{c.statement}</p>
            {href && <a href={href} target="_blank" rel="noopener noreferrer" className="text-brand underline">Evidence link</a>}
            <p className="text-xs text-ink-3">Publishing adds a visible note under the post. It does not change or remove the post.</p>
            <div className="flex gap-2"><Button size="sm" onClick={() => void decide(c.id, true)}>Publish the reply</Button><Button size="sm" variant="secondary" onClick={() => void decide(c.id, false)}>Decline</Button></div>
          </li>
        );
      })}</ul>
    </>
  );
}
