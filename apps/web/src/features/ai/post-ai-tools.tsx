"use client";

import { Languages } from "lucide-react";
import { useState } from "react";
import { api, errorMessage } from "@/lib/api";
import { AiNote } from "./ai-note";
import { useAiConfig } from "./hooks";

export function PostAiTools({ postId, body }: { postId: string; body: string }) {
  const cfg = useAiConfig();
  const [open, setOpen] = useState(false);
  const [lang, setLang] = useState("hi");
  const [result, setResult] = useState<{ text: string; note: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  if (!cfg.data?.enabled) return null;
  const run = async (kind: "translate" | "summarize") => {
    setBusy(true);
    setError(null);
    setResult(null);
    if (kind === "translate") {
      const { data, error: err } = await api.POST("/api/v1/ai/translate", { body: { text: body.slice(0, 2000), target: lang } });
      if (err || !data) setError(errorMessage(err)); else setResult({ text: data.text, note: data.notice });
    } else {
      const { data, error: err } = await api.POST("/api/v1/ai/summarize", { body: { post_id: postId, language: lang === "hi" ? "hi" : "en" } });
      if (err || !data) setError(errorMessage(err)); else setResult({ text: data.summary, note: data.notice });
    }
    setBusy(false);
  };
  const btn = "rounded-full px-2.5 py-1 text-sm text-ink-3 hover:bg-surface-2 disabled:opacity-50";
  return (
    <>
      <button type="button" aria-expanded={open} aria-label="Translate or summarize" onClick={() => setOpen((o) => !o)} className={btn}><Languages aria-hidden className="inline h-4 w-4" /></button>
      {open && (
        <div role="region" aria-label="AI tools" className="mt-2 w-full space-y-2 rounded-xl border border-border bg-surface-2 p-3 text-sm">
          <div className="flex flex-wrap items-center gap-2">
            <label className="sr-only" htmlFor={`ai-lang-${postId}`}>Language</label>
            <select id={`ai-lang-${postId}`} value={lang} onChange={(e) => setLang(e.target.value)} className="rounded-full border border-border bg-surface px-2.5 py-1">
              {Object.entries(cfg.data.languages).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
            <button type="button" disabled={busy} className={btn} onClick={() => void run("translate")}>Translate</button>
            <button type="button" disabled={busy} className={btn} onClick={() => void run("summarize")}>Summarize (English or Hindi)</button>
          </div>
          {busy && <p role="status" className="text-ink-2">Working…</p>}
          {error && <p role="alert" className="text-danger">{error}</p>}
          {result && (<><p className="whitespace-pre-wrap text-ink">{result.text}</p><AiNote>{result.note}</AiNote></>)}
        </div>
      )}
    </>
  );
}
