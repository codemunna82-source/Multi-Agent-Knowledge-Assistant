import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import type { ReactElement } from "react";
import type { Schemas } from "@/lib/api";

export function renderWithClient(ui: ReactElement) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}>{ui}</QueryClientProvider>);
}

export const loc = (id: string, level: Schemas["LocationOut"]["level"], name_en: string, extra: Partial<Schemas["LocationOut"]> = {}): Schemas["LocationOut"] => ({
  id, level, name_en, name_hi: null, local_label: null, lgd_code: null, parent_id: null, ...extra,
});
