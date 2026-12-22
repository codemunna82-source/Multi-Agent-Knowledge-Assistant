"use client";

import { Share2 } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { api, errorMessage, type Schemas } from "@/lib/api";
import { cn } from "@/lib/cn";
import { useAuth } from "@/stores/auth";
import { PLATFORM_LABEL, STATE_LABEL, safeIntentUrl, type Platform } from "./rules";

type Job = Schemas["JobOut"];
type Subject = { subject: "post" | "campaign"; id: string };

export function ShareButton({ subject, id, className }: Subject & { className?: string }) {
  const signedIn = useAuth((s) => s.status === "authenticated");
  const [open, setOpen] = useState(false);
  const base = "inline-flex items-center gap-1.5 rounded-full px-2.5 py-1.5 text-sm text-ink-3 transition hover:bg-surface-2";
  if (!signedIn) return <Link href="/login" aria-label="Share (sign in)" className={cn(base, className)}><Share2 aria-hidden className="h-4 w-4" /></Link>;
  return (
    <>
      <button type="button" aria-label="Share" aria-expanded={open} onClick={() => setOpen((o) => !o)} className={cn(base, className)}><Share2 aria-hidden className="h-4 w-4" /></button>
      {open && <SharePanel subject={subject} id={id} onClose={() => setOpen(false)} />}
    </>
  );
}

export function SharePanel({ subject, id, onClose }: Subject & { onClose: () => void }) {
  const [platform, setPlatform] = useState<Platform>("x");
  const [job, setJob] = useState<Job | null>(null);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  const makePreview = async (p: Platform, edited?: string) => {
    setBusy(true);
    setError(null);
    setCopied(false);
    const { data, error: err } = await api.POST("/api/v1/share/preview", { body: { subject, id, platform: p, text: edited || null } });
    setBusy(false);
    if (err || !data) return setError(errorMessage(err));
    setJob(data);
    setText(data.preview_text);
  };

  const confirm = async () => {
    if (!job) return;
    setBusy(true);
    setError(null);
    const { data, error: err } = await api.POST("/api/v1/share/jobs/{job_id}/confirm", { params: { path: { job_id: job.id } }, body: { preview_sha: job.preview_sha } });
    setBusy(false);
    if (err || !data) return setError(errorMessage(err));
    setJob(data);
  };

  const cancel = async () => {
    if (job?.state === "awaiting_confirmation") await api.POST("/api/v1/share/jobs/{job_id}/cancel", { params: { path: { job_id: job.id } } });
    onClose();
  };

  const copy = async () => {
    try { await navigator.clipboard.writeText(`${job?.preview_text ?? ""}\n${job?.share_url ?? ""}`); setCopied(true); } catch { setError("Could not copy. Select the text and copy it yourself."); }
  };

  const intent = safeIntentUrl(job?.intent_url);
  const edited = job !== null && text.trim() !== job.preview_text;
  return (
    <div role="region" aria-label="Share" className="mt-2 w-full space-y-3 rounded-xl border border-border bg-surface-2 p-3 text-sm">
      <div className="flex flex-wrap gap-2" role="group" aria-label="Where to share">
        {(Object.keys(PLATFORM_LABEL) as Platform[]).map((p) => (
          <button key={p} type="button" aria-pressed={platform === p && job !== null} disabled={busy}
            className={cn("rounded-full px-3 py-1 font-semibold", platform === p && job ? "bg-brand text-brand-ink" : "bg-surface text-ink-2")}
            onClick={() => { setPlatform(p); void makePreview(p); }}>{PLATFORM_LABEL[p]}</button>
        ))}
      </div>
      {!job && !busy && <p className="text-ink-2">Pick where to share. You will see exactly what is sent before anything is posted.</p>}
      {job && (
        <>
          <label className="block font-semibold text-ink" htmlFor="share-text">Text to share</label>
          <textarea id="share-text" value={text} onChange={(e) => setText(e.target.value)} rows={3} maxLength={500} readOnly={job.state !== "awaiting_confirmation" && job.state !== "unsupported"} className="w-full rounded-lg border border-border bg-surface p-2" />
          <p className="break-all text-xs text-ink-3">Link added: {job.share_url}</p>
          {edited && <Button variant="secondary" size="sm" disabled={busy} onClick={() => void makePreview(platform, text)}>Update preview</Button>}
          <p className="text-ink-2" role="status">{STATE_LABEL[job.state] ?? job.state}</p>
          {job.mode === "api" && job.state === "awaiting_confirmation" && !edited && (
            <div className="space-y-2">
              <p className="text-ink">This will post the text above from your X account. It is not posted until you press the button.</p>
              <Button disabled={busy} onClick={() => void confirm()}>{busy ? "Posting…" : "Post to X now"}</Button>
            </div>
          )}
          {job.state === "published" && job.external_url && <a href={job.external_url} target="_blank" rel="noopener noreferrer" className="font-semibold text-brand underline">View your post on X</a>}
          {job.mode === "manual" && !edited && (
            <div className="space-y-2">
              {job.manual_note && <p className="text-ink-2">{job.manual_note}</p>}
              <div className="flex flex-wrap gap-2">
                {intent && <a href={intent} target="_blank" rel="noopener noreferrer" className="rounded-full bg-brand px-4 py-1.5 font-semibold text-brand-ink">Open {PLATFORM_LABEL[platform]}</a>}
                <Button variant="secondary" size="sm" onClick={() => void copy()}>{copied ? "Copied" : "Copy text"}</Button>
              </div>
            </div>
          )}
        </>
      )}
      {error && <p role="alert" className="text-danger">{error}</p>}
      <Button variant="ghost" size="sm" onClick={() => void cancel()}>{job?.state === "published" ? "Close" : "Cancel"}</Button>
    </div>
  );
}
