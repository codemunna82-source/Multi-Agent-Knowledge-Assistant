"use client";

import { Flag } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { api, errorMessage } from "@/lib/api";
import { cn } from "@/lib/cn";
import { useAuth } from "@/stores/auth";
import { REASONS } from "./rules";

export function ReportButton({ targetType, targetId, className }: { targetType: "post" | "comment" | "user" | "campaign"; targetId: string; className?: string }) {
  const signedIn = useAuth((s) => s.status === "authenticated");
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState<(typeof REASONS)[number]["value"]>("spam");
  const [detail, setDetail] = useState("");
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const base = "inline-flex items-center gap-1.5 rounded-full px-2.5 py-1.5 text-sm text-ink-3 transition hover:bg-surface-2";
  if (!signedIn) return <Link href="/login" aria-label="Report (sign in)" className={cn(base, className)}><Flag aria-hidden className="h-4 w-4" /></Link>;
  const send = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const { error: err } = await api.POST("/api/v1/reports", { body: { target_type: targetType, target_id: targetId, reason, detail: detail.trim() || null } });
    setBusy(false);
    if (err) return setError(errorMessage(err));
    setDone(true);
  };
  return (
    <>
      <button type="button" aria-label="Report" aria-expanded={open} onClick={() => setOpen((o) => !o)} className={cn(base, className)}><Flag aria-hidden className="h-4 w-4" /></button>
      {open && (
        <form onSubmit={send} aria-label="Report this" className="mt-2 w-full space-y-2 rounded-xl border border-border bg-surface-2 p-3 text-sm">
          {done ? (
            <p role="status" className="text-ink">Thank you. A moderator will review this. Many reports do not remove anything by themselves: a person decides.</p>
          ) : (
            <>
              <label className="block font-semibold text-ink" htmlFor={`rr-${targetId}`}>What is wrong?</label>
              <select id={`rr-${targetId}`} value={reason} onChange={(e) => setReason(e.target.value as typeof reason)} className="w-full rounded-lg border border-border bg-surface p-2">
                {REASONS.map((r) => <option key={r.value} value={r.value}>{r.label}</option>)}
              </select>
              <label className="block text-ink-2" htmlFor={`rd-${targetId}`}>More detail (optional)</label>
              <textarea id={`rd-${targetId}`} value={detail} onChange={(e) => setDetail(e.target.value)} rows={2} maxLength={1000} className="w-full rounded-lg border border-border bg-surface p-2" />
              <p className="text-xs text-ink-3">The person you report is not told who reported them.</p>
              {error && <p role="alert" className="text-danger">{error}</p>}
              <div className="flex gap-2"><Button type="submit" size="sm" disabled={busy}>{busy ? "Sending…" : "Send report"}</Button><Button variant="ghost" size="sm" onClick={() => setOpen(false)}>Cancel</Button></div>
            </>
          )}
        </form>
      )}
    </>
  );
}
