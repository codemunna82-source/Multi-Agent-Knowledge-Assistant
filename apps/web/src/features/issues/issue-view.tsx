"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { MapPin } from "lucide-react";
import { useState } from "react";
import { PostCard } from "@/components/feed/post-card";
import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { api, errorMessage, type Schemas } from "@/lib/api";
import { STATUS_LABEL, type Status } from "@/lib/issues";
import { useAuth } from "@/stores/auth";
import { SourceLink } from "@/features/representatives/office-card";
import { Timeline } from "./timeline";

function Responsibility({ r }: { r: Schemas["ResponsibilityOut"] | null | undefined }) {
  if (!r) return <p>Responsible office: not established. We only name one from a published rule or a reviewer, never by guessing.</p>;
  return (
    <p>
      Responsible: <strong className="text-ink">{[r.office, r.department].filter(Boolean).join(" · ")}</strong>{" "}
      <span className="text-ink-3">({r.basis === "routing_rule" ? "from a published rule" : "set by a reviewer"})</span> <SourceLink url={r.source_url} />
    </p>
  );
}

function UpdateForm({ id, allowed }: { id: string; allowed: Status[] }) {
  const qc = useQueryClient();
  const [body, setBody] = useState("");
  const [status, setStatus] = useState<Status | "">("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const { error: err } = await api.POST("/api/v1/issues/{issue_id}/updates", {
      params: { path: { issue_id: id } },
      body: { body: body.trim(), new_status: status || null, claim_type: "user_allegation" },
    });
    setBusy(false);
    if (err) return setError(errorMessage(err));
    setBody("");
    setStatus("");
    await qc.invalidateQueries({ queryKey: ["issue", id] });
    await qc.invalidateQueries({ queryKey: ["feed"] });
  };
  return (
    <form onSubmit={submit} className="space-y-3 border-t border-border p-4" aria-label="Add an update">
      <label className="block text-sm font-medium text-ink">Add an update
        <textarea value={body} onChange={(e) => setBody(e.target.value)} rows={3} maxLength={1000} className="mt-1 w-full rounded-xl border border-border bg-surface p-2.5 text-[15px]" />
      </label>
      {allowed.length > 0 && (
        <label className="block text-sm font-medium text-ink">Change status (optional)
          <select value={status} onChange={(e) => setStatus(e.target.value as Status | "")} className="ml-2 rounded-full border border-border bg-surface px-2.5 py-1">
            <option value="">Keep as is</option>
            {allowed.map((s) => <option key={s} value={s}>{STATUS_LABEL[s]}</option>)}
          </select>
        </label>
      )}
      <Button type="submit" disabled={busy || !body.trim()}>{busy ? "Posting…" : "Post update"}</Button>
      {error && <p role="alert" className="text-sm text-danger">{error}</p>}
    </form>
  );
}

export function IssueView({ id }: { id: string }) {
  const token = useAuth((s) => s.accessToken);
  const q = useQuery({
    queryKey: ["issue", id, Boolean(token)],
    queryFn: async () => {
      const { data, error, response } = await api.GET("/api/v1/issues/{issue_id}", { params: { path: { issue_id: id } } });
      if (response.status === 404) return null;
      if (error || !data) throw new Error("Could not load this issue.");
      return data;
    },
  });
  if (q.isPending) return <p role="status" className="p-6 text-sm text-ink-2">Loading…</p>;
  if (q.isError) return <p role="alert" className="p-6 text-sm text-danger">Could not load this issue.</p>;
  if (!q.data) return <EmptyState title="Issue not found">It may have been removed.</EmptyState>;
  const d = q.data;
  return (
    <>
      <PostCard post={d.post} />
      <div className="space-y-1 border-b border-border px-4 py-3 text-sm text-ink-2">
        {d.locality_text && <p className="flex items-center gap-1"><MapPin aria-hidden className="h-3.5 w-3.5" />{d.locality_text}</p>}
        {d.point && <p>Map point: {d.point.latitude}, {d.point.longitude}</p>}
        {!d.point && d.has_precise_location && <p>The reporter shared an exact point privately.</p>}
        <Responsibility r={d.responsibility} />
      </div>
      <Card className="m-4 overflow-hidden">
        <CardHeader title="Updates" />
        <Timeline updates={d.updates} />
        {(d.allowed_statuses.length > 0 || d.post.is_mine) && <UpdateForm id={id} allowed={d.allowed_statuses} />}
      </Card>
    </>
  );
}
