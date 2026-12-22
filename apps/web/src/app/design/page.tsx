import type { Metadata } from "next";
import Link from "next/link";
import { ClaimBadge } from "@/components/feed/claim-badge";
import { ThemeToggle } from "@/components/layout/theme-toggle";
import { Avatar } from "@/components/ui/avatar";
import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";

export const metadata: Metadata = { title: "Design system", robots: { index: false } };

const SWATCHES = ["bg", "surface", "surface-2", "border", "ink", "ink-2", "ink-3", "brand", "brand-soft", "fact", "allegation", "opinion", "danger"];

export default function DesignPage() {
  return (
    <main className="mx-auto max-w-3xl space-y-6 px-4 py-8">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-extrabold">Design system</h1>
        <ThemeToggle />
      </div>
      <p className="text-ink-2">Tokens and components used across the app. Sample text below exists only to show styling.</p>

      <Card>
        <CardHeader title="Colour tokens" />
        <ul className="grid grid-cols-2 gap-3 p-4 sm:grid-cols-4">
          {SWATCHES.map((s) => (
            <li key={s} className="flex items-center gap-2 text-sm">
              <span className="h-8 w-8 rounded-lg border border-border" style={{ background: `var(--${s})` }} />
              {s}
            </li>
          ))}
        </ul>
      </Card>

      <Card>
        <CardHeader title="Claim labels" />
        <div className="space-y-2 p-4">
          <p className="text-sm text-ink-2">Every post and issue carries one. Icon and text always accompany colour.</p>
          <div className="flex flex-wrap gap-2">
            <ClaimBadge type="verified_fact" />
            <ClaimBadge type="user_allegation" />
            <ClaimBadge type="opinion" />
          </div>
        </div>
      </Card>

      <Card>
        <CardHeader title="Buttons" />
        <div className="flex flex-wrap gap-3 p-4">
          <Button>Primary</Button>
          <Button variant="secondary">Secondary</Button>
          <Button variant="ghost">Ghost</Button>
          <Button variant="danger">Danger</Button>
          <Button disabled>Disabled</Button>
        </div>
      </Card>

      <Card>
        <CardHeader title="Avatar" />
        <div className="flex items-center gap-3 p-4">
          <Avatar name="Asha Kumari" />
          <Avatar name="राम कुमार" size={56} />
        </div>
      </Card>
      <Link href="/" className="text-brand underline">Back to the app</Link>
    </main>
  );
}
