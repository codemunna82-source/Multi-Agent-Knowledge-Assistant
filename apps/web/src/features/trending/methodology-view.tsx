"use client";

import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { FACTOR_LABEL } from "./trending-view";

export function MethodologyView() {
  const q = useQuery({ queryKey: ["trending", "methodology"], queryFn: async () => (await api.GET("/api/v1/trending/methodology")).data ?? null });
  if (q.isPending) return <p role="status" className="p-6 text-sm text-ink-2">Loading…</p>;
  if (!q.data) return <p role="alert" className="p-6 text-sm text-danger">Could not load the rules.</p>;
  const m = q.data;
  return (
    <div className="space-y-5 p-4 text-[15px] text-ink-2">
      <p>{m.summary}</p>
      <p className="text-sm text-ink-3">Version {m.formula_version}. Lists are refreshed about every 15 minutes. An item needs at least {m.min_participants} different people (accounts older than 3 days).</p>
      <section aria-label="Factors">
        <h2 className="mb-2 text-base font-bold text-ink">What counts</h2>
        <dl className="space-y-3">{m.factors.map((f) => <div key={f.name}><dt className="font-semibold text-ink">{FACTOR_LABEL[f.name] ?? f.name}</dt><dd>{f.text}</dd></div>)}</dl>
      </section>
      <section aria-label="Never used">
        <h2 className="mb-2 text-base font-bold text-ink">What never counts</h2>
        <ul className="list-disc pl-5">{m.not_used.map((n) => <li key={n}>{n}</li>)}</ul>
      </section>
      <section aria-label="Numbers">
        <h2 className="mb-2 text-base font-bold text-ink">The numbers</h2>
        <dl className="grid grid-cols-2 gap-x-6 gap-y-1 text-sm">{Object.entries(m.constants).map(([k, v]) => <div key={k} className="flex justify-between"><dt>{k.replaceAll("_", " ")}</dt><dd className="tabular-nums text-ink">{v}</dd></div>)}</dl>
      </section>
      <p className="text-sm text-ink-3">No formula stops a determined group with many long-lived phone numbers. Flagged items are reviewed by people.</p>
    </div>
  );
}
