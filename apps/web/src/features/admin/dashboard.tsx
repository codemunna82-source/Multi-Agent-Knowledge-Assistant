"use client";

import { useQuery } from "@tanstack/react-query";
import { api, errorMessage } from "@/lib/api";

const Tile = ({ label, value }: { label: string; value: React.ReactNode }) => (
  <div className="rounded-xl border border-border p-3"><p className="text-xs text-ink-3">{label}</p><p className="text-2xl font-extrabold tabular-nums text-ink">{value}</p></div>
);
const List = ({ title, data }: { title: string; data: Record<string, number> }) => (
  <section aria-label={title} className="rounded-xl border border-border p-3">
    <h3 className="mb-2 text-sm font-bold text-ink">{title}</h3>
    {Object.keys(data).length === 0 ? <p className="text-sm text-ink-3">Nothing yet.</p> : <ul className="space-y-1 text-sm">{Object.entries(data).map(([k, v]) => <li key={k} className="flex justify-between"><span className="text-ink-2">{k}</span><span className="tabular-nums">{v}</span></li>)}</ul>}
  </section>
);

export function Dashboard() {
  const q = useQuery({ queryKey: ["admin", "stats"], queryFn: async () => { const { data, error } = await api.GET("/api/v1/admin/stats"); if (error || !data) throw new Error(errorMessage(error)); return data; } });
  if (q.isPending) return <p role="status" className="p-6 text-sm text-ink-2">Loading…</p>;
  if (q.isError) return <p role="alert" className="p-6 text-sm text-danger">{q.error.message}</p>;
  const s = q.data;
  const integ = s.integrations as { x_configured?: boolean; ai_enabled?: boolean; connected_accounts?: Record<string, number>; share_jobs_30d?: Record<string, number> };
  return (
    <div className="space-y-4 p-4">
      <p className="text-sm text-ink-2">Showing: {s.scope}</p>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {s.users_total !== null && <Tile label="People registered" value={s.users_total} />}
        {s.users_active_30d !== null && <Tile label="Active in 30 days" value={s.users_active_30d} />}
        <Tile label="Issues reported" value={s.issues_total} />
        <Tile label="Open reports" value={s.open_reports} />
        <Tile label="Posts on hold" value={s.held_posts} />
        <Tile label="Open appeals" value={s.open_appeals} />
        <Tile label="Correction requests" value={s.open_corrections} />
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <List title="Issues by state" data={s.issues_by_state} />
        <List title="Issues by district" data={s.issues_by_district} />
        <section aria-label="Trending campaigns" className="rounded-xl border border-border p-3"><h3 className="mb-2 text-sm font-bold text-ink">Trending campaigns (24h)</h3>{s.trending_campaigns.length ? <ol className="list-decimal pl-5 text-sm text-ink-2">{s.trending_campaigns.map((c) => <li key={c}>{c}</li>)}</ol> : <p className="text-sm text-ink-3">None qualify right now.</p>}</section>
        <section aria-label="Integrations" className="rounded-xl border border-border p-3 text-sm text-ink-2">
          <h3 className="mb-2 font-bold text-ink">Integrations</h3>
          <p>Posting to X: {integ.x_configured ? "configured" : "not configured (manual links only)"}</p>
          <p>AI: {integ.ai_enabled ? "on" : "off"}</p>
          <p>Connected X accounts: {integ.connected_accounts?.x ?? 0}</p>
          <p>Shares in 30 days: {Object.entries(integ.share_jobs_30d ?? {}).map(([k, v]) => `${k.replace(/_/g, " ")} ${v}`).join(", ") || "none"}</p>
        </section>
        <List title="Directory and geography" data={s.directory} />
      </div>
    </div>
  );
}
