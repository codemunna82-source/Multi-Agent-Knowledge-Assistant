"use client";

import { useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import { Button, buttonClasses } from "@/components/ui/button";
import { api, errorMessage } from "@/lib/api";
import { useAuth } from "@/stores/auth";

type Kind = "user" | "location" | "office" | "issue" | "hashtag";

export function FollowButton({ kind, id, initial, label = "Follow" }: { kind: Kind; id: string; initial: boolean; label?: string }) {
  const signedIn = useAuth((s) => s.status === "authenticated");
  const qc = useQueryClient();
  const [on, setOn] = useState(initial);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  if (!signedIn) return <Link href="/login" className={buttonClasses("secondary", "sm")}>{label}</Link>;
  const toggle = async () => {
    setBusy(true);
    setError(null);
    const params = { params: { path: { kind, key: id } } };
    const { data, error: err } = on ? await api.DELETE("/api/v1/follows/{kind}/{key}", params) : await api.PUT("/api/v1/follows/{kind}/{key}", params);
    setBusy(false);
    if (err || !data) return setError(errorMessage(err));
    setOn(data.following);
    void qc.invalidateQueries({ queryKey: ["feed", "following"] });
    void qc.invalidateQueries({ queryKey: ["profile"] });
  };
  return (
    <span className="inline-flex items-center gap-2">
      <Button variant={on ? "secondary" : "primary"} size="sm" aria-pressed={on} disabled={busy} onClick={() => void toggle()}>{on ? "Following" : label}</Button>
      {error && <span role="alert" className="text-xs text-danger">{error}</span>}
    </span>
  );
}
