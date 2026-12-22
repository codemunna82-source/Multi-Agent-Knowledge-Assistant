import { BadgeCheck, MessageSquareQuote, TriangleAlert } from "lucide-react";
import { cn } from "@/lib/cn";

export type ClaimType = "verified_fact" | "user_allegation" | "opinion";

const CONFIG: Record<ClaimType, { label: string; hint: string; cls: string; Icon: typeof BadgeCheck }> = {
  verified_fact: { label: "Verified fact", hint: "Backed by evidence reviewed by the platform or an official record.", cls: "bg-fact-soft text-fact", Icon: BadgeCheck },
  user_allegation: { label: "User allegation", hint: "Reported by a user. Not established as fact.", cls: "bg-allegation-soft text-allegation", Icon: TriangleAlert },
  opinion: { label: "Opinion", hint: "The author's view.", cls: "bg-opinion-soft text-opinion", Icon: MessageSquareQuote },
};

/** Every post and issue shows one of these. Colour is never the only signal: icon + text are always present. */
export function ClaimBadge({ type, className }: { type: ClaimType; className?: string }) {
  const { label, hint, cls, Icon } = CONFIG[type];
  return (
    <span title={hint} className={cn("inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-semibold", cls, className)}>
      <Icon aria-hidden className="h-3.5 w-3.5" />
      {label}
    </span>
  );
}
