"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { api, errorMessage } from "@/lib/api";
import { useAuth } from "@/stores/auth";

const inputCls = "h-12 w-full rounded-xl border border-border bg-surface px-3 text-lg text-ink tracking-wide";

export function LoginForm() {
  const [step, setStep] = useState<"phone" | "code">("phone");
  const [phone, setPhone] = useState("");
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const router = useRouter();
  const qc = useQueryClient();

  const requestCode = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setBusy(true);
    const { error: err } = await api.POST("/api/v1/auth/otp/request", { body: { phone } });
    setBusy(false);
    if (err) return setError(errorMessage(err));
    setStep("code");
  };

  const verify = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setBusy(true);
    const { data, error: err } = await api.POST("/api/v1/auth/otp/verify", { body: { phone, code } });
    setBusy(false);
    if (err || !data) return setError(errorMessage(err));
    useAuth.getState().setToken(data.access_token);
    await qc.invalidateQueries({ queryKey: ["me"] });
    router.replace(data.is_new_user ? "/onboarding" : "/my-location");
  };

  if (step === "phone") {
    return (
      <form onSubmit={requestCode} className="space-y-4" noValidate>
        <div>
          <label htmlFor="phone" className="mb-1 block text-sm font-semibold">Mobile number</label>
          <div className="flex gap-2">
            <span className="grid h-12 place-items-center rounded-xl border border-border bg-surface-2 px-3 text-ink-2">+91</span>
            <input id="phone" name="phone" inputMode="numeric" autoComplete="tel-national" value={phone} onChange={(e) => setPhone(e.target.value)} className={inputCls} placeholder="98765 43210" required />
          </div>
          <p className="mt-1 text-xs text-ink-3">We send a one-time code by SMS. Your number is never shown to other users.</p>
        </div>
        {error && <p role="alert" className="text-sm text-danger">{error}</p>}
        <Button type="submit" size="lg" className="w-full" disabled={busy || phone.replace(/\D/g, "").length < 10}>
          {busy ? "Sending…" : "Send code"}
        </Button>
      </form>
    );
  }
  return (
    <form onSubmit={verify} className="space-y-4" noValidate>
      <div>
        <label htmlFor="code" className="mb-1 block text-sm font-semibold">6-digit code</label>
        <input id="code" name="code" inputMode="numeric" autoComplete="one-time-code" maxLength={6} value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} className={inputCls} required />
        <p className="mt-1 text-xs text-ink-3">Sent to +91 {phone}. It expires in 5 minutes.</p>
      </div>
      {error && <p role="alert" className="text-sm text-danger">{error}</p>}
      <Button type="submit" size="lg" className="w-full" disabled={busy || code.length !== 6}>{busy ? "Checking…" : "Sign in"}</Button>
      <Button variant="ghost" size="sm" onClick={() => { setStep("phone"); setCode(""); setError(null); }}>Use a different number</Button>
    </form>
  );
}
