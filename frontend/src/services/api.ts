import axios from "axios";

export const TOKEN_KEY = "shop_token";

export const api = axios.create({
  baseURL: import.meta.env.VITE_API_URL ?? "http://localhost:8000/api",
  timeout: 20000,
});

api.interceptors.request.use((config) => {
  const token = localStorage.getItem(TOKEN_KEY);
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

api.interceptors.response.use(
  (response) => response,
  (error) => {
    const onLogin = window.location.pathname.startsWith("/login");
    if (axios.isAxiosError(error) && error.response?.status === 401 && !onLogin) {
      localStorage.removeItem(TOKEN_KEY);
      window.location.assign("/login");
    }
    return Promise.reject(error);
  },
);

/** Turns any thrown error into a message the user can read. Backend errors look like { error, fields }. */
export function errorMessage(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const data = error.response?.data as { error?: string; detail?: unknown } | undefined;
    if (data?.error) return data.error;
    if (typeof data?.detail === "string") return data.detail;
    if (!error.response) return "Cannot reach the server. Check that the backend is running.";
  }
  return "Something went wrong. Please try again.";
}

/** Field-level messages from a 422/400 response, keyed by field name. */
export function fieldErrors(error: unknown): Record<string, string> {
  if (axios.isAxiosError(error)) {
    const data = error.response?.data as { fields?: Record<string, string> } | undefined;
    return data?.fields ?? {};
  }
  return {};
}
