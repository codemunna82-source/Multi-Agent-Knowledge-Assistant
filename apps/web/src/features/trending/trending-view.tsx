"use client";

import { useQuery } from "@tanstack/react-query";
import { Users } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { StatusBadge } from "@/components/feed/status-badge";
import { EmptyState } from "@/components/ui/empty-state";
import { useMe } from "@/features/auth/use-session";
import { api, type Schemas } from "@/lib/api";
import { categoryLabel } from "@/lib/issues";

type Item = Schemas["TrendItem"];

export const FACTOR_LABEL: Record<string, string> = {
  effective_participants: "People (weighted)", growth: "Growth", recency: "Recency", diversity: "Spread of places", evidence: "Verified evidence", burst: "Burst check", cluster: "New-account check",
};

export function Breakdown({ breakdown }: { breakdown: Record<string, number> }) {
  return (
    <details className="mt-2 text-xs text-ink-3">
      <summary className="cursor-pointer select-none">Why is this trending?</summary>
      <dl className="mt-2 grid grid-cols-2 gap-x-4 gap-y-1 sm:grid-cols-3">
        {Object.entries(breakdown).map(([k, v]) => (
          <div key={k} className="flex justify-between gap-2"><dt>{FACTOR_LABEL[k] ?? k}</dt><dd className="tabular-nums text-ink-2">{v}</dd></div>
        ))}
      </dl>
    </details>
  );
}

export function TrendRow({ item }: { item: Item }) {
  return (
    <li className="flex gap-3 border-b border-border px-4 py-3">
      <span className="w-6 shrink-0 text-right text-lg font-extrabold text-ink-3" aria-label={`Rank ${item.rank}`}>{item.rank}</span>
      <div className="min-w-0 flex-1">
        {item.issue ? (
          <>
            <Link href={`/issues/${item.post_id}`} className="font-bold text-ink hover:underline">{item.issue.title}</Link>
            <div className="mt-1 flex flex-wrap items-center gap-2 text-xs">
              <span className="rounded-full border border-border px-2 py-0.5 text-ink-2">{categoryLabel(item.issue.category)}</span>
              <StatusBadge status={item.issue.status} />
              {item.area && <span className="truncate text-ink-3">{item.area}</span>}
            </div>
          </>
        ) : item.campaign_id ? (
          <>
            <Link href={`/campaigns/${item.campaign_id}`} className="font-bold text-ink hover:underline">{item.title}</Link>
            <p className="mt-1 text-xs text-ink-3">#{item.hashtag}{item.area ? ` · ${item.area}` : ""}</p>
          </>
        ) : (
          <p className="font-bold text-ink">#{item.hashtag}</p>
        )}
        <p className="mt-1 flex items-center gap-1 text-sm text-ink-2"><Users aria-hidden className="h-3.5 w-3.5" />{item.participants} different {item.participants === 1 ? "person" : "people"}</p>
        <Breakdown breakdown={item.breakdown} />
      </div>
    </li>
  );
}

export function TrendingView() {
  const me = useMe();
  const [scope, setScope] = useState<string>("india");
  const [windowHours, setWindowHours] = useState<24 | 168>(24);
  const [subject, setSubject] = useState<"issue" | "hashtag" | "campaign">("issue");
  const path = me.data?.location_path ?? [];
  const scopes = [{ key: "india", label: "India", id: undefined as string | undefined }, ...path.filter((p) => p.level === "state" || p.level === "district").map((p) => ({ key: p.id, label: p.name_en, id: p.id as string | undefined }))];
  const active = scopes.find((s) => s.key === scope) ?? scopes[0];

  const q = useQuery({
    queryKey: ["trending", active.id ?? "india", windowHours, subject],
    queryFn: async () => (await api.GET("/api/v1/trending", { params: { query: { location_id: active.id, window_hours: windowHours, subject } } })).data ?? null,
  });
  const pill = (on: boolean) => `rounded-full px-3 py-1 text-sm font-semibold ${on ? "bg-brand text-brand-ink" : "bg-surface-2 text-ink-2"}`;
  return (
    <>
      <div className="space-y-3 border-b border-border p-4">
        <div className="flex flex-wrap gap-2" role="group" aria-label="Area">{scopes.map((s) => <button key={s.key} type="button" aria-pressed={active.key === s.key} className={pill(active.key === s.key)} onClick={() => setScope(s.key)}>{s.label}</button>)}</div>
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex gap-2" role="group" aria-label="What">{(["issue", "hashtag", "campaign"] as const).map((k) => <button key={k} type="button" aria-pressed={subject === k} className={pill(subject === k)} onClick={() => setSubject(k)}>{k === "issue" ? "Issues" : k === "hashtag" ? "Hashtags" : "Campaigns"}</button>)}</div>
          <div className="flex gap-2" role="group" aria-label="Time">{([24, 168] as const).map((h) => <button key={h} type="button" aria-pressed={windowHours === h} className={pill(windowHours === h)} onClick={() => setWindowHours(h)}>{h === 24 ? "24 hours" : "7 days"}</button>)}</div>
          <Link href="/trending/how" className="ml-auto text-sm text-brand hover:underline">How trending works</Link>
        </div>
      </div>
      {q.isPending ? (
        <p role="status" className="p-6 text-sm text-ink-2">Loading…</p>
      ) : !q.data || q.data.items.length === 0 ? (
        <EmptyState title="Nothing is trending here right now">Items appear when enough different people take part over time. Likes alone, brand-new accounts and one-minute bursts do not count.</EmptyState>
      ) : (
        <ol>{q.data.items.map((i) => <TrendRow key={`${i.rank}-${i.post_id ?? i.campaign_id ?? i.hashtag}`} item={i} />)}</ol>
      )}
    </>
  );
}
