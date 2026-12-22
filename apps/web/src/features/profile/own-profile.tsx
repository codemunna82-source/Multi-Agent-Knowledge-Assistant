"use client";

import { useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { Suspense, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { useMe } from "@/features/auth/use-session";
import { api, errorMessage } from "@/lib/api";
import { uploadImage } from "@/lib/upload";
import { PrivacyPanel } from "@/features/profile/privacy-panel";
import { ConnectedAccounts } from "@/features/sharing/connected-accounts";
import { ProfileView } from "./profile-view";

function EditProfile({ onDone }: { onDone: () => void }) {
  const me = useMe();
  const qc = useQueryClient();
  const p = me.data?.profile;
  const fileRef = useRef<HTMLInputElement>(null);
  const [name, setName] = useState(p?.display_name ?? "");
  const [bio, setBio] = useState(p?.bio ?? "");
  const [avatar, setAvatar] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const { error: err } = await api.PATCH("/api/v1/me/profile", { body: { display_name: name.trim(), bio: bio.trim() || null, ...(avatar ? { avatar_media_id: avatar } : {}) } });
    setBusy(false);
    if (err) return setError(errorMessage(err));
    await qc.invalidateQueries();
    onDone();
  };
  return (
    <form onSubmit={save} className="space-y-3 p-4">
      <label className="block text-sm font-medium text-ink">Display name
        <input value={name} onChange={(e) => setName(e.target.value)} maxLength={60} required className="mt-1 w-full rounded-xl border border-border bg-surface p-2.5" />
      </label>
      <label className="block text-sm font-medium text-ink">Bio
        <textarea value={bio} onChange={(e) => setBio(e.target.value)} maxLength={280} rows={3} className="mt-1 w-full rounded-xl border border-border bg-surface p-2.5" />
      </label>
      <input ref={fileRef} type="file" accept="image/jpeg,image/png,image/webp" hidden aria-label="Choose profile photo"
        onChange={async (e) => {
          const f = e.target.files?.[0];
          if (!f) return;
          try { setAvatar((await uploadImage(f)).id); setError(null); } catch (x) { setError(x instanceof Error ? x.message : "Upload failed."); }
        }} />
      <div className="flex flex-wrap items-center gap-2">
        <Button variant="secondary" onClick={() => fileRef.current?.click()}>{avatar ? "Photo ready" : "Change photo"}</Button>
        <Button type="submit" disabled={busy || !name.trim()}>{busy ? "Saving…" : "Save"}</Button>
        <Button variant="ghost" onClick={onDone}>Cancel</Button>
      </div>
      {error && <p role="alert" className="text-sm text-danger">{error}</p>}
    </form>
  );
}

export function OwnProfile() {
  const me = useMe();
  const [editing, setEditing] = useState(false);
  if (me.isLoading) return <p role="status" className="p-6 text-sm text-ink-2">Loading…</p>;
  const p = me.data?.profile;
  if (!p) return <p className="p-6 text-sm text-ink-2">Finish setting up your profile first.</p>;
  return (
    <>
      <Card className="m-4">
        <CardHeader title="Your profile" action={!editing && <span className="flex gap-1"><Link href="/saved" className="rounded-full px-3 py-1 text-sm text-ink-2 hover:bg-surface-2">Saved</Link><Button variant="ghost" size="sm" onClick={() => setEditing(true)}>Edit</Button></span>} />
        {editing && <EditProfile onDone={() => setEditing(false)} />}
        {!editing && <p className="p-4 pt-1 text-xs text-ink-3">Others see your name, bio, photo and district — never your phone number or exact location.</p>}
      </Card>
      <Suspense fallback={null}><ConnectedAccounts /></Suspense>
      <PrivacyPanel />
      <ProfileView username={p.username} />
    </>
  );
}
