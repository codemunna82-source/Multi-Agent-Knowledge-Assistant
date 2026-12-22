"use client";

import { useQuery } from "@tanstack/react-query";
import { EmptyState } from "@/components/ui/empty-state";
import { api } from "@/lib/api";
import { FollowButton } from "@/features/social/follow-button";
import { HolderRow, SourceLink } from "./office-card";

export function OfficeView({ id }: { id: string }) {
  const q = useQuery({
    queryKey: ["office", id],
    queryFn: async () => {
      const { data, response } = await api.GET("/api/v1/representatives/{office_id}", { params: { path: { office_id: id } } });
      return response.status === 404 ? null : (data ?? null);
    },
  });
  if (q.isPending) return <p role="status" className="p-6 text-sm text-ink-2">Loading…</p>;
  if (!q.data) return <EmptyState title="Office not found">It may have been removed.</EmptyState>;
  const o = q.data;
  return (
    <div className="space-y-4 p-4">
      <div>
        <div className="flex flex-wrap items-center gap-3"><h2 className="text-lg font-bold text-ink">{o.title}</h2><FollowButton kind="office" id={o.id} initial={false} /></div>
        <p className="text-sm text-ink-3">{[o.constituency, o.department, o.area].filter(Boolean).join(" · ")}</p>
      </div>
      {o.responsibilities && <p className="text-sm text-ink-2">{o.responsibilities} <SourceLink url={o.responsibilities_source_url} /></p>}
      <section aria-label="Current holder">
        <h3 className="text-sm font-bold uppercase tracking-wide text-ink-3">Current</h3>
        {o.holders.length ? o.holders.map((h) => <HolderRow key={h.id} holder={h} />) : <p className="py-2 text-sm text-ink-2">No current holder is recorded yet.</p>}
      </section>
      {o.past_holders.length > 0 && (
        <section aria-label="Past holders">
          <h3 className="text-sm font-bold uppercase tracking-wide text-ink-3">Earlier</h3>
          <div className="divide-y divide-border">{o.past_holders.map((h) => <HolderRow key={h.id} holder={h} />)}</div>
        </section>
      )}
    </div>
  );
}
