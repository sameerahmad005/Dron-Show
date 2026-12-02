/*
 * Drone Show
 * Copyright (c) 2026 Sameer Ahmad Ansari.
 * Developed by Sameer Ahmad.
 * GitHub: https://github.com/sameerahmad005
 * All rights reserved.
 */
"use client";

import { useEffect, useRef, useState } from "react";
import { API_URL, ApiError, apiConfigured, cancelJob, createJob, getJob, health, Job } from "@/lib/api";
import { naturalDuration, ShowSettings } from "@/lib/settings";
import { Button, Card, Notice } from "../ui";

const STAGES: Record<string, string> = {
  starting: "Preparing photo and formations", rendering: "Rendering frames", audio: "Finishing soundtrack",
  muxing: "Adding audio and metadata", uploading: "Saving video", done: "Finished",
};

export function ExportPanel({ s, photo, logo, custom, music }: {
  s: ShowSettings; photo: File | null; logo: File | null; custom: File | null; music: File | null;
}) {
  const [job, setJob] = useState<Job | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [online, setOnline] = useState<boolean | null>(null);
  const poll = useRef<AbortController | null>(null);

  useEffect(() => {
    if (!apiConfigured) return;
    let live = true;
    health().then((ok) => live && setOnline(ok));
    return () => { live = false; };
  }, []);

  // poll the job until it finishes
  useEffect(() => {
    if (!job || ["done", "failed", "cancelled"].includes(job.status)) return;
    const ac = new AbortController();
    poll.current = ac;
    const timer = setTimeout(async () => {
      try {
        setJob(await getJob(job.id, ac.signal));
      } catch (e) {
        if (ac.signal.aborted) return;
        setError(e instanceof ApiError ? e.message : "Lost contact with the render service; retrying…");
        setJob({ ...job }); // schedule another attempt
      }
    }, 1500);
    return () => { clearTimeout(timer); ac.abort(); };
  }, [job]);

  const duration = s.duration ?? naturalDuration(s.formations.length);
  const start = async () => {
    setError(null);
    if (!photo) { setError("Upload a photo first."); return; }
    setSubmitting(true);
    try {
      setJob(await createJob(s, { photo, logo, customFormation: custom, music }));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setSubmitting(false);
    }
  };
  const cancel = async () => {
    if (!job) return;
    try {
      await cancelJob(job.id);
      setJob({ ...job, status: "cancelled" });
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };

  const active = job && (job.status === "queued" || job.status === "running");
  const pct = Math.round((job?.progress ?? 0) * 100);
  const videoUrl = job?.video_url ? (job.video_url.startsWith("http") ? job.video_url : `${API_URL}${job.video_url}`) : null;

  return (
    <Card title="6 · Render & download" subtitle="The full engine renders your MP4 on the render service with synchronized audio.">
      <dl className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
        {[["Resolution", s.resolution.replace("x", " × ")], ["Length", `${duration} s`], ["Frame rate", `${s.fps} fps`],
          ["Drones", s.drones.toLocaleString()]].map(([k, v]) => (
          <div key={k} className="rounded-lg border border-line bg-ink-900/50 p-3">
            <dt className="text-xs text-mist">{k}</dt>
            <dd className="mt-0.5 font-medium">{v}</dd>
          </div>
        ))}
      </dl>

      <div className="mt-5 space-y-3">
        {!apiConfigured && (
          <Notice kind="warn">
            No render service configured. Run the Python service (see README → “Web app”) and set <code>NEXT_PUBLIC_RENDER_API_URL</code>.
            You can still design and preview your show here.
          </Notice>
        )}
        {apiConfigured && online === false && <Notice kind="error">The render service at {API_URL} is not responding.</Notice>}
        {error && <Notice kind="error">{error}</Notice>}

        {job && (
          <div className="rounded-xl border border-line bg-ink-900/60 p-4" aria-live="polite">
            <div className="flex items-center justify-between text-sm">
              <span className="font-medium">
                {job.status === "queued" ? `Queued${job.queue_position ? ` · position ${job.queue_position}` : ""}`
                  : job.status === "running" ? STAGES[job.stage ?? ""] ?? job.stage ?? "Rendering"
                    : job.status === "done" ? "Your video is ready" : job.status === "cancelled" ? "Cancelled" : "Render failed"}
              </span>
              <span className="font-mono text-xs text-mist">{pct}%</span>
            </div>
            <div className="mt-3 h-2 overflow-hidden rounded-full bg-ink-700" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}>
              <div className={`h-full rounded-full transition-all ${job.status === "failed" ? "bg-danger" : "bg-gradient-to-r from-electric via-violet to-gold"}`}
                style={{ width: `${job.status === "done" ? 100 : pct}%` }} />
            </div>
            {job.message && job.status === "running" && <p className="mt-2 text-xs text-mist">{job.message}</p>}
            {job.status === "failed" && job.error && <p className="mt-2 text-sm text-danger">{job.error}</p>}
          </div>
        )}

        {job?.status === "done" && videoUrl && (
          <div className="space-y-3">
            <video src={videoUrl} controls playsInline className="max-h-[60vh] w-full rounded-xl bg-black" />
            <a href={videoUrl} download="drone-show.mp4"
              className="inline-flex w-full items-center justify-center rounded-xl bg-gradient-to-r from-gold to-electric px-4 py-3 text-sm font-semibold text-ink-950 shadow-glow">
              Download MP4
            </a>
          </div>
        )}

        <div className="flex flex-wrap gap-3">
          {!active && (
            <Button onClick={start} disabled={!apiConfigured || !photo || submitting}>
              {submitting ? "Uploading…" : job ? "Render again" : "Render MP4"}
            </Button>
          )}
          {active && <Button variant="danger" onClick={cancel}>Cancel render</Button>}
        </div>
        {!photo && <p className="text-xs text-mist">A photo is required to render.</p>}
      </div>
    </Card>
  );
}
