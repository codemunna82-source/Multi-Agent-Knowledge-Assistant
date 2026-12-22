"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { useMe } from "@/features/auth/use-session";
import { LocationPicker } from "@/features/location/location-picker";
import { api, errorMessage, type Schemas } from "@/lib/api";

type Loc = Schemas["LocationOut"];
const input = "w-full rounded-lg border border-border bg-surface p-2 text-sm";
const label = "block text-xs font-semibold text-ink-2";

function Message({ ok, err }: { ok: string | null; err: string | null }) {
  return (
    <>
      {ok && <p role="status" className="text-sm text-ink">{ok}</p>}
      {err && <p role="alert" className="text-sm text-danger">{err}</p>}
    </>
  );
}

function AddHolder({ officeId, onDone }: { officeId: string; onDone: () => void }) {
  const [f, setF] = useState({ full_name: "", party: "", term_start: "", source_url: "" });
  const [err, setErr] = useState<string | null>(null);
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null);
    const { error } = await api.POST("/api/v1/admin/directory/offices/{office_id}/holders", {
      params: { path: { office_id: officeId } },
      body: { full_name: f.full_name.trim(), party: f.party.trim() || null, term_start: f.term_start, source_url: f.source_url.trim() },
    });
    if (error) return setErr(errorMessage(error));
    setF({ full_name: "", party: "", term_start: "", source_url: "" });
    onDone();
  };
  return (
    <form onSubmit={submit} aria-label="Add a person" className="grid gap-2 rounded-lg bg-surface-2 p-3 sm:grid-cols-2">
      <div><label className={label} htmlFor={`hn-${officeId}`}>Full name</label><input id={`hn-${officeId}`} required className={input} value={f.full_name} onChange={(e) => setF({ ...f, full_name: e.target.value })} /></div>
      <div><label className={label} htmlFor={`hp-${officeId}`}>Party (if any)</label><input id={`hp-${officeId}`} className={input} value={f.party} onChange={(e) => setF({ ...f, party: e.target.value })} /></div>
      <div><label className={label} htmlFor={`hs-${officeId}`}>Term starts</label><input id={`hs-${officeId}`} type="date" required className={input} value={f.term_start} onChange={(e) => setF({ ...f, term_start: e.target.value })} /></div>
      <div><label className={label} htmlFor={`hu-${officeId}`}>Source page (where this was published)</label><input id={`hu-${officeId}`} type="url" required placeholder="https://" className={input} value={f.source_url} onChange={(e) => setF({ ...f, source_url: e.target.value })} /></div>
      <div className="sm:col-span-2"><Button type="submit" size="sm">Add person (unverified)</Button> <Message ok={null} err={err} /></div>
    </form>
  );
}

