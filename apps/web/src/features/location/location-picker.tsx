"use client";

import { useQuery } from "@tanstack/react-query";
import { LocateFixed } from "lucide-react";
import { useCallback, useState } from "react";
import { Button } from "@/components/ui/button";
import { api, type Schemas } from "@/lib/api";

type Loc = Schemas["LocationOut"];

/** Each step is the list of children of the previous choice. States skip levels differently, so the label
 *  comes from the data (e.g. "Prakhand") rather than a fixed ladder. */
export function LocationPicker({ onSelect }: { onSelect: (deepest: Loc | null, path: Loc[]) => void }) {
  const [path, setPath] = useState<Loc[]>([]); // chosen locations, state first
  const [locating, setLocating] = useState(false);
  const [geoError, setGeoError] = useState<string | null>(null);

  const states = useQuery({
    queryKey: ["geo", "states"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/geo/states");
      if (error) throw error;
      return data;
    },
  });

  const choose = useCallback(
    (next: Loc[]) => {
      setPath(next);
      onSelect(next.at(-1) ?? null, next);
    },
    [onSelect],
  );

  const useMyLocation = () => {
    setGeoError(null);
    if (!("geolocation" in navigator)) return setGeoError("This browser cannot share your location. Choose it from the lists.");
    setLocating(true);
    navigator.geolocation.getCurrentPosition(
      async (pos) => {
        const { data } = await api.GET("/api/v1/geo/resolve", { params: { query: { lat: pos.coords.latitude, lng: pos.coords.longitude } } });
        setLocating(false);
        if (!data) return setGeoError("We could not match your position to an area. Choose it from the lists.");
        choose([...data.ancestors.filter((a) => a.level !== "country"), data]);
      },
      () => {
        setLocating(false);
        setGeoError("Location permission was not given. Choose it from the lists.");
      },
      { timeout: 10_000, maximumAge: 60_000 },
    );
  };

  return (
    <div className="space-y-3">
      <div>
        <Button variant="secondary" size="sm" onClick={useMyLocation} disabled={locating}>
          <LocateFixed aria-hidden className="h-4 w-4" />
          {locating ? "Finding your area…" : "Use my current location"}
        </Button>
        <p className="mt-1 text-xs text-ink-3">Your device position is used once to find your area. We do not store it.</p>
        {geoError && <p role="alert" className="mt-1 text-sm text-danger">{geoError}</p>}
      </div>

      <Step
        label="State"
        options={states.data ?? null}
        loading={states.isLoading}
        error={states.isError}
        value={path[0]?.id}
        onChange={(loc) => choose(loc ? [loc] : [])}
      />
      {path.map((chosen, i) => (
        <ChildStep key={chosen.id} parent={chosen} value={path[i + 1]?.id} onChange={(loc) => choose(loc ? [...path.slice(0, i + 1), loc] : path.slice(0, i + 1))} />
      ))}
    </div>
  );
}

function ChildStep({ parent, value, onChange }: { parent: Loc; value?: string; onChange: (l: Loc | null) => void }) {
  const q = useQuery({
    queryKey: ["geo", "children", parent.id],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/geo/{location_id}/children", { params: { path: { location_id: parent.id }, query: { limit: 500 } } });
      if (error) throw error;
      return data.items;
    },
  });
  if (q.isLoading) return <p className="text-sm text-ink-3">Loading…</p>;
  if (q.isError) return <Step label="Area" options={null} error loading={false} value={undefined} onChange={onChange} />;
  if (!q.data?.length) return null; // deepest level reached
  const first = q.data[0];
  const label = first.local_label ?? first.level.replace("_", " ").replace(/^./, (c) => c.toUpperCase());
  return <Step label={label} options={q.data} loading={false} error={false} value={value} onChange={onChange} />;
}

function Step({
  label, options, loading, error, value, onChange,
}: { label: string; options: Loc[] | null; loading: boolean; error: boolean; value?: string; onChange: (l: Loc | null) => void }) {
  const id = `loc-${label.toLowerCase().replace(/\W+/g, "-")}`;
  return (
    <div>
      <label htmlFor={id} className="mb-1 block text-sm font-semibold text-ink">{label}</label>
      <select
        id={id}
        disabled={loading || error || !options}
        value={value ?? ""}
        onChange={(e) => onChange(options?.find((o) => o.id === e.target.value) ?? null)}
        className="h-11 w-full rounded-xl border border-border bg-surface px-3 text-ink disabled:opacity-60"
      >
        <option value="">{loading ? "Loading…" : error ? "Could not load" : `Select ${label.toLowerCase()}`}</option>
        {options?.map((o) => (
          <option key={o.id} value={o.id}>{o.name_en}{o.name_hi && o.name_hi !== o.name_en ? ` (${o.name_hi})` : ""}</option>
        ))}
      </select>
      {error && <p role="alert" className="mt-1 text-sm text-danger">Could not load this list. Check your connection and try again.</p>}
    </div>
  );
}
