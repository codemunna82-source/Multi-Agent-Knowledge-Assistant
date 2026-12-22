import { API_URL, api, errorMessage } from "./api";
import { useAuth } from "@/stores/auth";

export const IMAGE_TYPES = ["image/jpeg", "image/png", "image/webp"];
export const MAX_IMAGE_BYTES = 10 * 1024 * 1024;

export type Uploaded = { id: string; url: string | null; width: number | null; height: number | null };

export function checkImage(file: Pick<File, "type" | "size">): string | null {
  if (!IMAGE_TYPES.includes(file.type)) return "Use a JPEG, PNG or WebP image.";
  if (file.size > MAX_IMAGE_BYTES) return "Images can be at most 10 MB.";
  return null;
}

/** Start → PUT the bytes → complete. The server re-encodes the image and strips location metadata. */
export async function uploadImage(file: File): Promise<Uploaded> {
  const problem = checkImage(file);
  if (problem) throw new Error(problem);
  const start = await api.POST("/api/v1/media/uploads", { body: { mime_type: file.type, size_bytes: file.size } });
  if (start.error || !start.data) throw new Error(errorMessage(start.error));
  const { id, upload_url, method, headers } = start.data;
  const local = upload_url.startsWith("/");
  const h = new Headers(headers);
  h.set("Content-Type", file.type);
  if (local) {
    const token = useAuth.getState().accessToken;
    if (token) h.set("Authorization", `Bearer ${token}`);
    h.set("X-Requested-With", "civic-web");
  }
  const put = await fetch(local ? `${API_URL}${upload_url}` : upload_url, { method, headers: h, body: file });
  if (!put.ok) throw new Error("The upload failed. Please try again.");
  const done = await api.POST("/api/v1/media/{media_id}/complete", { params: { path: { media_id: id } } });
  if (done.error || !done.data) throw new Error(errorMessage(done.error));
  if (done.data.status !== "clean") throw new Error("That image was not accepted. Try a different photo.");
  return { id, url: done.data.url ?? null, width: done.data.width ?? null, height: done.data.height ?? null };
}
