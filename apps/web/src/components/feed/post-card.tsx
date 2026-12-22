import { Lock, MapPin } from "lucide-react";
import Link from "next/link";
import { Avatar } from "@/components/ui/avatar";
import { mediaUrl } from "@/lib/media-url";
import type { Schemas } from "@/lib/api";
import { relativeTime } from "@/lib/time";
import { categoryLabel } from "@/lib/issues";
import { ClaimBadge } from "./claim-badge";
import { PostActions } from "./post-actions";
import { RichText } from "./rich-text";
import { StatusBadge } from "./status-badge";

export type Post = Schemas["PostOut"];

function MediaGrid({ media }: { media: Post["media"] }) {
  const items = media.map((m) => ({ ...m, src: mediaUrl(m.url) })).filter((m) => m.src);
  if (items.length === 0) return null;
  if (items[0].kind === "video") {
    return <video controls preload="metadata" src={items[0].src!} className="mt-3 max-h-96 w-full rounded-xl bg-black" />;
  }
  return (
    <div className={`mt-3 grid gap-1 overflow-hidden rounded-xl ${items.length > 1 ? "grid-cols-2" : "grid-cols-1"}`}>
      {items.map((m) => (
        // eslint-disable-next-line @next/next/no-img-element
        <img key={m.id} src={m.src!} alt="Photo attached to this post" loading="lazy" width={m.width ?? undefined} height={m.height ?? undefined} className="max-h-80 w-full object-cover" />
      ))}
    </div>
  );
}

export function PostCard({ post, actions = true }: { post: Post; actions?: boolean }) {
  const { author } = post;
  return (
    <article className="flex gap-3 border-b border-border px-4 py-4">
      <Link href={`/u/${author.username}`} aria-label={`${author.display_name}'s profile`}>
        <Avatar name={author.display_name} src={mediaUrl(author.avatar_url)} size={44} />
      </Link>
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-x-2 text-sm">
          <Link href={`/u/${author.username}`} className="font-semibold text-ink hover:underline">{author.display_name}</Link>
          <span className="text-ink-3">@{author.username}</span>
          <span className="text-ink-3" aria-hidden>·</span>
          <Link href={`/post/${post.id}`} className="text-ink-3 hover:underline"><time dateTime={post.created_at}>{relativeTime(post.created_at)}</time></Link>
          {post.visibility === "private" && <span className="inline-flex items-center gap-1 text-xs text-ink-3"><Lock aria-hidden className="h-3 w-3" />Only you</span>}
        </div>
        {post.location && (
          <p className="mt-0.5 flex items-center gap-1 text-xs text-ink-3">
            <MapPin aria-hidden className="h-3 w-3 shrink-0" />
            <span className="truncate">{post.location.label}</span>
          </p>
        )}
        {post.issue && (
          <div className="mt-2">
            <Link href={`/issues/${post.id}`} className="text-base font-bold text-ink hover:underline">{post.issue.title}</Link>
            <div className="mt-1 flex flex-wrap items-center gap-2 text-xs">
              <span className="rounded-full border border-border px-2 py-0.5 text-ink-2">{categoryLabel(post.issue.category)}</span>
              <StatusBadge status={post.issue.status} />
            </div>
          </div>
        )}
        <div className="mt-2"><RichText text={post.body} mentions={post.mentions} /></div>
        <MediaGrid media={post.media} />
        <div className="mt-3"><ClaimBadge type={post.claim_type} /></div>
        {actions && <PostActions post={post} />}
      </div>
    </article>
  );
}
