"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { EmptyState } from "@/components/ui/empty-state";
import { Button } from "@/components/ui/button";
import { useMe } from "@/features/auth/use-session";
import { LocationPicker } from "@/features/location/location-picker";
import { api, type Schemas } from "@/lib/api";
import { OfficeCard } from "./office-card";

const GROUPS: { level: Schemas["OfficeLevel"]; label: string }[] = [
  { level: "national", label: "National" },
  { level: "state", label: "State" },
  { level: "district", label: "District" },
  { level: "local", label: "Local" },
];

function ByLevel({ offices }: { offices: Schemas["OfficeOut"][] }) {
  if (offices.length === 0) return <EmptyState title="Nothing recorded for this area yet">The directory only lists offices with a published source. Missing entries are data we have not added yet, not a statement that no one holds the office.</EmptyState>;
  return (
    <div className="space-y-6 p-4">
      {GROUPS.map(({ level, label }) => {
        const list = offices.filter((o) => o.level === level);
        return list.length ? (
          <section key={level} aria-label={label}>
            <h2 className="mb-2 text-sm font-bold uppercase tracking-wide text-ink-3">{label}</h2>
            <div className="space-y-3">{list.map((o) => <OfficeCard key={o.id} office={o} />)}</div>
          </section>
        ) : null;
      })}
    </div>
  );
}

export function DirectoryView() {
  const me = useMe();
  const [picked, setPicked] = useState<Schemas["LocationOut"] | null>(null);
  const [lookup, setLookup] = useState(false);
  const [term, setTerm] = useState("");
  const home = me.data?.location ?? null;
  const area = picked ?? home;
  const search = term.trim().length >= 2;

  const dir = useQuery({
    queryKey: ["reps", "area", area?.id],
    enabled: Boolean(area) && !search,
    queryFn: async () => (await api.GET("/api/v1/representatives", { params: { query: { location_id: area!.id } } })).data ?? null,
  });
  const found = useQuery({
    queryKey: ["reps", "search", term.trim()],
    enabled: search,
    queryFn: async () => (await api.GET("/api/v1/representatives/search", { params: { query: { q: term.trim() } } })).data ?? [],
  });

  return (
    <>
      <div className="space-y-3 border-b border-border p-4">
        <label className="block text-sm font-medium text-ink">Search by name or office
          <input value={term} onChange={(e) => setTerm(e.target.value)} className="mt-1 w-full rounded-xl border border-border bg-surface p-2.5" placeholder="e.g. District Magistrate" />
        </label>
        {!search && (
          <div className="text-sm text-ink-2">
            {area ? <>Showing offices that cover <strong className="text-ink">{area.name_en}</strong>. </> : "Choose an area to see who represents it. "}
            <Button variant="ghost" size="sm" onClick={() => setLookup((v) => !v)}>{lookup ? "Close" : "Look up another area"}</Button>
            {lookup && <div className="mt-3"><LocationPicker onSelect={(d) => d && setPicked(d)} /></div>}
          </div>
        )}
      </div>
      {search ? (
        found.isPending ? <p role="status" className="p-4 text-sm text-ink-2">Searching…</p> : <ByLevel offices={found.data ?? []} />
      ) : !area ? (
        <EmptyState title="Pick an area">Set your area in My Location, or look one up above.</EmptyState>
      ) : dir.isPending ? (
        <p role="status" className="p-4 text-sm text-ink-2">Loading…</p>
      ) : (
        <>
          <p className="px-4 pt-3 text-xs text-ink-3">{dir.data?.note}</p>
          <ByLevel offices={dir.data?.offices ?? []} />
        </>
      )}
    </>
  );
}
