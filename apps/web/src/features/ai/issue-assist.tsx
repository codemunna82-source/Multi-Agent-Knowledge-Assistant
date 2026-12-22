"use client";

import { Sparkles } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { api, errorMessage, type Schemas } from "@/lib/api";
import { categoryLabel } from "@/lib/issues";
import { AiNote } from "./ai-note";
import { useAiConfig } from "./hooks";

type Out = Schemas["AssistOut"];

/** Suggestions only. Nothing is filled in until the person presses "Use". */
export function IssueAssist({ text, onUseCategory, onUseTitle, onUseTag }: { text: string; onUseCategory: (c: Out["category"]) => void; onUseTitle: (t: string) => void; onUseTag: (tag: string) => void }) {
  const cfg = useAiConfig();
  const [out, setOut] = useState<Out | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  if (!cfg.data?.enabled) return null;
  const run = async () => {
    setBusy(true);
    setError(null);
    const { data, error: err } = await api.POST("/api/v1/ai/issue-assist", { body: { text: text.trim() } });
    setBusy(false);
    if (err || !data) return setError(errorMessage(err));
    setOut(data);
  };
  return (
    <div className="space-y-2 rounded-xl border border-border bg-surface-2 p-3 text-sm">
      <Button variant="secondary" size="sm" disabled={busy || text.trim().length < 5} onClick={() => void run()}>
        <Sparkles aria-hidden className="h-4 w-4" />{busy ? "Thinking…" : "Suggest a title, category and hashtags"}
      </Button>
      {error && <p role="alert" className="text-danger">{error}</p>}
      {out && (
        <div className="space-y-2" aria-label="AI suggestions">
          <ul className="space-y-1.5">
            <li className="flex flex-wrap items-center gap-2"><span className="text-ink-3">Title:</span><span className="font-medium text-ink">{out.title}</span><Button variant="ghost" size="sm" onClick={() => onUseTitle(out.title)}>Use title</Button></li>
            <li className="flex flex-wrap items-center gap-2"><span className="text-ink-3">Category:</span><span className="font-medium text-ink">{categoryLabel(out.category)}</span><Button variant="ghost" size="sm" onClick={() => onUseCategory(out.category)}>Use category</Button></li>
            {out.hashtags.length > 0 && <li className="flex flex-wrap items-center gap-2"><span className="text-ink-3">Hashtags:</span>{out.hashtags.map((t) => <Button key={t} variant="ghost" size="sm" onClick={() => onUseTag(t)}>#{t}</Button>)}</li>}
          </ul>
          <p className="text-ink-2"><strong>Who usually handles this:</strong> {out.authority_hint}</p>
          <AiNote>{out.notice} You choose what to keep.</AiNote>
        </div>
      )}
    </div>
  );
}
