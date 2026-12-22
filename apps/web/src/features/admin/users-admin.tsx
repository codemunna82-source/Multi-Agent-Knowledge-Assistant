"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { useMe } from "@/features/auth/use-session";
import { api, errorMessage } from "@/lib/api";

const STAFF_ROLES = new Set(["content_moderator", "district_moderator", "state_admin", "support_admin", "super_admin"]);

/** Data requests made on someone's behalf (DPDP). The reason is recorded in the audit log with who asked and how they were identified. */
function DataRequest({ id, username, role, canErase }: { id: string; username: string | null; role: string; canErase: boolean }) {
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState("");
  const [confirm, setConfirm] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const ok = reason.trim().length >= 10;
  const exportData = async () => {
    setErr(null);
    const { data, error } = await api.POST("/api/v1/admin/users/{user_id}/export", { params: { path: { user_id: id } }, body: { reason: reason.trim() }, parseAs: "blob" });
    if (error || !data) return setErr(errorMessage(error));
    const url = URL.createObjectURL(data as Blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `nagrik-${username ?? "user"}-data.json`;
    a.click();
    URL.revokeObjectURL(url);
    setMsg("Export downloaded and logged.");
  };
  const erase = async () => {
    setErr(null);
    const { error } = await api.POST("/api/v1/admin/users/{user_id}/erase", { params: { path: { user_id: id } }, body: { reason: reason.trim(), confirm: "ERASE" } });
    if (error) return setErr(errorMessage(error));
    setMsg("Account erased and logged.");
  };
  if (!open) return <button type="button" className="text-xs text-brand hover:underline" onClick={() => setOpen(true)}>Data request…</button>;
  return (
    <div className="mt-2 w-full space-y-2 rounded-lg bg-surface-2 p-3 text-xs">
      <label htmlFor={`dr-${id}`} className="block font-semibold text-ink">Who asked, how were they identified, ticket number</label>
      <input id={`dr-${id}`} value={reason} onChange={(e) => setReason(e.target.value)} maxLength={300} className="w-full rounded-lg border border-border bg-surface p-2" />
      <div className="flex flex-wrap items-center gap-2">
        <Button size="sm" variant="secondary" disabled={!ok} onClick={() => void exportData()}>Download their data</Button>
        {canErase && !STAFF_ROLES.has(role) && (
          <>
            <label className="sr-only" htmlFor={`dc-${id}`}>Type ERASE to confirm</label>
            <input id={`dc-${id}`} value={confirm} onChange={(e) => setConfirm(e.target.value)} placeholder="Type ERASE" className="w-28 rounded-lg border border-border bg-surface p-1.5" />
            <Button size="sm" disabled={!ok || confirm !== "ERASE"} onClick={() => void erase()}>Erase account</Button>
          </>
        )}
      </div>
      <p className="text-ink-3">Erasing cannot be undone. Posts, media and sign-in data are removed; moderation and audit records are kept.</p>
      {msg && <p role="status" className="text-ink">{msg}</p>}
      {err && <p role="alert" className="text-danger">{err}</p>}
    </div>
  );
}

export function UsersAdmin() {
  const role = useMe().data?.role ?? "";
  const qc = useQueryClient();
  const [q, setQ] = useState("");
  const [error, setError] = useState<string | null>(null);
  const list = useQuery({
    queryKey: ["admin", "users", q],
    queryFn: async () => { const r = await api.GET("/api/v1/admin/users", { params: { query: { q: q.trim() || undefined, limit: 25 } } }); if (r.error || !r.data) throw new Error(errorMessage(r.error)); return r.data.items; },
  });
  const setStatus = async (id: string, status: "active" | "suspended") => {
    setError(null);
    const { error: err } = await api.POST("/api/v1/admin/users/{user_id}/status", { params: { path: { user_id: id } }, body: { status, reason_code: "other" } });
    if (err) return setError(errorMessage(err));
    await qc.invalidateQueries({ queryKey: ["admin", "users"] });
  };
  return (
    <>
      <div className="border-b border-border p-3"><label className="sr-only" htmlFor="u-q">Search by username</label><input id="u-q" type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search by username" className="w-full rounded-full border border-border bg-surface px-3 py-1.5 text-sm" /><p className="mt-1 text-xs text-ink-3">Phone numbers are masked. Only support staff and admins see this page.</p></div>
      {error && <p role="alert" className="p-3 text-sm text-danger">{error}</p>}
      {list.isPending ? <p role="status" className="p-6 text-sm text-ink-2">Loading…</p> : list.isError ? <p role="alert" className="p-6 text-sm text-danger">{list.error.message}</p> : (
        <ul>{list.data.map((u) => (
          <li key={u.id} className="flex flex-wrap items-center gap-3 border-b border-border px-4 py-3 text-sm">
            <div className="min-w-0 flex-1"><p className="font-semibold text-ink">{u.display_name ?? "(no profile)"} <span className="font-normal text-ink-3">@{u.username ?? "—"}</span></p><p className="text-xs text-ink-3">{u.role.replace(/_/g, " ")} · {u.status} · {u.phone_masked}</p></div>
            {u.status === "active" ? <Button size="sm" variant="secondary" onClick={() => void setStatus(u.id, "suspended")}>Suspend</Button> : <Button size="sm" variant="secondary" onClick={() => void setStatus(u.id, "active")}>Reinstate</Button>}
            {(role === "support_admin" || role === "super_admin") && <DataRequest id={u.id} username={u.username ?? null} role={u.role} canErase={role === "super_admin"} />}
          </li>
        ))}</ul>
      )}
    </>
  );
}
