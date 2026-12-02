/*
 * Drone Show
 * Copyright (c) 2026 Sameer Ahmad Ansari.
 * Developed by Sameer Ahmad.
 * GitHub: https://github.com/sameerahmad005
 * All rights reserved.
 */
"use client";

import { ReactNode, useId } from "react";

export function Card({ title, subtitle, children, className = "" }: { title?: string; subtitle?: string; children: ReactNode; className?: string }) {
  return (
    <section className={`glass rounded-2xl p-5 sm:p-6 ${className}`}>
      {title && <h2 className="font-display text-lg font-semibold tracking-tight">{title}</h2>}
      {subtitle && <p className="mt-1 text-sm text-mist">{subtitle}</p>}
      <div className={title || subtitle ? "mt-5" : ""}>{children}</div>
    </section>
  );
}

export function Slider({ label, value, min, max, step = 1, onChange, format, hint }: {
  label: string; value: number; min: number; max: number; step?: number;
  onChange: (v: number) => void; format?: (v: number) => string; hint?: string;
}) {
  const id = useId();
  return (
    <div>
      <div className="flex items-baseline justify-between gap-3">
        <label htmlFor={id} className="text-sm font-medium">{label}</label>
        <span className="font-mono text-xs text-electric-soft tabular-nums">{format ? format(value) : value}</span>
      </div>
      <input id={id} type="range" className="mt-2 w-full" min={min} max={max} step={step} value={value}
        onChange={(e) => onChange(Number(e.target.value))} />
      {hint && <p className="mt-1 text-xs text-mist">{hint}</p>}
    </div>
  );
}

export function Toggle({ label, checked, onChange, hint }: { label: string; checked: boolean; onChange: (v: boolean) => void; hint?: string }) {
  return (
    <label className="flex cursor-pointer items-start justify-between gap-4">
      <span>
        <span className="text-sm font-medium">{label}</span>
        {hint && <span className="block text-xs text-mist">{hint}</span>}
      </span>
      <button type="button" role="switch" aria-checked={checked} aria-label={label} onClick={() => onChange(!checked)}
        className={`relative mt-0.5 h-6 w-11 shrink-0 rounded-full transition ${checked ? "bg-electric" : "bg-ink-600"}`}>
        <span className={`absolute top-0.5 h-5 w-5 rounded-full bg-white shadow transition-all ${checked ? "left-[22px]" : "left-0.5"}`} />
      </button>
    </label>
  );
}

export function Segmented<T extends string | number | null>({ label, value, options, onChange }: {
  label: string; value: T; options: readonly { value: T; label: string; hint?: string }[]; onChange: (v: T) => void;
}) {
  return (
    <fieldset>
      <legend className="text-sm font-medium">{label}</legend>
      <div className="mt-2 flex flex-wrap gap-2">
        {options.map((o) => (
          <button key={String(o.value)} type="button" onClick={() => onChange(o.value)} title={o.hint} aria-pressed={o.value === value}
            className={`rounded-lg border px-3 py-1.5 text-sm transition ${o.value === value
              ? "border-electric bg-electric/15 text-snow shadow-glow" : "border-line text-mist hover:border-electric/50 hover:text-snow"}`}>
            {o.label}
          </button>
        ))}
      </div>
    </fieldset>
  );
}

export function Button({ children, onClick, variant = "primary", disabled, type = "button", className = "" }: {
  children: ReactNode; onClick?: () => void; variant?: "primary" | "ghost" | "danger"; disabled?: boolean;
  type?: "button" | "submit"; className?: string;
}) {
  const v = variant === "primary"
    ? "bg-gradient-to-r from-electric to-violet text-white shadow-glow hover:brightness-110"
    : variant === "danger" ? "border border-danger/50 text-danger hover:bg-danger/10"
      : "border border-line text-snow hover:border-electric/60 hover:bg-white/5";
  return (
    <button type={type} onClick={onClick} disabled={disabled}
      className={`inline-flex items-center justify-center gap-2 rounded-xl px-4 py-2.5 text-sm font-semibold transition disabled:cursor-not-allowed disabled:opacity-40 ${v} ${className}`}>
      {children}
    </button>
  );
}

export function Notice({ kind = "info", children }: { kind?: "info" | "error" | "ok" | "warn"; children: ReactNode }) {
  const c = kind === "error" ? "border-danger/40 bg-danger/10 text-danger" : kind === "ok" ? "border-ok/40 bg-ok/10 text-ok"
    : kind === "warn" ? "border-gold/40 bg-gold/10 text-gold-soft" : "border-electric/30 bg-electric/10 text-electric-soft";
  return <div role={kind === "error" ? "alert" : "status"} className={`rounded-xl border px-4 py-3 text-sm ${c}`}>{children}</div>;
}

export function FilePick({ label, accept, file, onFile, hint }: { label: string; accept: string; file: File | null; onFile: (f: File | null) => void; hint?: string }) {
  const id = useId();
  return (
    <div>
      <div className="text-sm font-medium">{label}</div>
      <div className="mt-2 flex items-center gap-3">
        <label htmlFor={id} className="cursor-pointer rounded-lg border border-line px-3 py-1.5 text-sm hover:border-electric/60">
          {file ? "Replace" : "Choose file"}
        </label>
        <input id={id} type="file" accept={accept} className="sr-only" onChange={(e) => { onFile(e.target.files?.[0] ?? null); e.target.value = ""; }} />
        <span className="truncate text-xs text-mist">{file ? file.name : "None"}</span>
        {file && <button type="button" className="text-xs text-danger hover:underline" onClick={() => onFile(null)}>Remove</button>}
      </div>
      {hint && <p className="mt-1 text-xs text-mist">{hint}</p>}
    </div>
  );
}
