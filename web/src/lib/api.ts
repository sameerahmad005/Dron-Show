/*
 * Drone Show
 * Copyright (c) 2026 Sameer Ahmad Ansari.
 * Developed by Sameer Ahmad.
 * GitHub: https://github.com/sameerahmad005
 * All rights reserved.
 */
/**
 * Client for the Python render service. The browser talks to it directly, so photo uploads
 * and long renders never pass through Vercel functions (4.5 MB body limit, max duration).
 */
import { ShowSettings, toEngineConfig } from "./settings";

export const API_URL = (process.env.NEXT_PUBLIC_RENDER_API_URL || "").replace(/\/+$/, "");
export const apiConfigured = API_URL.length > 0;

export type JobStatus = "queued" | "running" | "done" | "failed" | "cancelled";

export interface Job {
  id: string;
  status: JobStatus;
  progress: number;
  stage: string | null;
  message: string | null;
  error: string | null;
  queue_position?: number;
  video_url?: string;
}

export class ApiError extends Error {
  constructor(message: string, public status = 0) {
    super(message);
  }
}

async function parse(res: Response): Promise<unknown> {
  let body: unknown = null;
  try {
    body = await res.json();
  } catch {
    /* non-JSON error */
  }
  if (!res.ok) {
    const d = (body as { detail?: unknown } | null)?.detail;
    const msg = typeof d === "string" ? d : Array.isArray(d) ? d.map((x) => x?.msg ?? String(x)).join("; ") : res.statusText;
    throw new ApiError(msg || `Request failed (${res.status})`, res.status);
  }
  return body;
}

function need() {
  if (!apiConfigured) {
    throw new ApiError("Rendering service not configured. Set NEXT_PUBLIC_RENDER_API_URL (see README).");
  }
}

export async function health(): Promise<boolean> {
  if (!apiConfigured) return false;
  try {
    const r = await fetch(`${API_URL}/health`, { cache: "no-store" });
    return r.ok;
  } catch {
    return false;
  }
}

export interface Uploads {
  photo: File;
  logo?: File | null;
  customFormation?: File | null;
  music?: File | null;
}

export async function createJob(settings: ShowSettings, files: Uploads): Promise<Job> {
  need();
  const fd = new FormData();
  fd.append("photo", files.photo);
  if (files.logo) fd.append("logo", files.logo);
  if (files.customFormation) fd.append("custom_formation", files.customFormation);
  if (files.music) fd.append("music", files.music);
  fd.append("config", JSON.stringify(toEngineConfig(settings)));
  let res: Response;
  try {
    res = await fetch(`${API_URL}/v1/jobs`, { method: "POST", body: fd });
  } catch {
    throw new ApiError("Cannot reach the rendering service. Is it running?");
  }
  return (await parse(res)) as Job;
}

export async function getJob(id: string, signal?: AbortSignal): Promise<Job> {
  need();
  const res = await fetch(`${API_URL}/v1/jobs/${encodeURIComponent(id)}`, { cache: "no-store", signal });
  return (await parse(res)) as Job;
}

export async function cancelJob(id: string): Promise<void> {
  need();
  await parse(await fetch(`${API_URL}/v1/jobs/${encodeURIComponent(id)}`, { method: "DELETE" }));
}

export function soundPreviewUrl(cue: string): string {
  return `${API_URL}/v1/sounds/${encodeURIComponent(cue)}.wav`;
}
