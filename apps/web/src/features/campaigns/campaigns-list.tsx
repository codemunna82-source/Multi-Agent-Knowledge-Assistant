"use client";

import { useInfiniteQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import { Button, buttonClasses } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { api, errorMessage } from "@/lib/api";
import { CampaignCard } from "./campaign-card";
import { STATUS_TEXT } from "./rules";

export function CampaignsList() {
  const [status, setStatus] = useState<"" | "active" | "paused" | "concluded">("active");
  const [q, setQ] = useState("");
  const query = useInfiniteQuery({
    queryKey: ["campaigns", status, q.trim()],
    initialPageParam: undefined as string | undefined,
    queryFn: async ({ pageParam }) => {
      const res = await api.GET("/api/v1/campaigns", { params: { query: { cursor: pageParam, limit: 20, status: status || undefined, q: q.trim() || undefined } } });
      if (res.error || !res.data) throw new Error(errorMessage(res.error));
      return res.data;
    },
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  });
  const items = query.data?.pages.flatMap((p) => p.items) ?? [];
  return (
    <>
      <div className="flex flex-wrap items-center gap-2 border-b border-border p-4 text-sm">
        <label className="sr-only" htmlFor="c-q">Search campaigns</label>
        <input id="c-q" type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search campaigns" className="min-w-0 flex-1 rounded-full border border-border bg-surface px-3 py-1" />
        <label className="sr-only" htmlFor="c-status">Status</label>
        <select id="c-status" value={status} onChange={(e) => setStatus(e.target.value as typeof status)} className="rounded-full border border-border bg-surface px-2.5 py-1">
          <option value="">Any status</option>
          {(["active", "paused", "concluded"] as const).map((s) => <option key={s} value={s}>{STATUS_TEXT[s]}</option>)}
        </select>
        <Link href="/campaigns/new" className={buttonClasses("primary", "sm")}>Start a campaign</Link>
      </div>
      <p className="border-b border-border px-4 py-2 text-xs text-ink-3">Newest first. Campaigns are not ranked by popularity.</p>
      {query.isPending ? (
        <p role="status" className="p-6 text-sm text-ink-2">Loading…</p>
      ) : query.isError ? (
        <div role="alert" className="p-6 text-sm"><p className="text-danger">{errorMessage(query.error, "Could not load campaigns.")}</p><Button variant="secondary" size="sm" className="mt-3" onClick={() => void query.refetch()}>Try again</Button></div>
      ) : items.length === 0 ? (
        <EmptyState title="No campaigns match">Start one for your area and cause.</EmptyState>
      ) : (
        <ul>{items.map((c) => <CampaignCard key={c.id} c={c} />)}</ul>
      )}
      {query.hasNextPage && <div className="flex justify-center p-4"><Button variant="secondary" disabled={query.isFetchingNextPage} onClick={() => void query.fetchNextPage()}>{query.isFetchingNextPage ? "Loading…" : "Load more"}</Button></div>}
    </>
  );
}
