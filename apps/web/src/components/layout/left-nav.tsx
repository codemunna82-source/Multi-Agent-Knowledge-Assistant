"use client";

import { Megaphone, Shield } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { cn } from "@/lib/cn";
import { NAV_ITEMS } from "@/lib/nav";
import { buttonClasses } from "@/components/ui/button";
import { useMe } from "@/features/auth/use-session";
import { isStaff } from "@/features/moderation/rules";
import { UnreadBadge } from "./live-provider";
import { AccountChip } from "./account-chip";
import { ThemeToggle } from "./theme-toggle";

export const isActive = (pathname: string, href: string) => (href === "/" ? pathname === "/" : pathname === href || pathname.startsWith(`${href}/`));

export function LeftNav() {
  const pathname = usePathname();
  const role = useMe().data?.role;
  const items = isStaff(role) ? [...NAV_ITEMS, { slug: "admin", href: "/admin", label: "Admin", icon: Shield, phase: 11, blurb: "" }] : NAV_ITEMS;
  return (
    <aside className="sticky top-0 hidden h-dvh w-64 shrink-0 flex-col gap-2 px-4 py-5 md:flex">
      <Link href="/" className="mb-2 flex items-center gap-2 px-3 text-xl font-extrabold tracking-tight text-ink">
        <span aria-hidden className="grid h-9 w-9 place-items-center rounded-xl bg-brand text-accent"><Megaphone className="h-5 w-5" /></span>
        <span className="leading-tight">Nagrik<span className="block text-[11px] font-semibold tracking-normal text-ink-3">आवाज़ उठाओ</span></span>
      </Link>
      <nav aria-label="Main" className="flex flex-1 flex-col gap-0.5 overflow-y-auto">
        {items.map(({ href, label, icon: Icon }) => {
          const active = isActive(pathname, href);
          return (
            <Link
              key={href}
              href={href}
              aria-current={active ? "page" : undefined}
              className={cn("flex items-center gap-3 rounded-full px-3 py-2.5 text-[15px] transition hover:bg-surface-2", active ? "bg-brand-soft font-bold text-brand shadow-[inset_3px_0_0_var(--accent)]" : "text-ink-2")}
            >
              <Icon aria-hidden className="h-5 w-5" />
              {label}
              {href === "/notifications" && <UnreadBadge className="ml-auto" />}
            </Link>
          );
        })}
        <Link href="/compose" className={buttonClasses("voice", "lg", "mt-4 w-full")}>
          <Megaphone aria-hidden className="h-5 w-5" />
          Raise your voice
        </Link>
      </nav>
      <AccountChip />
      <ThemeToggle />
    </aside>
  );
}
