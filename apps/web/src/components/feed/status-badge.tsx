import { cn } from "@/lib/cn";
import { STATUS_LABEL, type Status } from "@/lib/issues";

const TONE: Record<Status, string> = {
  newly_reported: "bg-surface-2 text-ink-2",
  under_public_discussion: "bg-opinion-soft text-opinion",
  submitted_to_authority: "bg-allegation-soft text-allegation",
  acknowledged: "bg-brand-soft text-brand",
  in_progress: "bg-brand-soft text-brand",
  resolved: "bg-fact-soft text-fact",
  closed: "bg-surface-2 text-ink-3",
};

export function StatusBadge({ status, className }: { status: Status; className?: string }) {
  return <span className={cn("inline-flex rounded-full px-2 py-0.5 text-xs font-semibold", TONE[status], className)}>{STATUS_LABEL[status]}</span>;
}
