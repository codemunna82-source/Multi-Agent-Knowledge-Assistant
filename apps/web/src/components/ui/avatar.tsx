import { cn } from "@/lib/cn";

const initials = (name: string) =>
  name
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((p) => Array.from(p)[0]?.toUpperCase() ?? "")
    .join("");

export function Avatar({ name, src, size = 40, className }: { name: string; src?: string | null; size?: number; className?: string }) {
  const style = { width: size, height: size, fontSize: size * 0.4 };
  if (src) {
    // eslint-disable-next-line @next/next/no-img-element
    return <img src={src} alt="" style={style} className={cn("rounded-full object-cover", className)} />;
  }
  return (
    <span aria-hidden style={style} className={cn("inline-flex items-center justify-center rounded-full bg-brand-soft font-bold text-brand", className)}>
      {initials(name)}
    </span>
  );
}
