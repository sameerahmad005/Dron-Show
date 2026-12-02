/*
 * Drone Show
 * Copyright (c) 2026 Sameer Ahmad Ansari.
 * Developed by Sameer Ahmad.
 * GitHub: https://github.com/sameerahmad005
 * All rights reserved.
 */
"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { Card, Notice } from "../ui";

export const PHOTO_TYPES = ["image/jpeg", "image/png", "image/webp", "image/bmp"];
export const PHOTO_EXT = /\.(jpe?g|png|webp|bmp)$/i;
export const MAX_PHOTO_MB = 15;

export function validatePhoto(f: File): string | null {
  if (!PHOTO_TYPES.includes(f.type) && !PHOTO_EXT.test(f.name)) return "Unsupported format. Use JPG, JPEG, PNG, WEBP or BMP.";
  if (f.size > MAX_PHOTO_MB * 1024 * 1024) return `Photo is larger than ${MAX_PHOTO_MB} MB.`;
  if (f.size === 0) return "The file is empty.";
  return null;
}

export function PhotoUpload({ file, onFile, info }: { file: File | null; onFile: (f: File | null) => void; info: string | null }) {
  const [drag, setDrag] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const url = useMemo(() => (file ? URL.createObjectURL(file) : null), [file]);
  useEffect(() => () => { if (url) URL.revokeObjectURL(url); }, [url]);

  const take = (f: File | undefined | null) => {
    if (!f) return;
    const err = validatePhoto(f);
    setError(err);
    if (!err) onFile(f);
  };

  return (
    <Card title="1 · Upload a photo" subtitle="A clear, front-facing portrait works best. JPG, PNG, WEBP or BMP up to 15 MB.">
      <div
        role="button"
        tabIndex={0}
        aria-label="Upload photo: drop a file or press Enter to browse"
        onClick={() => input.current?.click()}
        onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && input.current?.click()}
        onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
        onDragLeave={() => setDrag(false)}
        onDrop={(e) => { e.preventDefault(); setDrag(false); take(e.dataTransfer.files?.[0]); }}
        className={`group relative flex min-h-56 cursor-pointer flex-col items-center justify-center overflow-hidden rounded-xl border-2 border-dashed p-6 text-center transition ${drag ? "border-electric bg-electric/10" : "border-line hover:border-electric/60"}`}
      >
        {url ? (
          // eslint-disable-next-line @next/next/no-img-element -- local object URL preview
          <img src={url} alt="Selected portrait" className="max-h-72 rounded-lg object-contain shadow-glow" />
        ) : (
          <>
            <div className="mb-3 grid h-14 w-14 place-items-center rounded-full bg-electric/15 text-2xl text-electric-soft">↑</div>
            <p className="font-medium">Drag & drop your photo here</p>
            <p className="mt-1 text-sm text-mist">or click to browse</p>
          </>
        )}
        <input ref={input} type="file" accept=".jpg,.jpeg,.png,.webp,.bmp,image/jpeg,image/png,image/webp,image/bmp" className="sr-only"
          onChange={(e) => { take(e.target.files?.[0]); e.target.value = ""; }} />
      </div>
      <div className="mt-4 space-y-3">
        {error && <Notice kind="error">{error}</Notice>}
        {file && !error && (
          <div className="flex items-center justify-between gap-3 text-sm">
            <span className="truncate text-mist">{file.name} · {(file.size / 1024 / 1024).toFixed(2)} MB</span>
            <button type="button" className="text-danger hover:underline" onClick={() => onFile(null)}>Remove</button>
          </div>
        )}
        {info && <Notice kind="warn">{info}</Notice>}
      </div>
    </Card>
  );
}
