import { BadgeCheck, CircleHelp, ExternalLink } from "lucide-react";
import Link from "next/link";
import { Card } from "@/components/ui/card";
import type { Schemas } from "@/lib/api";
import { safeHref } from "@/lib/safe-url";

type Holder = Schemas["HolderOut"];
type Office = Schemas["OfficeOut"];

export function SourceLink({ url, children = "Source" }: { url: string | null | undefined; children?: React.ReactNode }) {
  const href = safeHref(url);
  if (!href) return null;
  return (
    <a href={href} target="_blank" rel="noopener noreferrer nofollow" className="inline-flex items-center gap-1 text-brand hover:underline">
      {children}<ExternalLink aria-hidden className="h-3 w-3" />
    </a>
  );
}

export function VerifiedBadge({ holder }: { holder: Holder }) {
  return holder.verified ? (
    <span className="inline-flex items-center gap-1 rounded-full bg-fact-soft px-2 py-0.5 text-xs font-semibold text-fact" title="A reviewer checked this against the source">
      <BadgeCheck aria-hidden className="h-3.5 w-3.5" />Checked against source
    </span>
  ) : (
    <span className="inline-flex items-center gap-1 rounded-full bg-allegation-soft px-2 py-0.5 text-xs font-semibold text-allegation" title="Taken from the source below, not yet checked by a reviewer">
      <CircleHelp aria-hidden className="h-3.5 w-3.5" />Not yet checked
    </span>
  );
}

export function HolderRow({ holder }: { holder: Holder }) {
  const contact = Object.entries(holder.official_contact);
  return (
    <div className="space-y-1 py-2">
      <p className="flex flex-wrap items-center gap-2">
        <span className="font-semibold text-ink">{holder.full_name}</span>
        {holder.party && <span className="text-sm text-ink-2">{holder.party}</span>}
        <VerifiedBadge holder={holder} />
      </p>
      <p className="text-xs text-ink-3">
        Since {holder.term_start}{holder.term_end ? ` until ${holder.term_end}` : ""} · <SourceLink url={holder.source_url} />
      </p>
      {contact.length > 0 && (
        <ul className="text-sm text-ink-2" aria-label="Official contact">
          {contact.map(([k, v]) => {
            const link = k === "website" ? safeHref(v) : k === "email" && /^[^\s@]+@[^\s@]+$/.test(v) ? `mailto:${v}` : null;
            return <li key={k}><span className="capitalize">{k.replace("_", " ")}</span>: {link ? <a className="text-brand hover:underline" href={link} rel="noopener noreferrer nofollow">{v}</a> : v}</li>;
          })}
        </ul>
      )}
    </div>
  );
}

export function OfficeCard({ office }: { office: Office }) {
  return (
    <Card className="p-4">
      <h3 className="text-base font-bold text-ink"><Link href={`/representatives/${office.id}`} className="hover:underline">{office.title}</Link></h3>
      <p className="text-sm text-ink-3">{[office.constituency, office.department, office.area].filter((v, i, a) => v && a.indexOf(v) === i).join(" · ")}</p>
      {office.constituency_partial && (
        <p role="note" className="mt-2 rounded-lg bg-allegation-soft px-3 py-2 text-sm text-allegation">
          This constituency covers only part of this area. It may not be yours. Check the constituency map before contacting this office.
        </p>
      )}
      <div className="divide-y divide-border">
        {office.holders.length === 0 ? <p className="py-2 text-sm text-ink-2">No current holder is recorded yet.</p> : office.holders.map((h) => <HolderRow key={h.id} holder={h} />)}
      </div>
      {office.responsibilities && (
        <p className="mt-2 text-sm text-ink-2">{office.responsibilities} <SourceLink url={office.responsibilities_source_url} /></p>
      )}
    </Card>
  );
}