function Holder({ h, onDone }: { h: Schemas["HolderOut"]; onDone: () => void }) {
  const [editing, setEditing] = useState(false);
  const [party, setParty] = useState(h.party ?? "");
  const [source, setSource] = useState(h.source_url);
  const [end, setEnd] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const run = async (p: Promise<{ error?: unknown }>) => {
    setErr(null);
    const { error } = await p;
    if (error) return setErr(errorMessage(error));
    setEditing(false);
    onDone();
  };
  return (
    <li className="space-y-1 border-b border-border py-2 text-sm">
      <p className="font-semibold text-ink">{h.full_name} <span className="font-normal text-ink-3">{h.party ?? "no party listed"} · since {h.term_start}{h.term_end ? ` until ${h.term_end}` : ""}</span></p>
      <p className="text-xs text-ink-3">{h.verified ? "Verified against the source" : "Not verified yet"} · <a href={h.source_url} className="text-brand hover:underline" rel="noreferrer noopener" target="_blank">source</a></p>
      <div className="flex flex-wrap gap-2">
        {!h.verified && <Button size="sm" variant="secondary" onClick={() => void run(api.POST("/api/v1/representatives/holders/{holder_id}/verify", { params: { path: { holder_id: h.id } } }))}>Mark verified</Button>}
        <Button size="sm" variant="secondary" onClick={() => setEditing((v) => !v)}>Edit</Button>
        {h.is_current && (
          <>
            <label className="sr-only" htmlFor={`te-${h.id}`}>Term ended on</label>
            <input id={`te-${h.id}`} type="date" value={end} onChange={(e) => setEnd(e.target.value)} className="rounded-lg border border-border bg-surface px-2 py-1 text-xs" />
            <Button size="sm" variant="secondary" disabled={!end} onClick={() => void run(api.POST("/api/v1/admin/directory/holders/{holder_id}/end-term", { params: { path: { holder_id: h.id } }, body: { term_end: end } }))}>End term</Button>
          </>
        )}
        <Button size="sm" variant="ghost" onClick={() => { if (window.confirm("Delete this row? Use End term for a real change of office holder.")) void run(api.DELETE("/api/v1/admin/directory/holders/{holder_id}", { params: { path: { holder_id: h.id } } })); }}>Delete (entered by mistake)</Button>
      </div>
      {editing && (
        <div className="grid gap-2 rounded-lg bg-surface-2 p-3 sm:grid-cols-2">
          <div><label className={label} htmlFor={`ep-${h.id}`}>Party</label><input id={`ep-${h.id}`} className={input} value={party} onChange={(e) => setParty(e.target.value)} /></div>
          <div><label className={label} htmlFor={`es-${h.id}`}>Source page</label><input id={`es-${h.id}`} type="url" className={input} value={source} onChange={(e) => setSource(e.target.value)} /></div>
          <p className="text-xs text-ink-3 sm:col-span-2">Saving clears “verified”: someone must check the changed facts against the source again.</p>
          <div className="sm:col-span-2"><Button size="sm" onClick={() => void run(api.PATCH("/api/v1/admin/directory/holders/{holder_id}", { params: { path: { holder_id: h.id } }, body: { party: party.trim() || null, source_url: source.trim() } }))}>Save</Button></div>
        </div>
      )}
      <Message ok={null} err={err} />
    </li>
  );
}

function OfficeEditor({ id }: { id: string }) {
  const qc = useQueryClient();
  const q = useQuery({
    queryKey: ["admin", "office", id],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/representatives/{office_id}", { params: { path: { office_id: id } } });
      if (error || !data) throw new Error(errorMessage(error));
      return data;
    },
  });
  const refresh = () => void qc.invalidateQueries({ queryKey: ["admin", "office", id] });
  if (q.isPending) return <p role="status" className="p-3 text-sm text-ink-2">Loading…</p>;
  if (q.isError) return <p role="alert" className="p-3 text-sm text-danger">{q.error.message}</p>;
  const o = q.data;
  return (
    <section aria-label={o.title} className="space-y-3 p-4">
      <h2 className="text-base font-bold text-ink">{o.title} <span className="text-sm font-normal text-ink-3">{o.area ?? o.constituency ?? ""}</span></h2>
      <h3 className="text-xs font-semibold uppercase tracking-wide text-ink-3">Current</h3>
      <ul>{o.holders.length === 0 ? <li className="text-sm text-ink-3">No one listed.</li> : o.holders.map((h) => <Holder key={h.id} h={h} onDone={refresh} />)}</ul>
      <h3 className="text-xs font-semibold uppercase tracking-wide text-ink-3">Past</h3>
      <ul>{o.past_holders.length === 0 ? <li className="text-sm text-ink-3">None.</li> : o.past_holders.map((h) => <Holder key={h.id} h={h} onDone={refresh} />)}</ul>
      <AddHolder officeId={id} onDone={refresh} />
    </section>
  );
}

function NewOffice({ onCreated }: { onCreated: (id: string) => void }) {
  const [title, setTitle] = useState("");
  const [kind, setKind] = useState<"elected" | "appointed">("elected");
  const [level, setLevel] = useState<"national" | "state" | "district" | "local">("local");
  const [place, setPlace] = useState<Loc | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const create = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!place) return setErr("Choose the place this office covers.");
    setErr(null);
    const { data, error } = await api.POST("/api/v1/admin/directory/offices", { body: { title: title.trim(), kind, level, location_id: place.id } });
    if (error || !data) return setErr(errorMessage(error));
    setTitle("");
    onCreated(data.id);
  };
  return (
    <form onSubmit={create} aria-label="New office" className="space-y-2 border-b border-border p-4">
      <h2 className="text-sm font-bold text-ink">Add an office</h2>
      <div className="grid gap-2 sm:grid-cols-3">
        <div className="sm:col-span-3"><label className={label} htmlFor="no-title">Title</label><input id="no-title" required className={input} value={title} onChange={(e) => setTitle(e.target.value)} placeholder="e.g. Block Development Officer, Markacho" /></div>
        <div><label className={label} htmlFor="no-kind">How filled</label><select id="no-kind" className={input} value={kind} onChange={(e) => setKind(e.target.value as typeof kind)}><option value="elected">Elected</option><option value="appointed">Appointed</option></select></div>
        <div><label className={label} htmlFor="no-level">Level</label><select id="no-level" className={input} value={level} onChange={(e) => setLevel(e.target.value as typeof level)}><option value="national">National</option><option value="state">State</option><option value="district">District</option><option value="local">Local</option></select></div>
      </div>
      <p className={label}>Place it covers {place ? `: ${place.name_en}` : ""}</p>
      <LocationPicker onSelect={(l) => setPlace(l)} />
      <Button type="submit" size="sm">Create office</Button> <Message ok={null} err={err} />
    </form>
  );
}

