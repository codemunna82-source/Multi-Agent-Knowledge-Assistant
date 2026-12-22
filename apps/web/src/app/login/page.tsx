import type { Metadata } from "next";
import Link from "next/link";
import { LoginForm } from "@/features/auth/login-form";

export const metadata: Metadata = { title: "Sign in" };

export default function LoginPage() {
  return (
    <main className="mx-auto flex min-h-dvh max-w-sm flex-col justify-center gap-6 px-4 py-10">
      <div>
        <Link href="/" className="mb-6 flex items-center gap-2 text-xl font-extrabold">
          <span aria-hidden className="grid h-8 w-8 place-items-center rounded-lg bg-brand text-brand-ink">न</span>Nagrik
        </Link>
        <h1 className="text-2xl font-extrabold">Sign in or create an account</h1>
        <p className="mt-1 text-sm text-ink-2">Use your mobile number. There is no password to remember.</p>
      </div>
      <LoginForm />
    </main>
  );
}
