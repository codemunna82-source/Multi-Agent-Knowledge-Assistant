"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import { StatusBadge } from "@/components/feed/status-badge";
import { Button } from "@/components/ui/button";
import { Composer } from "@/features/feed/composer";
import { FeedList, throwIfError } from "@/features/feed/feed-list";
import { api, errorMessage } from "@/lib/api";
import { useAuth } from "@/stores/auth";
import { ShareButton } from "@/features/sharing/share-button";
import { STATUS_TEXT } from "./rules";

export function CampaignView({ id }: { id: string }) {
  const signedIn = useAuth((s) => s.status === "authenticated");
  const qc = useQueryClient();
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const q = useQuery({
    queryKey: ["campaign", id],
    queryFn: async () => {
      const res = await api.GET("/api/v1/campaigns/{campaign_id}", { params: { path: { campaign_id: id } } });
      if (res.error || !res.data) throw new Error(errorMessage(res.error, "Campaign not found."));
      return res.data;
    },
  });
  if (q.isPending) return <p role="status" className="p-6 text-sm text-ink-2">Loading…</p>;
  if (q.isError) return <p role="alert" className="p-6 text-sm text-danger">{q.error.message}</p>;
  const c = q.data;
  const toggle = async () => {
    setBusy(true);
    setError(null);
    const p = { params: { path: { campaign_id: id } } };
    const res = c.is_member ? await api.DELETE("/api/v1/campaigns/{campaign_id}/membership", p) : await api.PUT("/api/v1/campaigns/{campaign_id}/membership", p);
    setBusy(false);
    if (res.error) return setError(errorMessage(res.error));
    await qc.invalidateQueries({ queryKey: ["campaign", id] });
  };
  return (
    <>
      <section className="space-y-3 border-b border-border p-4">
        <h2 className="text-xl font-extrabold text-ink">{c.title}</h2>
        <div className="flex flex-wrap items-center gap-2 text-xs text-ink-2">
          <span className="rounded-full bg-surface-2 px-2 py-0.5 font-semibold">#{c.hashtag}</span>
          <span className="rounded-full border border-border px-2 py-0.5">{STATUS_TEXT[c.status]}</span>
          {c.location && <span className="text-ink-3">{c.location.label}</span>}
          <span className="text-ink-3">Started by <Link href={`/u/${c.creator.username}`} className="underline">@{c.creator.username}</Link></span>
        </div>
        <p className="whitespace-pre-wrap text-[15px] text-ink">{c.description}</p>
        {c.goal_text && <p className="text-sm text-ink-2"><strong>Goal:</strong> {c.goal_text}</p>}
        <p className="text-sm text-ink-2">{c.participant_count} different {c.participant_count === 1 ? "person has" : "people have"} posted · {c.post_count} posts · {c.member_count} members</p>
        {signedIn ? (
          c.is_creator ? <p className="text-xs text-ink-3">You started this campaign.</p> : (
            <Button variant={c.is_member ? "secondary" : "primary"} size="sm" aria-pressed={c.is_member} disabled={busy || (!c.is_member && c.status !== "active")} onClick={() => void toggle()}>
              {c.is_member ? "Joined" : "Join campaign"}
            </Button>
          )
        ) : <Link href="/login" className="text-sm font-semibold text-brand underline">Sign in to join</Link>}
        <div className="-ml-2"><ShareButton subject="campaign" id={c.id} /></div>
        {error && <p role="alert" className="text-sm text-danger">{error}</p>}
      </section>
      {c.issues.length > 0 && (
        <section className="border-b border-border p-4" aria-label="Linked issues">
          <h3 className="mb-2 text-sm font-bold text-ink">Issues this campaign is about</h3>
          <ul className="space-y-1 text-sm">{c.issues.map((i) => (
            <li key={i.post_id} className="flex items-center gap-2"><Link href={`/issues/${i.post_id}`} className="font-semibold text-ink hover:underline">{i.issue.title}</Link><StatusBadge status={i.issue.status} /></li>
          ))}</ul>
        </section>
      )}
      {c.offices.length > 0 && (
        <section className="border-b border-border p-4" aria-label="Offices mentioned">
          <h3 className="mb-2 text-sm font-bold text-ink">Offices mentioned</h3>
          <ul className="space-y-1 text-sm">{c.offices.map((o) => <li key={o.id}><Link href={`/representatives/${o.id}`} className="hover:underline">{o.title}</Link></li>)}</ul>
          <p className="mt-2 text-xs text-ink-3">{c.office_note}</p>
        </section>
      )}
      {signedIn && c.status === "active" && <Composer initialBody={`#${c.hashtag} `} onPosted={() => void qc.invalidateQueries({ queryKey: ["campaign", id] })} />}
      <FeedList
        queryKey={["feed", "campaign", id]}
        empty="No posts under this hashtag yet."
        fetchPage={async (cursor) => throwIfError(await api.GET("/api/v1/campaigns/{campaign_id}/posts", { params: { path: { campaign_id: id }, query: { cursor, limit: 20 } } }))}
      />
    </>
  );
}