function PlaceEditor() {
  const [place, setPlace] = useState<Loc | null>(null);
  const [hi, setHi] = useState("");
  const [lab, setLab] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const pick = (l: Loc | null) => { setPlace(l); setHi(l?.name_hi ?? ""); setLab(l?.local_label ?? ""); setMsg(null); setErr(null); };
  const save = async (body: Schemas["PlacePatch"]) => {
    if (!place) return;
    setMsg(null); setErr(null);
    const { error } = await api.PATCH("/api/v1/admin/directory/places/{location_id}", { params: { path: { location_id: place.id } }, body });
    if (error) return setErr(errorMessage(error));
    setMsg("Saved.");
  };
  return (
    <section aria-label="Places" className="space-y-2 p-4">
      <h2 className="text-sm font-bold text-ink">Rename or switch off a place</h2>
      <p className="text-xs text-ink-3">Places cannot be moved or created here; bulk changes go through the importer so codes and paths stay consistent.</p>
      <LocationPicker onSelect={pick} />
      {place && (
        <div className="grid gap-2 rounded-lg bg-surface-2 p-3 sm:grid-cols-2">
          <p className="text-sm font-semibold text-ink sm:col-span-2">{place.name_en}</p>
          <div><label className={label} htmlFor="pl-hi">Name in Hindi</label><input id="pl-hi" className={input} value={hi} onChange={(e) => setHi(e.target.value)} /></div>
          <div><label className={label} htmlFor="pl-lab">Local label (e.g. Prakhand)</label><input id="pl-lab" className={input} value={lab} onChange={(e) => setLab(e.target.value)} /></div>
          <div className="flex gap-2 sm:col-span-2">
            <Button size="sm" onClick={() => void save({ name_hi: hi.trim() || null, local_label: lab.trim() || null })}>Save names</Button>
            <Button size="sm" variant="secondary" onClick={() => { if (window.confirm(`Switch off ${place.name_en}? People will no longer be able to choose it.`)) void save({ is_active: false }); }}>Switch off</Button>
          </div>
          <div className="sm:col-span-2"><Message ok={msg} err={err} /></div>
        </div>
      )}
    </section>
  );
}

export function DirectoryAdmin() {
  const role = useMe().data?.role;
  const [text, setText] = useState("");
  const [officeId, setOfficeId] = useState<string | null>(null);
  const results = useQuery({
    queryKey: ["admin", "office-search", text],
    enabled: text.trim().length >= 2,
    queryFn: async () => (await api.GET("/api/v1/representatives/search", { params: { query: { q: text.trim() } } })).data ?? [],
  });
  return (
    <>
      <NewOffice onCreated={setOfficeId} />
      <div className="border-b border-border p-4">
        <label className={label} htmlFor="do-q">Find an office or person</label>
        <input id="do-q" type="search" className={input} value={text} onChange={(e) => setText(e.target.value)} placeholder="Search by title or name" />
        <ul className="mt-2 space-y-1">{(results.data ?? []).map((o) => <li key={o.id}><button type="button" className="w-full rounded-lg px-2 py-1.5 text-left text-sm hover:bg-surface-2" onClick={() => setOfficeId(o.id)}>{o.title} <span className="text-ink-3">{o.area ?? o.constituency ?? ""}</span></button></li>)}</ul>
      </div>
      {officeId && <OfficeEditor id={officeId} />}
      {role === "super_admin" && <PlaceEditor />}
    </>
  );
}
