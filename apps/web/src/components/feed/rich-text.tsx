import Link from "next/link";
import type { ReactNode } from "react";

const TOKEN = /(#[\p{L}\p{M}\p{N}_]+|@[A-Za-z0-9_]+)/gu;

/**
 * Renders post text as React text nodes, never as HTML, so markup typed by a user is shown literally.
 * Only @mentions the server confirmed as real users become links.
 */
export function RichText({ text, mentions = [] }: { text: string; mentions?: string[] }) {
  const known = new Set(mentions.map((m) => m.toLowerCase()));
  const out: ReactNode[] = [];
  text.split(TOKEN).forEach((part, i) => {
    if (part.startsWith("#") && part.length > 1) {
      out.push(<span key={i} className="font-medium text-brand">{part}</span>);
    } else if (part.startsWith("@") && known.has(part.slice(1).toLowerCase())) {
      out.push(<Link key={i} href={`/u/${part.slice(1)}`} className="font-medium text-brand hover:underline">{part}</Link>);
    } else {
      out.push(part);
    }
  });
  return <p className="whitespace-pre-wrap break-words text-[15px] leading-relaxed text-ink">{out}</p>;
}
