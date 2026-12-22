"use client";

import { PageHeader } from "@/components/page-header";
import { RequireAuth } from "@/features/auth/require-auth";
import { FeedList, throwIfError } from "@/features/feed/feed-list";
import { api } from "@/lib/api";

export default function SavedPage() {
  return (
    <>
      <PageHeader title="Saved posts" subtitle="Only you can see this" />
      <RequireAuth>
        <FeedList
          queryKey={["feed", "saved"]}
          empty="Posts you save will appear here."
          fetchPage={async (cursor) => throwIfError(await api.GET("/api/v1/me/bookmarks", { params: { query: { cursor, limit: 20 } } }))}
        />
      </RequireAuth>
    </>
  );
}
