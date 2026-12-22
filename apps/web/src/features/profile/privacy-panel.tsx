"use client";

import { useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { api, errorMessage } from "@/lib/api";
import { useAuth } from "@/stores/auth";

export const CONFIRM_WORD = "DELETE";

export function PrivacyPanel() {
  const qc = useQueryClient();
  const clear = useAuth((s) => s.clear);
  const [typed, setTyped] = useState("");
  const [busy, setBusy] = useState<"export" | "delete" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [open, setOpen] = useState(false);

  const download = async () => {
    setBusy("export");
    setError(null);
    const { data, error: err } = await api.GET("/api/v1/me/export", { parseAs: "blob" });
    setBusy(null);
    if (err || !data) return setError(errorMessage(err, "Could not prepare your data. Please try again later."));
    const url = URL.createObjectURL(data as Blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "nagrik-my-data.json";
    a.click();
    URL.revokeObjectURL(url);
  };

  const erase = async () => {
    if (typed !== CONFIRM_WORD) return;
    setBusy("delete");
    setError(null);
    const { error: err } = await api.POST("/api/v1/me/delete", { body: { confirm: CONFIRM_WORD } });
    if (err) { setBusy(null); return setError(errorMessage(err)); }
    clear();
    qc.clear();
    // eslint-disable-next-line @next/next/no-location-assign-relative-destination -- a full reload is intended here
    window.location.assign(`${window.location.origin}/`); // a full reload: the sign-in guard on this page would otherwise redirect to /login first
  };

  return (
    <section aria-label="Your data" className="space-y-3 border-t border-border p-4 text-sm">
      <h2 className="font-bold text-ink">Your data</h2>
      <p className="text-ink-2">You can take a copy of everything we hold about you, or erase your account. Erasing removes your phone number, name, photo, posts and comments, and cannot be undone. See <Link href="/privacy" className="text-brand underline">how we handle data</Link>.</p>
      <Button variant="secondary" size="sm" disabled={busy !== null} onClick={() => void download()}>{busy === "export" ? "Preparing…" : "Download my data"}</Button>
      {!open ? (
        <div><Button variant="ghost" size="sm" onClick={() => setOpen(true)}>Delete my account</Button></div>
      ) : (
        <div className="space-y-2 rounded-xl border border-danger/40 p-3">
          <label htmlFor="del-confirm" className="block font-semibold text-ink">Type {CONFIRM_WORD} to confirm</label>
          <input id="del-confirm" value={typed} onChange={(e) => setTyped(e.target.value)} autoComplete="off" className="w-full rounded-lg border border-border bg-surface p-2" />
          <p className="text-xs text-ink-3">Moderation records and the audit trail are kept as the law requires. They do not contain your phone number.</p>
          <div className="flex gap-2">
            <Button size="sm" disabled={typed !== CONFIRM_WORD || busy !== null} onClick={() => void erase()}>{busy === "delete" ? "Erasing…" : "Erase my account now"}</Button>
            <Button variant="ghost" size="sm" onClick={() => { setOpen(false); setTyped(""); }}>Cancel</Button>
          </div>
        </div>
      )}
      {error && <p role="alert" className="text-danger">{error}</p>}
    </section>
  );
}
