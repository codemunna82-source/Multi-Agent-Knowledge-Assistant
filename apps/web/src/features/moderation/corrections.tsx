"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { api, errorMessage } from "@/lib/api";
import { safeHref } from "@/lib/safe-url";
import { useAuth } from "@/stores/auth";

export function PostCorrections({ postId, isMine }: { postId: string; isMine: boolean }) {
  const signedIn = useAuth((s) => s.status === "authenticated");
  const list = useQuery({ queryKey: ["corrections", postId], queryFn: async () => (await api.GET("/api/v1/posts/{post_id}/corrections", { params: { path: { post_id: postId } } })).data ?? [] });
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const [url, setUrl] = useState("");
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const send = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const { error: err } = await api.POST("/api/v1/posts/{post_id}/corrections", { params: { path: { post_id: postId } }, body: { statement: text.trim(), evidence_url: url.trim() || null } });
    setBusy(false);
    if (err) return setError(errorMessage(err));
    setSent(true);
  };
  return (
    <section aria-label="Corrections" className="space-y-2 border-b border-border px-4 py-3 text-sm">
      {(list.data ?? []).map((c) => {
        const href = safeHref(c.evidence_url);
        return (
          <div key={c.id} className="rounded-xl border border-border bg-surface-2 p-3">
            <p className="text-xs font-bold uppercase tracking-wide text-ink-3">Correction or reply</p>
            <p className="mt-1 whitespace-pre-wrap text-ink">{c.statement}</p>
            {href && <a href={href} target="_blank" rel="noopener noreferrer" className="text-brand underline">Evidence</a>}
            <p className="mt-1 text-xs text-ink-3">{c.note}</p>
          </div>
        );
      })}
      {signedIn && !isMine && !sent && !open && <Button variant="ghost" size="sm" onClick={() => setOpen(true)}>Ask for a correction or reply</Button>}
      {sent && <p role="status" className="text-ink-2">Thank you. A moderator will review your request before anything is shown.</p>}
      {open && !sent && (
        <form onSubmit={send} className="space-y-2" aria-label="Ask for a correction">
          <p className="text-ink-2">Use this if the post is wrong about you, your work or your office. Moderators review it first. Your name is not shown.</p>
          <label className="block font-semibold text-ink" htmlFor="corr-text">What is wrong or missing?</label>
          <textarea id="corr-text" value={text} onChange={(e) => setText(e.target.value)} rows={4} maxLength={2000} className="w-full rounded-lg border border-border bg-surface p-2" />
          <label className="block text-ink-2" htmlFor="corr-url">Link to evidence (optional)</label>
          <input id="corr-url" value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://" className="w-full rounded-lg border border-border bg-surface p-2" />
          {error && <p role="alert" className="text-danger">{error}</p>}
          <Button type="submit" size="sm" disabled={busy || text.trim().length < 20}>{busy ? "Sending…" : "Send for review"}</Button>
        </form>
      )}
    </section>
  );
}
