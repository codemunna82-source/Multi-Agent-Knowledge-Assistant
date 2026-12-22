"use client";

import { Bookmark, Heart, MessageCircle, Repeat2 } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { api, errorMessage } from "@/lib/api";
import { cn } from "@/lib/cn";
import { useAuth } from "@/stores/auth";
import { PostAiTools } from "@/features/ai/post-ai-tools";
import { ReportButton } from "@/features/moderation/report-button";
import { ShareButton } from "@/features/sharing/share-button";
import type { Post } from "./post-card";

type Verb = "like" | "repost" | "bookmark";
type State = { liked: boolean; reposted: boolean; bookmarked: boolean; likes: number; reposts: number };

const call = (verb: Verb, id: string, on: boolean) => {
  const params = { params: { path: { post_id: id } } };
  if (verb === "like") return on ? api.PUT("/api/v1/posts/{post_id}/like", params) : api.DELETE("/api/v1/posts/{post_id}/like", params);
  if (verb === "repost") return on ? api.PUT("/api/v1/posts/{post_id}/repost", params) : api.DELETE("/api/v1/posts/{post_id}/repost", params);
  return on ? api.PUT("/api/v1/posts/{post_id}/bookmark", params) : api.DELETE("/api/v1/posts/{post_id}/bookmark", params);
};

const btn = "inline-flex items-center gap-1.5 rounded-full px-2.5 py-1.5 text-sm text-ink-3 transition hover:bg-surface-2 disabled:opacity-50";

/** Counts are shown as plain numbers. Nothing here ranks or promotes a post by how popular it is. */
export function PostActions({ post, showCommentLink = true }: { post: Post; showCommentLink?: boolean }) {
  const signedIn = useAuth((s) => s.status === "authenticated");
  const [s, setS] = useState<State>({
    liked: post.viewer.liked, reposted: post.viewer.reposted, bookmarked: post.viewer.bookmarked,
    likes: post.counts.likes, reposts: post.counts.reposts,
  });
  const [busy, setBusy] = useState<Verb | null>(null);
  const [error, setError] = useState<string | null>(null);
  const canRepost = !post.is_mine && post.visibility === "public";

  const toggle = async (verb: Verb) => {
    const key = verb === "like" ? "liked" : verb === "repost" ? "reposted" : "bookmarked";
    const on = !s[key];
    setBusy(verb);
    setError(null);
    const { data, error: err } = await call(verb, post.id, on);
    setBusy(null);
    if (err || !data) return setError(errorMessage(err));
    setS({ liked: data.liked, reposted: data.reposted, bookmarked: data.bookmarked, likes: data.like_count, reposts: data.repost_count });
  };

  const gate = (verb: Verb, label: string, Icon: typeof Heart, active: boolean, count?: number, disabled = false) =>
    signedIn ? (
      <button type="button" aria-pressed={active} aria-label={label} disabled={disabled || busy === verb} onClick={() => void toggle(verb)} className={cn(btn, active && "text-brand")}>
        <Icon aria-hidden className={cn("h-4 w-4", active && "fill-current")} />{count !== undefined && <span>{count}</span>}
      </button>
    ) : (
      <Link href="/login" aria-label={`${label} (sign in)`} className={btn}><Icon aria-hidden className="h-4 w-4" />{count !== undefined && <span>{count}</span>}</Link>
    );

  return (
    <div className="-ml-2 mt-2 flex flex-wrap items-center gap-1">
      {showCommentLink && (
        <Link href={`/post/${post.id}`} aria-label={`${post.counts.comments} comments`} className={btn}>
          <MessageCircle aria-hidden className="h-4 w-4" /><span>{post.counts.comments}</span>
        </Link>
      )}
      {gate("repost", s.reposted ? "Undo repost" : "Repost", Repeat2, s.reposted, s.reposts, !canRepost && !s.reposted)}
      {gate("like", s.liked ? "Unlike" : "Like", Heart, s.liked, s.likes, post.is_mine && !s.liked)}
      {gate("bookmark", s.bookmarked ? "Remove bookmark" : "Save", Bookmark, s.bookmarked)}
      {post.visibility === "public" && <ShareButton subject="post" id={post.id} />}
      {signedIn && post.visibility === "public" && <PostAiTools postId={post.id} body={post.body} />}
      {!post.is_mine && post.visibility === "public" && <ReportButton targetType="post" targetId={post.id} />}
      {error && <span role="alert" className="text-xs text-danger">{error}</span>}
    </div>
  );
}
