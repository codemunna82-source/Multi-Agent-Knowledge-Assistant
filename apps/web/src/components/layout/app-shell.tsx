import { BottomNav } from "./bottom-nav";
import { LiveProvider } from "./live-provider";
import { LeftNav } from "./left-nav";
import { RightRail } from "./right-rail";

export function AppShell({ children }: { children: React.ReactNode }) {
  return (
    <LiveProvider>
    <div aria-hidden className="tricolor-bar sticky top-0 z-40" />
    <div className="mx-auto flex min-h-dvh max-w-[1280px]">
      <a href="#content" className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-lg focus:bg-surface focus:px-3 focus:py-2">
        Skip to content
      </a>
      <LeftNav />
      <main id="content" className="min-h-dvh w-full min-w-0 flex-1 border-x border-border bg-surface pb-24 md:max-w-[640px] md:pb-0">
        {children}
      </main>
      <RightRail />
      <BottomNav />
    </div>
    </LiveProvider>
  );
}
