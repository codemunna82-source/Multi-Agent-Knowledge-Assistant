"use client";

import { ReportButton } from "@/features/moderation/report-button";
import { PostCorrections } from "@/features/moderation/corrections";
import { useInfiniteQuery, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import { PostCard } from "@/components/feed/post-card";
import { RichText } from "@/components/feed/rich-text";
import { Avatar } from "@/components/ui/avatar";
import { Button, buttonClasses } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { useMe } from "@/features/auth/use-session";
import { api, errorMessage, type Schemas } from "@/lib/api";
import { mediaUrl } from "@/lib/media-url";
import { relativeTime } from "@/lib/time";
import { useAuth } from "@/stores/auth";

type Comment = Schemas["CommentOut"];

function CommentForm({ postId, parentId, onDone, placeholder }: { postId: string; parentId?: string; onDone: () => void; placeholder: string }) {
  const [body, setBody] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const { error: err } = await api.POST("/api/v1/posts/{post_id}/comments", { params: { path: { post_id: postId } }, body: { body: body.trim(), parent_id: parentId ?? null } });
    setBusy(false);
    if (err) return setError(errorMessage(err));
    setBody("");
    onDone();
  };
  return (
    <form onSubmit={submit} className="space-y-2" aria-label={placeholder}>
      <label className="sr-only" htmlFor={`c-${parentId ?? "top"}`}>{placeholder}</label>
      <textarea id={`c-${parentId ?? "top"}`} value={body} onChange={(e) => setBody(e.target.value)} rows={2} maxLength={1000} placeholder={placeholder} className="w-full rounded-xl border border-border bg-surface p-2.5 text-[15px]" />
      <div className="flex items-center gap-2">
        <Button type="submit" size="sm" disabled={busy || !body.trim()}>{busy ? "Posting…" : "Reply"}</Button>
        {error && <span role="alert" className="text-sm text-danger">{error}</span>}
      </div>
    </form>
  );
}

function CommentRow({ c, postId, onChanged, isReply = false }: { c: Comment; postId: string; onChanged: () => void; isReply?: boolean }) {
  const signedIn = useAuth((s) => s.status === "authenticated");
  const [replying, setReplying] = useState(false);
  const [showReplies, setShowReplies] = useState(false);
  const replies = useQuery({
    queryKey: ["replies", c.id],
    enabled: showReplies,
    queryFn: async () => (await api.GET("/api/v1/posts/{post_id}/comments", { params: { path: { post_id: postId }, query: { parent_id: c.id, limit: 50 } } })).data?.items ?? [],
  });
  const remove = async () => {
    await api.DELETE("/api/v1/comments/{comment_id}", { params: { path: { comment_id: c.id } } });
    onChanged();
  };
  return (
    <li className="flex gap-3 py-3">
      <Avatar name={c.author.display_name} src={mediaUrl(c.author.avatar_url)} size={isReply ? 28 : 36} />
      <div className="min-w-0 flex-1 space-y-1">
        <p className="flex flex-wrap items-center gap-x-2 text-sm">
          <Link href={`/u/${c.author.username}`} className="font-semibold text-ink hover:underline">{c.author.display_name}</Link>
          <span className="text-ink-3">@{c.author.username}</span>
          <time dateTime={c.created_at} className="text-ink-3">{relativeTime(c.created_at)}</time>
        </p>
        <RichText text={c.body} />
        <div className="flex gap-3 text-sm text-ink-3">
          {signedIn ? <button type="button" className="hover:underline" onClick={() => setReplying((v) => !v)}>Reply</button> : <Link href="/login" className="hover:underline">Sign in to reply</Link>}
          {!isReply && c.reply_count > 0 && <button type="button" className="hover:underline" onClick={() => setShowReplies((v) => !v)}>{showReplies ? "Hide" : "Show"} {c.reply_count} {c.reply_count === 1 ? "reply" : "replies"}</button>}
          {c.is_mine && <button type="button" className="hover:underline" onClick={() => void remove()}>Delete</button>}
          {!c.is_mine && <ReportButton targetType="comment" targetId={c.id} className="-my-1.5 !px-1.5 !py-1" />}
        </div>
        {replying && <CommentForm postId={postId} parentId={c.id} placeholder="Write a reply" onDone={() => { setReplying(false); setShowReplies(true); void replies.refetch(); onChanged(); }} />}
        {showReplies && replies.data && (
          <ul className="divide-y divide-border border-l-2 border-border pl-3">
            {replies.data.map((r) => <CommentRow key={r.id} c={r} postId={postId} isReply onChanged={() => { void replies.refetch(); onChanged(); }} />)}
          </ul>
        )}
      </div>
    </li>
  );
}

export function PostThread({ id }: { id: string }) {
  const qc = useQueryClient();
  const token = useAuth((s) => s.accessToken);
  const signedIn = useAuth((s) => s.status === "authenticated");
  const me = useMe();
  const post = useQuery({
    queryKey: ["post", id, Boolean(token)],
    queryFn: async () => {
      const { data, response } = await api.GET("/api/v1/posts/{post_id}", { params: { path: { post_id: id } } });
      return response.status === 404 ? null : (data ?? null);
    },
  });
  const comments = useInfiniteQuery({
    queryKey: ["comments", id],
    initialPageParam: undefined as string | undefined,
    queryFn: async ({ pageParam }) => {
      const { data, error } = await api.GET("/api/v1/posts/{post_id}/comments", { params: { path: { post_id: id }, query: { cursor: pageParam, limit: 20 } } });
      if (error || !data) throw new Error(errorMessage(error));
      return data;
    },
    getNextPageParam: (l) => l.next_cursor ?? undefined,
  });
  const refresh = () => { void comments.refetch(); void qc.invalidateQueries({ queryKey: ["post", id] }); };

  if (post.isPending) return <p role="status" className="p-6 text-sm text-ink-2">Loading…</p>;
  if (!post.data) return <EmptyState title="Post not found">It may have been removed, or it is private.</EmptyState>;
  const items = comments.data?.pages.flatMap((p) => p.items) ?? [];
  return (
    <>
      <PostCard post={post.data} />
      <PostCorrections postId={id} isMine={post.data.is_mine} />
      <section aria-label="Comments" className="px-4 py-3">
        {signedIn && me.data?.profile ? (
          <CommentForm postId={id} placeholder="Add a comment" onDone={refresh} />
        ) : signedIn ? (
          <Link href="/onboarding" className={buttonClasses("secondary", "sm")}>Set up your profile to comment</Link>
        ) : (
          <Link href="/login" className={buttonClasses("secondary", "sm")}>Sign in to comment</Link>
        )}
        {comments.isError && <p role="alert" className="py-3 text-sm text-danger">Could not load comments.</p>}
        {!comments.isPending && items.length === 0 && <p className="py-4 text-sm text-ink-2">No comments yet.</p>}
        <ul className="divide-y divide-border">{items.map((c) => <CommentRow key={c.id} c={c} postId={id} onChanged={refresh} />)}</ul>
        {comments.hasNextPage && <Button variant="secondary" className="mt-2" onClick={() => void comments.fetchNextPage()}>Load more comments</Button>}
      </section>
    </>
  );
}
