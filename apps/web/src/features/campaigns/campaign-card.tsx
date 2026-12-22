import { Users } from "lucide-react";
import Link from "next/link";
import type { Schemas } from "@/lib/api";
import { STATUS_TEXT } from "./rules";

export function CampaignCard({ c }: { c: Schemas["CampaignOut"] }) {
  return (
    <li className="border-b border-border px-4 py-3">
      <Link href={`/campaigns/${c.id}`} className="font-bold text-ink hover:underline">{c.title}</Link>
      <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-ink-2">
        <span className="rounded-full bg-surface-2 px-2 py-0.5 font-semibold">#{c.hashtag}</span>
        <span className="rounded-full border border-border px-2 py-0.5">{STATUS_TEXT[c.status]}</span>
        {c.location && <span className="truncate text-ink-3">{c.location.label}</span>}
      </div>
      <p className="mt-1 flex items-center gap-1 text-sm text-ink-2">
        <Users aria-hidden className="h-3.5 w-3.5" />
        {c.participant_count} {c.participant_count === 1 ? "person has" : "people have"} posted · {c.member_count} {c.member_count === 1 ? "member" : "members"}
      </p>
    </li>
  );
}
