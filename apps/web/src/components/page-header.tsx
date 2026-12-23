export function PageHeader({ title, subtitle }: { title: string; subtitle?: string }) {
  return (
    <header className="sticky top-0 z-10 border-b border-border bg-surface/90 px-4 py-3 backdrop-blur">
      <h1 className="flex items-center gap-2 text-xl font-extrabold text-brand"><span aria-hidden className="h-5 w-1.5 rounded-full bg-accent" />{title}</h1>
      {subtitle && <p className="text-sm text-ink-2">{subtitle}</p>}
    </header>
  );
}
