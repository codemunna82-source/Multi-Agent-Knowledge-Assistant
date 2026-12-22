"use client";

import { useInfiniteQuery, useQueryClient } from "@tanstack/react-query";
import { Bell } from "lucide-react";
import Link from "next/link";
import { Avatar } from "@/components/ui/avatar";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { api, errorMessage, type Schemas } from "@/lib/api";
import { cn } from "@/lib/cn";
import { mediaUrl } from "@/lib/media-url";
import { relativeTime } from "@/lib/time";

const VERB: Partial<Record<Schemas["NotificationType"], string>> = {
  like: "liked your post", comment: "commented on your post", repost: "reposted your post", mention: "mentioned you", follow: "started following you",
};

export function notificationHref(n: Schemas["NotificationOut"]): string {
  if (n.type === "moderation") return "/notices";
  if (n.target_type === "post" && n.target_id) return `/post/${n.target_id}`;
  if (n.type === "follow" && n.actor) return `/u/${n.actor.username}`;
  return "/notifications";
}

export function NotificationsView() {
  const qc = useQueryClient();
  const q = useInfiniteQuery({
    queryKey: ["notifications"],
    initialPageParam: undefined as string | undefined,
    queryFn: async ({ pageParam }) => {
      const { data, error } = await api.GET("/api/v1/notifications", { params: { query: { cursor: pageParam, limit: 30 } } });
      if (error || !data) throw new Error(errorMessage(error));
      return data;
    },
    getNextPageParam: (l) => l.next_cursor ?? undefined,
  });
  const markAll = async () => {
    await api.POST("/api/v1/notifications/read", { body: {} });
    await qc.invalidateQueries({ queryKey: ["notifications"] });
  };
  if (q.isPending) return <p role="status" className="p-6 text-sm text-ink-2">Loading…</p>;
  if (q.isError) return <p role="alert" className="p-6 text-sm text-danger">Could not load notifications.</p>;
  const items = q.data.pages.flatMap((p) => p.items);
  if (items.length === 0) return <EmptyState icon={Bell} title="No notifications yet">Likes, comments, mentions and new followers show up here.</EmptyState>;
  return (
    <>
      <div className="flex justify-end border-b border-border p-2"><Button variant="ghost" size="sm" onClick={() => void markAll()}>Mark all as read</Button></div>
      <ul>
        {items.map((n) => (
          <li key={n.id} className={cn("border-b border-border", !n.read && "bg-brand-soft/40")}>
            <Link href={notificationHref(n)} className="flex gap-3 px-4 py-3 hover:bg-surface-2">
              <Avatar name={n.actor?.display_name ?? "?"} src={mediaUrl(n.actor?.avatar_url)} size={36} />
              <div className="min-w-0 text-sm">
                {n.type === "moderation" ? (
                  <p><strong className="text-ink">Moderation notice</strong> <time dateTime={n.created_at} className="text-ink-3">{relativeTime(n.created_at)}</time></p>
                ) : <p><strong className="text-ink">{n.actor?.display_name ?? "Someone"}</strong> <span className="text-ink-2">{VERB[n.type] ?? "interacted with you"}</span> <time dateTime={n.created_at} className="text-ink-3">{relativeTime(n.created_at)}</time></p>}
                {n.snippet && <p className={n.type === "moderation" ? "text-ink-2" : "truncate text-ink-3"}>{n.snippet}</p>}
              </div>
            </Link>
          </li>
        ))}
      </ul>
      {q.hasNextPage && <div className="flex justify-center p-4"><Button variant="secondary" onClick={() => void q.fetchNextPage()}>Load more</Button></div>}
    </>
  );
}
