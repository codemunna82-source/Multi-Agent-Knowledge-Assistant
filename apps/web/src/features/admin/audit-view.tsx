"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api, errorMessage } from "@/lib/api";
import { relativeTime } from "@/lib/time";

export function AuditView() {
  const [prefix, setPrefix] = useState("");
  const q = useQuery({
    queryKey: ["admin", "audit", prefix],
    retry: false,
    queryFn: async () => { const r = await api.GET("/api/v1/admin/audit", { params: { query: { action: prefix || undefined, limit: 50 } } }); if (r.error || !r.data) throw new Error(errorMessage(r.error, "Only a super admin can read the audit log.")); return r.data.items; },
  });
  return (
    <>
      <div className="border-b border-border p-3 text-sm"><label htmlFor="au-p" className="mr-2 text-ink-2">Show</label><select id="au-p" value={prefix} onChange={(e) => setPrefix(e.target.value)} className="rounded-full border border-border bg-surface px-2.5 py-1"><option value="">Everything</option><option value="moderation.">Moderation</option><option value="appeal.">Appeals</option><option value="share.">Sharing</option><option value="admin.">Admin changes</option><option value="auth.">Sign-ins</option></select></div>
      {q.isPending ? <p role="status" className="p-6 text-sm text-ink-2">Loading…</p> : q.isError ? <p role="alert" className="p-6 text-sm text-ink-2">{q.error.message}</p> : (
        <ul className="divide-y divide-border">{q.data.map((a) => <li key={a.id} className="px-4 py-2 text-sm"><span className="font-mono text-xs text-ink">{a.action}</span> <span className="text-ink-3">{a.target_type ?? ""} {a.target_id?.slice(0, 8) ?? ""} · by {a.actor_id?.slice(0, 8) ?? "system"} · {relativeTime(a.created_at)}</span></li>)}</ul>
      )}
    </>
  );
}
