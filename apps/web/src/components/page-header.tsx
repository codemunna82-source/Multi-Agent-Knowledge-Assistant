export function PageHeader({ title, subtitle }: { title: string; subtitle?: string }) {
  return (
    <header className="sticky top-0 z-10 border-b border-border bg-surface/90 px-4 py-3 backdrop-blur">
      <h1 className="text-xl font-extrabold text-ink">{title}</h1>
      {subtitle && <p className="text-sm text-ink-2">{subtitle}</p>}
    </header>
  );
}
