"use client";

import { useQueryClient } from "@tanstack/react-query";
import { ImagePlus, MapPin, X } from "lucide-react";
import Link from "next/link";
import { useRef, useState } from "react";
import { Avatar } from "@/components/ui/avatar";
import { Button, buttonClasses } from "@/components/ui/button";
import { useMe } from "@/features/auth/use-session";
import { api, errorMessage } from "@/lib/api";
import { mediaUrl } from "@/lib/media-url";
import { uploadImage, type Uploaded } from "@/lib/upload";
import { CLAIM_CHOICES, MAX_IMAGES, POST_MAX, canSubmit, charCount } from "./composer-rules";

export function Composer({ onPosted, initialBody = "" }: { onPosted?: () => void; initialBody?: string }) {
  const me = useMe();
  const qc = useQueryClient();
  const fileRef = useRef<HTMLInputElement>(null);
  const [body, setBody] = useState(initialBody);
  const [claim, setClaim] = useState<(typeof CLAIM_CHOICES)[number]["value"]>("opinion");
  const [visibility, setVisibility] = useState<"public" | "private">("public");
  const [images, setImages] = useState<Uploaded[]>([]);
  const [uploading, setUploading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [warned, setWarned] = useState<string | null>(null); // text we already warned about

  if (me.isLoading) return <p role="status" className="p-4 text-sm text-ink-2">Loading…</p>;
  const profile = me.data?.profile;
  if (!profile) {
    return (
      <div className="p-4 text-sm text-ink-2">
        Choose a username before you post.
        <Link href="/onboarding" className={buttonClasses("primary", "sm", "ml-3")}>Set up profile</Link>
      </div>
    );
  }
  const where = me.data?.location_path?.at(-1);
  const n = charCount(body);

  const pick = async (files: FileList | null) => {
    if (!files?.length) return;
    setError(null);
    setUploading(true);
    try {
      for (const file of Array.from(files).slice(0, MAX_IMAGES - images.length)) {
        const up = await uploadImage(file);
        setImages((cur) => [...cur, up]);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "The upload failed.");
    } finally {
      setUploading(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  };

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!canSubmit(body, uploading, busy)) return;
    setBusy(true);
    setError(null);
    if (warned !== body) {
      // Advisory check: it can warn about phone or Aadhaar numbers, but it never blocks and a failure is ignored.
      const check = await api.POST("/api/v1/ai/check-text", { body: { text: body.trim().padEnd(5, " ") } }).catch(() => null);
      const flags = check?.data?.flags ?? [];
      if (flags.length > 0) {
        setWarned(body);
        setBusy(false);
        return setError(`${flags.map((f) => f.note).join(" ")} Press Post again to post it as it is.`);
      }
    }
    const { error: err } = await api.POST("/api/v1/posts", {
      body: { body: body.trim(), claim_type: claim, visibility, media_ids: images.map((i) => i.id) },
    });
    setBusy(false);
    if (err) return setError(errorMessage(err));
    setBody(initialBody);
    setImages([]);
    await qc.invalidateQueries({ queryKey: ["feed"] });
    onPosted?.();
  };

  return (
    <form onSubmit={submit} className="flex gap-3 border-b border-border p-4" aria-label="Write a post">
      <Avatar name={profile.display_name} src={mediaUrl(profile.avatar_url)} size={44} />
      <div className="min-w-0 flex-1 space-y-3">
        <label className="sr-only" htmlFor="post-body">What is happening in your area?</label>
        <textarea
          id="post-body"
          value={body}
          onChange={(e) => setBody(e.target.value)}
          rows={3}
          placeholder="What is happening in your area?"
          className="w-full resize-none rounded-xl border border-border bg-surface p-3 text-[15px] text-ink placeholder:text-ink-3 focus:outline-2 focus:outline-brand"
        />
        {images.length > 0 && (
          <ul className="flex flex-wrap gap-2" aria-label="Attached photos">
            {images.map((i) => (
              <li key={i.id} className="relative">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={mediaUrl(i.url) ?? ""} alt="Attached photo" className="h-20 w-20 rounded-lg object-cover" />
                <button type="button" aria-label="Remove photo" onClick={() => setImages((cur) => cur.filter((x) => x.id !== i.id))} className="absolute -right-1 -top-1 rounded-full bg-ink p-0.5 text-surface">
                  <X aria-hidden className="h-3 w-3" />
                </button>
              </li>
            ))}
          </ul>
        )}
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <span className="inline-flex items-center gap-1 rounded-full bg-surface-2 px-2.5 py-1 text-ink-2" title="Posts go to your area unless you change it in My Location">
            <MapPin aria-hidden className="h-3.5 w-3.5" />
            {where ? where.name_en : "No area set"}
          </span>
          <label className="sr-only" htmlFor="post-claim">Post type</label>
          <select id="post-claim" value={claim} onChange={(e) => setClaim(e.target.value as typeof claim)} className="rounded-full border border-border bg-surface px-2.5 py-1 text-ink-2">
            {CLAIM_CHOICES.map((c) => <option key={c.value} value={c.value} title={c.hint}>{c.label}</option>)}
          </select>
          <label className="sr-only" htmlFor="post-visibility">Who can see this</label>
          <select id="post-visibility" value={visibility} onChange={(e) => setVisibility(e.target.value as typeof visibility)} className="rounded-full border border-border bg-surface px-2.5 py-1 text-ink-2">
            <option value="public">Public</option>
            <option value="private">Only me</option>
          </select>
          <input ref={fileRef} type="file" accept="image/jpeg,image/png,image/webp" multiple hidden onChange={(e) => void pick(e.target.files)} aria-label="Choose photos" />
          <Button variant="ghost" size="sm" disabled={uploading || images.length >= MAX_IMAGES} onClick={() => fileRef.current?.click()}>
            <ImagePlus aria-hidden className="h-4 w-4" />{uploading ? "Uploading…" : "Photo"}
          </Button>
          <span className={`ml-auto tabular-nums ${n > POST_MAX ? "text-danger" : "text-ink-3"}`} aria-live="polite">{n}/{POST_MAX}</span>
          <Button type="submit" variant="voice" disabled={!canSubmit(body, uploading, busy)}>{busy ? "Posting…" : "Post"}</Button>
        </div>
        {error && <p role="alert" className="text-sm text-danger">{error}</p>}
      </div>
    </form>
  );
}
