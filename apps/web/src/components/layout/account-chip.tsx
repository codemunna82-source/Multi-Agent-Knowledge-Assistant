"use client";

import { useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { Avatar } from "@/components/ui/avatar";
import { buttonClasses } from "@/components/ui/button";
import { useBootstrapSession, useMe } from "@/features/auth/use-session";
import { logout } from "@/lib/api";

export function AccountChip() {
  const status = useBootstrapSession();
  const me = useMe();
  const qc = useQueryClient();
  if (status === "unknown") return null;
  if (status === "anonymous") return <Link href="/login" className={buttonClasses("secondary", "md", "w-full")}>Sign in</Link>;
  const p = me.data?.profile;
  return (
    <div className="flex items-center gap-2 rounded-full px-2 py-1">
      <Avatar name={p?.display_name ?? "You"} size={32} />
      <div className="min-w-0 flex-1 text-sm leading-tight">
        <p className="truncate font-semibold">{p?.display_name ?? "Finish your profile"}</p>
        {p && <p className="truncate text-ink-3">@{p.username}</p>}
      </div>
      <button type="button" className="text-xs text-ink-3 underline" onClick={async () => { await logout(); qc.clear(); }}>Sign out</button>
    </div>
  );
}
