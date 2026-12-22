"use client";

import Link from "next/link";
import { useState } from "react";
import { buttonClasses } from "@/components/ui/button";
import { useBootstrapSession } from "@/features/auth/use-session";
import { Composer } from "./composer";
import { ExploreFeed, FollowingFeed, HomeFeed } from "./feeds";

export function HomeView() {
  const status = useBootstrapSession();
  if (status === "unknown") return <p role="status" className="p-6 text-sm text-ink-2">Loading…</p>;
  if (status === "anonymous") {
    return (
      <>
        <div className="flex items-center justify-between gap-3 border-b border-border p-4 text-sm text-ink-2">
          <span>Sign in to post and see your district.</span>
          <Link href="/login" className={buttonClasses("primary", "sm")}>Sign in</Link>
        </div>
        <ExploreFeed />
      </>
    );
  }
  return <SignedInHome />;
}

function SignedInHome() {
  const [tab, setTab] = useState<"area" | "following">("area");
  return (
    <>
      <Composer />
      <div role="tablist" aria-label="Feed" className="flex border-b border-border">
        {([["area", "Your area"], ["following", "Following"]] as const).map(([key, label]) => (
          <button key={key} role="tab" type="button" aria-selected={tab === key} onClick={() => setTab(key)} className={`flex-1 py-3 text-sm font-semibold ${tab === key ? "border-b-2 border-brand text-ink" : "text-ink-3"}`}>{label}</button>
        ))}
      </div>
      {tab === "area" ? <HomeFeed /> : <FollowingFeed />}
    </>
  );
}
