"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { RequireAuth } from "@/features/auth/require-auth";
import { useMe } from "@/features/auth/use-session";
import { EmptyState } from "@/components/ui/empty-state";
import { isStaff } from "@/features/moderation/rules";
import { cn } from "@/lib/cn";

const TABS = [
  { href: "/admin", label: "Overview" },
  { href: "/admin/reports", label: "Reports" },
  { href: "/admin/appeals", label: "Appeals" },
  { href: "/admin/corrections", label: "Corrections" },
  { href: "/admin/directory", label: "Directory" },
  { href: "/admin/users", label: "People" },
  { href: "/admin/audit", label: "Audit log" },
];

function Gate({ children }: { children: React.ReactNode }) {
  const me = useMe();
  const path = usePathname();
  if (me.isLoading) return <p role="status" className="p-6 text-sm text-ink-2">Loading…</p>;
  if (!isStaff(me.data?.role)) return <EmptyState title="Staff only">This area is for moderators and administrators.</EmptyState>;
  return (
    <>
      <nav aria-label="Admin" className="flex gap-1 overflow-x-auto border-b border-border px-2 py-2">
        {TABS.map((t) => (
          <Link key={t.href} href={t.href} aria-current={path === t.href ? "page" : undefined} className={cn("whitespace-nowrap rounded-full px-3 py-1 text-sm", path === t.href ? "bg-brand text-brand-ink font-semibold" : "text-ink-2 hover:bg-surface-2")}>{t.label}</Link>
        ))}
      </nav>
      <p className="border-b border-border px-4 py-2 text-xs text-ink-3">Your role: {me.data?.role.replace(/_/g, " ")}. Everything you do here is recorded.</p>
      {children}
    </>
  );
}

export function AdminShell({ children }: { children: React.ReactNode }) {
  return <RequireAuth><Gate>{children}</Gate></RequireAuth>;
}
