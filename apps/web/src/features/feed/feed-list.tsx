"use client";

import { useInfiniteQuery } from "@tanstack/react-query";
import { Inbox } from "lucide-react";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { PostCard, type Post } from "@/components/feed/post-card";
import { errorMessage } from "@/lib/api";

export type Page = { items: Post[]; next_cursor?: string | null };
export type Fetcher = (cursor: string | undefined) => Promise<Page>;

/** Cursor-paginated list. `queryKey` should include everything the fetcher depends on. */
export function FeedList({ queryKey, fetchPage, empty, enabled = true }: { queryKey: unknown[]; fetchPage: Fetcher; empty?: string; enabled?: boolean }) {
  const q = useInfiniteQuery({
    queryKey,
    enabled,
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam }) => fetchPage(pageParam),
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  });

  if (q.isPending) return <p role="status" className="p-6 text-sm text-ink-2">Loading posts…</p>;
  if (q.isError) {
    return (
      <div role="alert" className="p-6 text-sm">
        <p className="text-danger">{errorMessage(q.error, "Could not load posts.")}</p>
        <Button variant="secondary" size="sm" className="mt-3" onClick={() => void q.refetch()}>Try again</Button>
      </div>
    );
  }
  const posts = q.data.pages.flatMap((p) => p.items);
  if (posts.length === 0) return <EmptyState icon={Inbox} title="Nothing here yet">{empty ?? "Be the first to post."}</EmptyState>;
  return (
    <div>
      {posts.map((p) => <PostCard key={p.id} post={p} />)}
      {q.hasNextPage && (
        <div className="flex justify-center p-4">
          <Button variant="secondary" onClick={() => void q.fetchNextPage()} disabled={q.isFetchingNextPage}>
            {q.isFetchingNextPage ? "Loading…" : "Load more"}
          </Button>
        </div>
      )}
    </div>
  );
}

export function throwIfError<T>(res: { data?: T; error?: unknown }): T {
  if (res.error || res.data === undefined) throw new Error(errorMessage(res.error));
  return res.data;
}
