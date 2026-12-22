export function AiNote({ children }: { children: React.ReactNode }) {
  return (
    <p className="flex items-start gap-2 text-xs text-ink-3">
      <span className="shrink-0 rounded bg-surface-2 px-1.5 py-0.5 font-bold text-ink-2">AI</span>
      <span>{children}</span>
    </p>
  );
}
