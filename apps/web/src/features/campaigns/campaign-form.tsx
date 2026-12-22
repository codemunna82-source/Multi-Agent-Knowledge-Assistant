"use client";

import { useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { useMe } from "@/features/auth/use-session";
import { api, errorMessage } from "@/lib/api";
import { canCreate, cleanTag, validTag } from "./rules";

const field = "mt-1 w-full rounded-xl border border-border bg-surface p-2.5 text-[15px]";

export function CampaignForm() {
  const me = useMe();
  const qc = useQueryClient();
  const router = useRouter();
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [hashtag, setHashtag] = useState("");
  const [goal, setGoal] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  if (me.isLoading) return <p role="status" className="p-4 text-sm text-ink-2">Loading…</p>;
  const area = me.data?.location;
  if (!me.data?.profile || !area) {
    return <p className="p-4 text-sm text-ink-2">Set a username and your area first. <Link href={me.data?.profile ? "/my-location" : "/onboarding"} className="font-semibold text-brand underline">Continue</Link></p>;
  }
  const ok = canCreate({ title, description, hashtag, locationId: area.id }) && !busy;
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!ok) return;
    setBusy(true);
    setError(null);
    const { data, error: err } = await api.POST("/api/v1/campaigns", {
      body: { title: title.trim(), description: description.trim(), hashtag: cleanTag(hashtag), location_id: area.id, goal_text: goal.trim() || null },
    });
    setBusy(false);
    if (err || !data) return setError(errorMessage(err));
    await qc.invalidateQueries({ queryKey: ["campaigns"] });
    router.push(`/campaigns/${data.id}`);
  };
  return (
    <form onSubmit={submit} className="space-y-4 p-4" aria-label="Start a campaign">
      <p className="rounded-xl bg-surface-2 p-3 text-sm text-ink-2">A campaign is for one place: <strong>{area.name_en}</strong>. Anyone can join and post under its hashtag. Campaigns are not ranked by popularity, and mentioning an office is not an endorsement.</p>
      <label className="block text-sm font-semibold">Title
        <input value={title} onChange={(e) => setTitle(e.target.value)} maxLength={200} className={field} />
      </label>
      <label className="block text-sm font-semibold">Hashtag
        <input value={hashtag} onChange={(e) => setHashtag(e.target.value)} maxLength={51} placeholder="#FixOurRoad" className={field} aria-invalid={hashtag !== "" && !validTag(hashtag)} />
        {hashtag !== "" && !validTag(hashtag) && <span role="alert" className="text-xs font-normal text-danger">Use 2–50 letters or digits, no spaces, not only digits.</span>}
      </label>
      <label className="block text-sm font-semibold">What is it about?
        <textarea value={description} onChange={(e) => setDescription(e.target.value)} rows={5} maxLength={3000} className={field} />
      </label>
      <label className="block text-sm font-semibold">Goal (optional)
        <input value={goal} onChange={(e) => setGoal(e.target.value)} maxLength={300} placeholder="What would success look like?" className={field} />
      </label>
      {error && <p role="alert" className="text-sm text-danger">{error}</p>}
      <Button type="submit" disabled={!ok}>{busy ? "Creating…" : "Start campaign"}</Button>
    </form>
  );
}
