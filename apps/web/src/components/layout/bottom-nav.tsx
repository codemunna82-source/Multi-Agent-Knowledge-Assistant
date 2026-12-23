"use client";

import { Megaphone } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { cn } from "@/lib/cn";
import { MOBILE_NAV_SLUGS, NAV_ITEMS } from "@/lib/nav";
import { isActive } from "./left-nav";
import { UnreadBadge } from "./live-provider";

export function BottomNav() {
  const pathname = usePathname();
  const items = MOBILE_NAV_SLUGS.map((slug) => NAV_ITEMS.find((n) => n.slug === slug)!);
  const [first, second, ...rest] = items;
  const link = ({ href, label, icon: Icon }: (typeof items)[number]) => {
    const active = isActive(pathname, href);
    return (
      <Link key={href} href={href} aria-current={active ? "page" : undefined} className={cn("flex flex-1 flex-col items-center gap-0.5 py-2 text-[11px]", active ? "font-bold text-brand" : "text-ink-3")}>
        <span className="relative">
          <Icon aria-hidden className="h-6 w-6" />
          {href === "/notifications" && <UnreadBadge className="absolute -right-3 -top-1" />}
        </span>
        {label.replace("India ", "")}
      </Link>
    );
  };
  return (
    <nav aria-label="Main" className="fixed inset-x-0 bottom-0 z-30 flex items-end border-t border-border bg-surface pb-[env(safe-area-inset-bottom)] md:hidden">
      {link(first)}
      {link(second)}
      <Link href="/compose" aria-label="Post or report an issue" className="-mt-5 mb-2 grid h-14 w-14 place-items-center rounded-full bg-accent text-accent-ink shadow-lg ring-4 ring-surface">
        <Megaphone aria-hidden className="h-7 w-7" />
      </Link>
      {rest.map(link)}
    </nav>
  );
}
