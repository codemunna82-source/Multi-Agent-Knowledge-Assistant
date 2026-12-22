import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";

export function useAiConfig() {
  return useQuery({ queryKey: ["ai", "config"], staleTime: 300_000, queryFn: async () => (await api.GET("/api/v1/ai/config")).data ?? { enabled: false, languages: {} } });
}
