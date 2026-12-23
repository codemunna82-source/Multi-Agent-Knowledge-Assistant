import type { Metadata } from "next";
import { Megaphone } from "lucide-react";
import Link from "next/link";
import { LoginForm } from "@/features/auth/login-form";

export const metadata: Metadata = { title: "Sign in" };

export default function LoginPage() {
  return (
    <main className="min-h-dvh bg-bg">
      <div aria-hidden className="tricolor-bar" />
      <section className="voice-hero px-6 pb-10 pt-10">
        <div className="mx-auto max-w-sm">
          <Link href="/" className="mb-8 flex items-center gap-3 text-2xl font-extrabold">
            <span aria-hidden className="grid h-11 w-11 place-items-center rounded-2xl bg-accent text-accent-ink"><Megaphone className="h-6 w-6" /></span>
            Nagrik
          </Link>
          <p className="text-3xl font-extrabold leading-tight">आवाज़ उठाओ.<br />Raise your voice.</p>
          <p className="mt-3 text-sm text-white/80">Report local problems, reach your representatives, and be heard, together.</p>
        </div>
      </section>
      <div className="mx-auto flex max-w-sm flex-col gap-6 px-4 py-8">
        <div>
          <h1 className="text-2xl font-extrabold text-brand">Sign in or create an account</h1>
          <p className="mt-1 text-sm text-ink-2">Use your mobile number. There is no password to remember.</p>
        </div>
        <LoginForm />
        <p className="text-xs text-ink-3">An independent citizen platform. Not run by any government or party.</p>
      </div>
    </main>
  );
}
