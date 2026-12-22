import type { Schemas } from "@/lib/api";

export function LocationBreadcrumb({ path }: { path: Schemas["LocationOut"][] }) {
  const shown = path.filter((p) => p.level !== "country");
  if (!shown.length) return null;
  return (
    <nav aria-label="Your location">
      <ol className="flex flex-wrap items-center gap-1 text-sm text-ink-2">
        {shown.map((p, i) => (
          <li key={p.id} className="flex items-center gap-1">
            {i > 0 && <span aria-hidden>›</span>}
            <span className={i === shown.length - 1 ? "font-semibold text-ink" : undefined}>{p.name_en}</span>
          </li>
        ))}
      </ol>
    </nav>
  );
}
