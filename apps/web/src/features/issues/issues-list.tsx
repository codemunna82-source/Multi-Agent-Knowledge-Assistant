"use client";

import Link from "next/link";
import { useState } from "react";
import { buttonClasses } from "@/components/ui/button";
import { FeedList, throwIfError } from "@/features/feed/feed-list";
import { api } from "@/lib/api";
import { CATEGORIES, STATUS_LABEL, type Category, type Status } from "@/lib/issues";

export function IssuesList() {
  const [category, setCategory] = useState<Category | "">("");
  const [status, setStatus] = useState<Status | "">("");
  return (
    <>
      <div className="flex flex-wrap items-center gap-2 border-b border-border p-4 text-sm">
        <label className="sr-only" htmlFor="f-cat">Category</label>
        <select id="f-cat" value={category} onChange={(e) => setCategory(e.target.value as Category | "")} className="rounded-full border border-border bg-surface px-2.5 py-1">
          <option value="">All categories</option>
          {CATEGORIES.map((c) => <option key={c.value} value={c.value}>{c.label}</option>)}
        </select>
        <label className="sr-only" htmlFor="f-status">Status</label>
        <select id="f-status" value={status} onChange={(e) => setStatus(e.target.value as Status | "")} className="rounded-full border border-border bg-surface px-2.5 py-1">
          <option value="">Any status</option>
          {(Object.keys(STATUS_LABEL) as Status[]).map((s) => <option key={s} value={s}>{STATUS_LABEL[s]}</option>)}
        </select>
        <Link href="/issues/new" className={buttonClasses("primary", "sm", "ml-auto")}>Report an issue</Link>
      </div>
      <FeedList
        queryKey={["feed", "issues", category, status]}
        empty="No issues match these filters."
        fetchPage={async (cursor) =>
          throwIfError(await api.GET("/api/v1/issues", { params: { query: { cursor, limit: 20, category: category || undefined, status: status || undefined } } }))
        }
      />
    </>
  );
}
