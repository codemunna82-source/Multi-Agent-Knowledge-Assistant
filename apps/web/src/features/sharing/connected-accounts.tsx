"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useSearchParams } from "next/navigation";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { api, errorMessage } from "@/lib/api";

const NOTE: Record<string, string> = {
  connected: "X account connected.",
  cancelled: "You cancelled the sign-in. Nothing was connected.",
  failed: "Could not connect. Please try again.",
  choose_page: "Choose which Facebook Page to post to.",
};
const LABEL: Record<string, string> = { x: "X", facebook: "Facebook Page", instagram: "Instagram" };

function PageChooser({ onDone }: { onDone: () => void }) {
  const [withIg, setWithIg] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const pages = useQuery({ queryKey: ["share", "meta-pages"], queryFn: async () => (await api.GET("/api/v1/share/meta/pages")).data ?? [] });
  const pick = async (id: string, hasIg: boolean) => {
    setError(null);
    const { error: err } = await api.POST("/api/v1/share/meta/pages", { body: { page_id: id, with_instagram: hasIg && withIg } });
    if (err) return setError(errorMessage(err));
    onDone();
  };
  if (pages.isPending) return <p role="status">Loading your Pages…</p>;
  if (!pages.data?.length) return <p role="status" className="text-ink-2">No Pages found. Only Pages you manage can be connected, and Facebook does not allow posting to personal profiles.</p>;
  return (
    <div className="space-y-2 rounded-lg bg-surface-2 p-3">
      <label className="flex items-center gap-2"><input type="checkbox" checked={withIg} onChange={(e) => setWithIg(e.target.checked)} /> Also connect the Instagram account linked to the Page (photos only)</label>
      <ul className="space-y-1">
        {pages.data.map((p) => (
          <li key={p.id} className="flex items-center gap-2">
            <span className="flex-1">{p.name}{p.instagram_username ? <span className="text-ink-3"> · Instagram @{p.instagram_username}</span> : null}</span>
            <Button size="sm" variant="secondary" onClick={() => void pick(p.id, Boolean(p.instagram_username))}>Use this Page</Button>
          </li>
        ))}
      </ul>
      {error && <p role="alert" className="text-danger">{error}</p>}
    </div>
  );
}

export function ConnectedAccounts() {
  const qc = useQueryClient();
  const flash = useSearchParams().get("share");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [choosing, setChoosing] = useState(flash === "choose_page");
  const cfg = useQuery({ queryKey: ["share", "config"], queryFn: async () => (await api.GET("/api/v1/share/config")).data ?? null });
  const accts = useQuery({ queryKey: ["share", "accounts"], queryFn: async () => (await api.GET("/api/v1/share/accounts")).data ?? [] });

  const connect = async (which: "x" | "meta") => {
    setBusy(true);
    setError(null);
    const { data, error: err } = which === "x" ? await api.POST("/api/v1/share/connect/x") : await api.POST("/api/v1/share/connect/meta");
    if (err || !data) { setBusy(false); return setError(errorMessage(err)); }
    window.location.assign(data.authorize_url);
  };
  const disconnect = async (id: string) => {
    setBusy(true);
    const { error: err } = await api.DELETE("/api/v1/share/accounts/{account_id}", { params: { path: { account_id: id } } });
    setBusy(false);
    if (err) return setError(errorMessage(err));
    await qc.invalidateQueries({ queryKey: ["share", "accounts"] });
  };

  const platforms = cfg.data?.platforms;
  const connected = accts.data ?? [];
  const hasX = connected.some((a) => a.platform === "x");
  const hasMeta = connected.some((a) => a.platform === "facebook" || a.platform === "instagram");
  return (
    <section aria-label="Sharing" className="space-y-2 border-t border-border p-4 text-sm">
      <h2 className="font-bold text-ink">Sharing</h2>
      {flash && NOTE[flash] && <p role="status" className="text-ink-2">{NOTE[flash]}</p>}
      <p className="text-ink-2">{cfg.data?.note ?? "Nothing is posted for you without a preview and your confirmation."}</p>
      {connected.map((a) => (
        <div key={a.id} className="flex flex-wrap items-center gap-3">
          <span>{LABEL[a.platform] ?? a.platform}: <strong>{a.platform === "x" ? "@" : ""}{a.handle}</strong></span>
          <Button variant="secondary" size="sm" disabled={busy} onClick={() => void disconnect(a.id)}>Disconnect</Button>
        </div>
      ))}
      <div className="flex flex-wrap gap-2">
        {platforms?.x === "api" && !hasX && <Button variant="secondary" size="sm" disabled={busy} onClick={() => void connect("x")}>Connect X to post from here</Button>}
        {platforms?.facebook === "api" && !hasMeta && <Button variant="secondary" size="sm" disabled={busy} onClick={() => void connect("meta")}>Connect a Facebook Page (and Instagram)</Button>}
      </div>
      {choosing && <PageChooser onDone={() => { setChoosing(false); void qc.invalidateQueries({ queryKey: ["share", "accounts"] }); }} />}
      {error && <p role="alert" className="text-danger">{error}</p>}
    </section>
  );
}
