"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { api, errorMessage, type Schemas } from "@/lib/api";
import { LocationPicker } from "@/features/location/location-picker";
import { useMe } from "./use-session";

const inputCls = "h-11 w-full rounded-xl border border-border bg-surface px-3 text-ink";

export function OnboardingForm() {
  const me = useMe();
  const qc = useQueryClient();
  const router = useRouter();
  const [username, setUsername] = useState("");
  const [name, setName] = useState("");
  const [accepted, setAccepted] = useState(false);
  const [location, setLocation] = useState<Schemas["LocationOut"] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);

  if (me.isLoading) return <p role="status" className="text-sm text-ink-2">Loading…</p>;
  const notice = me.data?.notice_version_required ?? "";

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setFieldErrors({});
    setBusy(true);
    const created = me.data?.profile
      ? { error: undefined }
      : await api.POST("/api/v1/me/profile", { body: { username, display_name: name, accept_notice_version: notice } });
    if (created.error) {
      setBusy(false);
      const err = created.error as { field_errors?: Record<string, string> };
      setFieldErrors(err.field_errors ?? {});
      return setError(errorMessage(created.error));
    }
    if (location) {
      const { error: locErr } = await api.PUT("/api/v1/me/location", { body: { location_id: location.id } });
      if (locErr) {
        setBusy(false);
        return setError(errorMessage(locErr));
      }
    }
    await qc.invalidateQueries({ queryKey: ["me"] });
    router.replace("/my-location");
  };

  return (
    <form onSubmit={submit} className="space-y-5">
      {!me.data?.profile && (
        <>
          <div>
            <label htmlFor="name" className="mb-1 block text-sm font-semibold">Your name</label>
            <input id="name" value={name} onChange={(e) => setName(e.target.value)} className={inputCls} maxLength={100} required />
          </div>
          <div>
            <label htmlFor="username" className="mb-1 block text-sm font-semibold">Username</label>
            <input id="username" value={username} onChange={(e) => setUsername(e.target.value)} className={inputCls} maxLength={30} autoCapitalize="none" aria-describedby="username-help" required />
            <p id="username-help" className={`mt-1 text-xs ${fieldErrors.username ? "text-danger" : "text-ink-3"}`}>{fieldErrors.username ?? "3 to 30 letters, numbers or underscores. It is public."}</p>
          </div>
        </>
      )}
      <fieldset>
        <legend className="mb-2 text-sm font-semibold">Where do you live?</legend>
        <LocationPicker onSelect={(deepest) => setLocation(deepest)} />
        <p className="mt-2 text-xs text-ink-3">Choose as much detail as you are comfortable sharing. Your exact address is never needed.</p>
      </fieldset>
      {!me.data?.profile && (
        <label className="flex items-start gap-2 text-sm">
          <input type="checkbox" checked={accepted} onChange={(e) => setAccepted(e.target.checked)} className="mt-1 h-4 w-4" />
          <span>I have read how my data is used and agree to create an account. I can withdraw consent and delete my account at any time.</span>
        </label>
      )}
      {error && <p role="alert" className="text-sm text-danger">{error}</p>}
      <Button type="submit" size="lg" className="w-full" disabled={busy || (!me.data?.profile && (!accepted || username.length < 3 || !name.trim()))}>
        {busy ? "Saving…" : "Finish"}
      </Button>
    </form>
  );
}
