"use client";

import { Monitor, Moon, Sun } from "lucide-react";
import { useEffect } from "react";
import { cn } from "@/lib/cn";
import { useUi, type Theme } from "@/stores/ui";

const OPTIONS: { value: Theme; label: string; Icon: typeof Sun }[] = [
  { value: "light", label: "Light theme", Icon: Sun },
  { value: "system", label: "Match system theme", Icon: Monitor },
  { value: "dark", label: "Dark theme", Icon: Moon },
];

export function ThemeToggle() {
  const { theme, setTheme, hydrate } = useUi();
  useEffect(hydrate, [hydrate]);
  return (
    <div role="radiogroup" aria-label="Theme" className="inline-flex rounded-full border border-border bg-surface-2 p-0.5">
      {OPTIONS.map(({ value, label, Icon }) => (
        <button
          key={value}
          type="button"
          role="radio"
          aria-checked={theme === value}
          aria-label={label}
          onClick={() => setTheme(value)}
          className={cn("rounded-full p-1.5 transition", theme === value ? "bg-surface text-ink shadow-sm" : "text-ink-3 hover:text-ink")}
        >
          <Icon aria-hidden className="h-4 w-4" />
        </button>
      ))}
    </div>
  );
}
