"use client";

import { createContext, useContext } from "react";
import { useLiveEvents, useUnreadCount } from "@/features/social/use-live-events";

const Ctx = createContext(0);
export const useUnread = () => useContext(Ctx);

export function LiveProvider({ children }: { children: React.ReactNode }) {
  const live = useLiveEvents();
  const unread = useUnreadCount(live);
  return <Ctx.Provider value={unread}>{children}</Ctx.Provider>;
}

export function UnreadBadge({ className = "" }: { className?: string }) {
  const n = useUnread();
  if (n <= 0) return null;
  return (
    <span className={`grid min-w-5 place-items-center rounded-full bg-brand px-1 text-[11px] font-bold leading-5 text-brand-ink ${className}`}>
      <span aria-hidden>{n > 99 ? "99+" : n}</span>
      <span className="sr-only">{n} unread</span>
    </span>
  );
}
