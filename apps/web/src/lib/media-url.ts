import { API_URL } from "./api";

/** The API returns same-origin paths in local dev and absolute CDN URLs in production. */
export function mediaUrl(url: string | null | undefined): string | null {
  if (!url) return null;
  if (url.startsWith("/")) return `${API_URL}${url}`;
  return /^https:\/\//.test(url) ? url : null; // never render javascript:, data: or http: sources
}
