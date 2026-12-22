"use client";

import { useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import { Button, buttonClasses } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { useMe } from "@/features/auth/use-session";
import { AreaSummary } from "@/features/ai/area-summary";
import { LocationFeed } from "@/features/feed/feeds";
import { api, errorMessage, type Schemas } from "@/lib/api";
import { LocationBreadcrumb } from "./breadcrumb";
import { LocationPicker } from "./location-picker";

export function MyLocationView() {
  const me = useMe();
  const qc = useQueryClient();
  const [picked, setPicked] = useState<Schemas["LocationOut"] | null>(null);
  const [editing, setEditing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (me.isLoading) return <p role="status" className="p-4 text-sm text-ink-2">Loading…</p>;
  if (!me.data?.profile) {
    return (
      <EmptyState title="Finish setting up your profile">
        Choose a username and your area to see what is happening near you.
        <Link href="/onboarding" className={buttonClasses("primary", "md", "mt-3")}>Continue</Link>
      </EmptyState>
    );
  }
  const save = async () => {
    if (!picked) return;
    setBusy(true);
    setError(null);
    const { error: err } = await api.PUT("/api/v1/me/location", { body: { location_id: picked.id } });
    setBusy(false);
    if (err) return setError(errorMessage(err));
    await qc.invalidateQueries({ queryKey: ["me"] });
    setEditing(false);
  };

  return (
    <div className="space-y-4 p-4">
      <Card>
        <CardHeader title="Your area" action={!editing && <Button variant="ghost" size="sm" onClick={() => setEditing(true)}>{me.data.location ? "Change" : "Set"}</Button>} />
        <div className="p-4">
          {editing ? (
            <div className="space-y-4">
              <LocationPicker onSelect={(deepest) => setPicked(deepest)} />
              {error && <p role="alert" className="text-sm text-danger">{error}</p>}
              <div className="flex gap-2">
                <Button onClick={save} disabled={!picked || busy}>{busy ? "Saving…" : "Save"}</Button>
                <Button variant="ghost" onClick={() => setEditing(false)}>Cancel</Button>
              </div>
            </div>
          ) : me.data.location ? (
            <LocationBreadcrumb path={me.data.location_path} />
          ) : (
            <p className="text-sm text-ink-2">You have not chosen an area yet.</p>
          )}
        </div>
      </Card>
      {me.data.location && <AreaSummary locationId={me.data.location.id} />}
      {me.data.location && (
        <Card>
          <CardHeader title={`Posts in ${me.data.location.name_en}`} />
          <LocationFeed locationId={me.data.location.id} />
        </Card>
      )}
    </div>
  );
}
