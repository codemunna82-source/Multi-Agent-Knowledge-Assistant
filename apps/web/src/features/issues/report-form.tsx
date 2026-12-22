"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ImagePlus, LocateFixed, X } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";
import { StatusBadge } from "@/components/feed/status-badge";
import { Button } from "@/components/ui/button";
import { useMe } from "@/features/auth/use-session";
import { api, errorMessage } from "@/lib/api";
import { CATEGORIES, ISSUE_CLAIMS, categoryLabel, validTitle, type Category } from "@/lib/issues";
import { IssueAssist } from "@/features/ai/issue-assist";
import { mediaUrl } from "@/lib/media-url";
import { uploadImage, type Uploaded } from "@/lib/upload";

const field = "mt-1 w-full rounded-xl border border-border bg-surface p-2.5 text-[15px]";

export function ReportForm() {
  const me = useMe();
  const qc = useQueryClient();
  const router = useRouter();
  const fileRef = useRef<HTMLInputElement>(null);
  const [title, setTitle] = useState("");
  const [category, setCategory] = useState<Category | "">("");
  const [body, setBody] = useState("");
  const [claim, setClaim] = useState<(typeof ISSUE_CLAIMS)[number]["value"]>("user_allegation");
  const [place, setPlace] = useState("");
  const [point, setPoint] = useState<{ lat: number; lng: number } | null>(null);
  const [share, setShare] = useState(false);
  const [images, setImages] = useState<Uploaded[]>([]);
  const [uploading, setUploading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const area = me.data?.location;
  const similar = useQuery({
    queryKey: ["similar", title.trim(), category, area?.id],
    enabled: Boolean(area) && validTitle(title),
    staleTime: 30_000,
    queryFn: async () => {
      const { data } = await api.GET("/api/v1/issues/similar", { params: { query: { title: title.trim(), location_id: area!.id, category: category || undefined } } });
      return data ?? [];
    },
  });

  if (me.isLoading) return <p role="status" className="p-4 text-sm text-ink-2">Loading…</p>;
  if (!me.data?.profile || !area) {
    return (
      <p className="p-4 text-sm text-ink-2">
        Set a username and your area first. <Link href={me.data?.profile ? "/my-location" : "/onboarding"} className="font-semibold text-brand underline">Continue</Link>
      </p>
    );
  }

  const locate = () => {
    if (!navigator.geolocation) return setError("This browser cannot share a location.");
    navigator.geolocation.getCurrentPosition(
      (p) => setPoint({ lat: Number(p.coords.latitude.toFixed(5)), lng: Number(p.coords.longitude.toFixed(5)) }),
      () => setError("We could not get your location. You can still describe the place in words."),
      { enableHighAccuracy: true, timeout: 10_000 },
    );
  };

  const onFiles = async (files: FileList | null) => {
    if (!files?.length) return;
    setUploading(true);
    setError(null);
    try {
      for (const f of Array.from(files).slice(0, 4 - images.length)) {
        const up = await uploadImage(f);
        setImages((cur) => [...cur, up]);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "The upload failed.");
    } finally {
      setUploading(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  };

  const ready = validTitle(title) && category !== "" && body.trim().length > 0 && !uploading && !busy;
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!ready) return;
    setBusy(true);
    setError(null);
    const { data, error: err } = await api.POST("/api/v1/issues", {
      body: {
        title: title.trim(), category: category as Category, body: body.trim(), claim_type: claim, location_id: area.id,
        locality_text: place.trim() || null,
        latitude: point?.lat ?? null, longitude: point?.lng ?? null, gps_public: Boolean(point) && share,
        media_ids: images.map((i) => i.id),
      },
    });
    setBusy(false);
    if (err || !data) return setError(errorMessage(err));
    await qc.invalidateQueries({ queryKey: ["feed"] });
    router.push(`/issues/${data.post.id}`);
  };

  return (
    <form onSubmit={submit} className="space-y-4 p-4" aria-label="Report an issue">
      <p className="text-sm text-ink-2">Reporting for <strong className="text-ink">{area.name_en}</strong>. Say what you saw or experienced. Name people only when you can back it up.</p>
      <label className="block text-sm font-medium text-ink">Title
        <input value={title} onChange={(e) => setTitle(e.target.value)} maxLength={200} className={field} placeholder="Short and specific, e.g. Handpump broken near the school" />
      </label>
      {similar.data && similar.data.length > 0 && (
        <div role="region" aria-label="Similar issues" className="rounded-xl border border-border bg-surface-2 p-3 text-sm">
          <p className="font-semibold text-ink">Already reported nearby? Check before you file a new one.</p>
          <ul className="mt-2 space-y-1.5">
            {similar.data.map((s) => (
              <li key={s.post_id} className="flex flex-wrap items-center gap-2">
                <Link href={`/issues/${s.post_id}`} className="font-medium text-brand hover:underline">{s.title}</Link>
                <StatusBadge status={s.status} />
                <span className="text-ink-3">{categoryLabel(s.category)}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
      <label className="block text-sm font-medium text-ink">Category
        <select value={category} onChange={(e) => setCategory(e.target.value as Category | "")} className={field}>
          <option value="">Choose a category</option>
          {CATEGORIES.map((c) => <option key={c.value} value={c.value}>{c.label}</option>)}
        </select>
      </label>
      <label className="block text-sm font-medium text-ink">What is happening?
        <textarea value={body} onChange={(e) => setBody(e.target.value)} rows={5} maxLength={3000} className={field} />
      </label>
      <IssueAssist text={body} onUseTitle={setTitle} onUseCategory={(c) => setCategory(c)} onUseTag={(t) => setBody((b) => (b.includes(`#${t}`) ? b : `${b.trimEnd()} #${t}`))} />
      <label className="block text-sm font-medium text-ink">This post is
        <select value={claim} onChange={(e) => setClaim(e.target.value as typeof claim)} className={field}>
          {ISSUE_CLAIMS.map((c) => <option key={c.value} value={c.value}>{c.label}</option>)}
        </select>
      </label>
      <label className="block text-sm font-medium text-ink">Where exactly? (optional)
        <input value={place} onChange={(e) => setPlace(e.target.value)} maxLength={160} className={field} placeholder="Near the water tank, ward 4" />
      </label>
      <div className="space-y-2 text-sm">
        <Button variant="secondary" size="sm" onClick={locate}><LocateFixed aria-hidden className="h-4 w-4" />{point ? "Point saved. Update it" : "Add my exact point"}</Button>
        {point && (
          <label className="flex items-start gap-2 text-ink-2">
            <input type="checkbox" checked={share} onChange={(e) => setShare(e.target.checked)} className="mt-1" />
            <span>Show this point publicly (rounded to about 100 m). Off by default: only you can see it.</span>
          </label>
        )}
      </div>
      <input ref={fileRef} type="file" accept="image/jpeg,image/png,image/webp" multiple hidden aria-label="Choose photos" onChange={(e) => void onFiles(e.target.files)} />
      {images.length > 0 && (
        <ul className="flex flex-wrap gap-2" aria-label="Attached photos">
          {images.map((i) => (
            <li key={i.id} className="relative">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={mediaUrl(i.url) ?? ""} alt="Attached photo" className="h-20 w-20 rounded-lg object-cover" />
              <button type="button" aria-label="Remove photo" onClick={() => setImages((c) => c.filter((x) => x.id !== i.id))} className="absolute -right-1 -top-1 rounded-full bg-ink p-0.5 text-surface"><X aria-hidden className="h-3 w-3" /></button>
            </li>
          ))}
        </ul>
      )}
      <div className="flex flex-wrap gap-2">
        <Button variant="secondary" disabled={uploading || images.length >= 4} onClick={() => fileRef.current?.click()}><ImagePlus aria-hidden className="h-4 w-4" />{uploading ? "Uploading…" : "Add photos"}</Button>
        <Button type="submit" disabled={!ready}>{busy ? "Submitting…" : "Report issue"}</Button>
      </div>
      {error && <p role="alert" className="text-sm text-danger">{error}</p>}
    </form>
  );
}
