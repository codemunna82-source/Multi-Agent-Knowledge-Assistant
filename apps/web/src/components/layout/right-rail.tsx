import { Landmark, Megaphone, TrendingUp } from "lucide-react";
import { Card, CardHeader } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";

/** Real data arrives with the phases noted. No placeholder numbers are shown. */
const BLOCKS = [
  { title: "Trending in India", icon: TrendingUp, phase: 7, text: "Issues with broad, genuine participation will appear here, with the ranking rules shown." },
  { title: "Trending near you", icon: TrendingUp, phase: 7, text: "State, district and block trends follow the location you choose." },
  { title: "Representatives for your area", icon: Landmark, phase: 5, text: "Verified office holders for your constituency, each with a source." },
  { title: "Popular campaigns", icon: Megaphone, phase: 8, text: "Campaigns people have joined voluntarily." },
];

export function RightRail() {
  return (
    <aside aria-label="Trends and suggestions" className="sticky top-0 hidden h-dvh w-80 shrink-0 flex-col gap-4 overflow-y-auto py-5 pr-4 lg:flex">
      {BLOCKS.map(({ title, icon, phase, text }) => (
        <Card key={title}>
          <CardHeader title={title} />
          <EmptyState icon={icon} title={`Coming in phase ${phase}`}>{text}</EmptyState>
        </Card>
      ))}
    </aside>
  );
}
