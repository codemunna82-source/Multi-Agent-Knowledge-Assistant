import { Avatar } from "@/components/ui/avatar";
import { ClaimBadge } from "@/components/feed/claim-badge";
import { StatusBadge } from "@/components/feed/status-badge";
import { RichText } from "@/components/feed/rich-text";
import type { Schemas } from "@/lib/api";
import { mediaUrl } from "@/lib/media-url";
import { relativeTime } from "@/lib/time";

export function Timeline({ updates }: { updates: Schemas["UpdateOut"][] }) {
  if (updates.length === 0) return <p className="px-4 py-3 text-sm text-ink-2">No updates yet.</p>;
  return (
    <ol className="space-y-4 px-4 py-3" aria-label="Updates">
      {updates.map((u) => (
        <li key={u.id} className="flex gap-3">
          <Avatar name={u.author.display_name} src={mediaUrl(u.author.avatar_url)} size={32} />
          <div className="min-w-0 flex-1 space-y-1.5">
            <p className="flex flex-wrap items-center gap-x-2 text-sm">
              <span className="font-semibold text-ink">{u.author.display_name}</span>
              {u.is_official_response && <span className="rounded-full bg-fact-soft px-2 py-0.5 text-xs font-semibold text-fact">Official response</span>}
              {u.by_reviewer && <span className="rounded-full bg-brand-soft px-2 py-0.5 text-xs font-semibold text-brand">Reviewer</span>}
              <time dateTime={u.created_at} className="text-ink-3">{relativeTime(u.created_at)}</time>
            </p>
            {u.new_status && <p className="text-sm text-ink-2">Marked as <StatusBadge status={u.new_status} /></p>}
            <RichText text={u.body} />
            {u.media.map((m) => {
              const src = mediaUrl(m.url);
              // eslint-disable-next-line @next/next/no-img-element
              return src ? <img key={m.id} src={src} alt="Photo attached to this update" loading="lazy" className="max-h-64 rounded-xl" /> : null;
            })}
            <ClaimBadge type={u.claim_type} />
          </div>
        </li>
      ))}
    </ol>
  );
}
