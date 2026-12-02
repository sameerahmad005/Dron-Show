/*
 * Drone Show
 * Copyright (c) 2026 Sameer Ahmad Ansari.
 * Developed by Sameer Ahmad.
 * GitHub: https://github.com/sameerahmad005
 * All rights reserved.
 */
/** Drone Show emblem (same design as droneshow/assets/logo.png). */
export function Logo({ className = "" }: { className?: string }) {
  return (
    <svg viewBox="0 0 512 512" className={className} aria-hidden fill="none" stroke="currentColor">
      <circle cx="256" cy="256" r="227" strokeWidth="26" />
      {[[-1, -1], [1, -1], [-1, 1], [1, 1]].map(([dx, dy]) => {
        const x = 256 + dx * 118, y = 256 + dy * 118;
        return (
          <g key={`${dx}${dy}`}>
            <line x1="256" y1="256" x2={x} y2={y} strokeWidth="26" />
            <circle cx={x} cy={y} r="62" strokeWidth="18" />
            <circle cx={x} cy={y} r="14" fill="currentColor" stroke="none" />
          </g>
        );
      })}
      <rect x="196" y="210" width="120" height="92" rx="10" fill="currentColor" stroke="none" />
    </svg>
  );
}
