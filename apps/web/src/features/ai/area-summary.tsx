"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Card, CardHeader } from "@/components/ui/card";
import { api, errorMessage } from "@/lib/api";
import { categoryLabel, type Category } from "@/lib/issues";
import { AiNote } from "./ai-note";
import { useAiConfig } from "./hooks";

export function AreaSummary({ locationId }: { locationId: string }) {
  const cfg = useAiConfig();
  const [lang, setLang] = useState<"en" | "hi">("en");
  const q = useQuery({
    queryKey: ["ai", "area", locationId, lang],
    enabled: Boolean(cfg.data?.enabled),
    retry: false,
    queryFn: async () => {
      const res = await api.GET("/api/v1/ai/area-summary", { params: { query: { location_id: locationId, language: lang } } });
      if (res.error || !res.data) throw new Error(errorMessage(res.error));
      return res.data;
    },
  });
  if (!cfg.data?.enabled) return null;
  return (
    <Card>
      <CardHeader title="What people reported lately" action={<select aria-label="Summary language" value={lang} onChange={(e) => setLang(e.target.value as "en" | "hi")} className="rounded-full border border-border bg-surface px-2.5 py-1 text-sm"><option value="en">English</option><option value="hi">हिन्दी</option></select>} />
      <div className="space-y-2 p-4 text-sm">
        {q.isPending ? <p role="status" className="text-ink-2">Reading the latest reports…</p> : q.isError ? <p className="text-ink-2">{q.error.message}</p> : (
          <>
            <p className="text-ink">{q.data.summary}</p>
            <p className="text-ink-3">{q.data.basis} {Object.entries(q.data.by_category).map(([k, v]) => `${categoryLabel(k as Category)}: ${v}`).join(" · ")}</p>
            <AiNote>{q.data.notice}</AiNote>
          </>
        )}
      </div>
    </Card>
  );
}
