import { useCallback, useEffect, useState } from "react";
import { api, errorMessage } from "../services/api";

interface FetchState<T> {
  data: T | null;
  error: string | null;
  loading: boolean;
  refetch: () => void;
}

/** Loads a GET endpoint whenever the URL or params change. Pass null as the URL to skip loading. */
export function useFetch<T>(url: string | null, params?: Record<string, unknown>): FetchState<T> {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [version, setVersion] = useState(0);
  const paramKey = JSON.stringify(params ?? {});

  useEffect(() => {
    if (!url) return;
    let active = true;
    setLoading(true);
    setError(null);
    api
      .get<T>(url, { params: JSON.parse(paramKey) })
      .then((response) => {
        if (active) setData(response.data);
      })
      .catch((err: unknown) => {
        if (active) setError(errorMessage(err));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [url, paramKey, version]);

  const refetch = useCallback(() => setVersion((v) => v + 1), []);
  return { data, error, loading, refetch };
}
