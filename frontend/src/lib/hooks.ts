import { useQuery, type UseQueryOptions } from "@tanstack/react-query";
import { api } from "./api";
import type { Envelope } from "./types";

/** Fetch an enveloped API resource with sane defaults (keeps previous data while refetching). */
export function useEnv<T>(path: string | null, opts: Partial<UseQueryOptions<Envelope<T>>> & { refresh?: number } = {}) {
  const { refresh, ...rest } = opts;
  return useQuery<Envelope<T>>({
    queryKey: [path],
    queryFn: () => api.env<T>(path!),
    enabled: !!path,
    refetchInterval: refresh,
    placeholderData: (prev) => prev,
    staleTime: 15_000,
    retry: 1,
    ...rest,
  });
}

export function useApi<T>(path: string | null, refresh?: number) {
  return useQuery<T>({
    queryKey: [path],
    queryFn: () => api.get<T>(path!),
    enabled: !!path,
    refetchInterval: refresh,
    placeholderData: (prev) => prev,
    retry: 1,
  });
}
