/*
 * Drone Show
 * Copyright (c) 2026 Sameer Ahmad Ansari.
 * Developed by Sameer Ahmad.
 * GitHub: https://github.com/sameerahmad005
 * All rights reserved.
 */
/** Show settings edited in the UI. Field names map 1:1 onto the engine's ShowConfig. */

export type Quality = "low" | "medium" | "high" | "ultra";
export type ColorProfile = "warm" | "photo" | "white" | "gold" | "ice" | "neon" | "sunset";
export type BgMode = "auto" | "ai" | "keep";
export type FormationName =
  | "spiral" | "helix" | "double_sphere" | "heart" | "star" | "wave" | "logo" | "text" | "custom";

export interface SoundSettings {
  enabled: boolean;
  master_volume: number;
  music_volume: number;
  effects_volume: number;
  mute: boolean;
  applause: boolean;
}

export interface ShowSettings {
  drones: number;
  duration: number | null; // null = natural timeline length
  fps: 24 | 30 | 60;
  resolution: string; // "1080x1920"
  quality: Quality;
  color: ColorProfile;
  theme: string; // #rrggbb
  bg: BgMode;
  text: string;
  brightness: number;
  contrast: number;
  detail: number;
  dark_cut: number;
  invert: boolean;
  fireworks: boolean;
  formations: FormationName[];
  sound: SoundSettings;
}

export const DEFAULT_SETTINGS: ShowSettings = {
  drones: 5000,
  duration: null,
  fps: 30,
  resolution: "1080x1920",
  quality: "high",
  color: "warm",
  theme: "#4da3ff",
  bg: "auto",
  text: "",
  brightness: 1,
  contrast: 1,
  detail: 0.5,
  dark_cut: 16,
  invert: false,
  fireworks: true,
  formations: ["double_sphere", "heart"],
  sound: { enabled: true, master_volume: 0.9, music_volume: 0.7, effects_volume: 0.85, mute: false, applause: false },
};

export const RESOLUTIONS = [
  { value: "1080x1920", label: "1080 × 1920", hint: "Vertical · Reels / Shorts" },
  { value: "720x1280", label: "720 × 1280", hint: "Vertical · fast" },
  { value: "1920x1080", label: "1920 × 1080", hint: "Landscape · YouTube" },
  { value: "1080x1080", label: "1080 × 1080", hint: "Square" },
] as const;

export const DURATIONS: { value: number | null; label: string }[] = [
  { value: null, label: "Auto" },
  { value: 20, label: "20 s" },
  { value: 33, label: "33 s" },
  { value: 45, label: "45 s" },
  { value: 60, label: "60 s" },
];

export const COLOR_PROFILES: { value: ColorProfile; label: string; swatch: string }[] = [
  { value: "warm", label: "Warm", swatch: "#ffccb3" },
  { value: "photo", label: "Photo colours", swatch: "linear-gradient(90deg,#f6a,#fd6,#6df)" },
  { value: "white", label: "White", swatch: "#fff7ea" },
  { value: "gold", label: "Gold", swatch: "#ffc75c" },
  { value: "ice", label: "Ice", swatch: "#a8dbff" },
  { value: "neon", label: "Neon", swatch: "linear-gradient(180deg,#c773ff,#4dc0ff)" },
  { value: "sunset", label: "Sunset", swatch: "linear-gradient(180deg,#ffcc66,#ff619e)" },
];

export const THEMES = [
  { value: "#4da3ff", label: "Electric" },
  { value: "#a873ff", label: "Violet" },
  { value: "#ffc75a", label: "Gold" },
  { value: "#4df2ff", label: "Cyan" },
  { value: "#ff73ad", label: "Rose" },
  { value: "#4dff9e", label: "Emerald" },
];

export const FORMATIONS: { value: FormationName; label: string; blurb: string }[] = [
  { value: "spiral", label: "Spiral galaxy", blurb: "Three arms, glowing core" },
  { value: "helix", label: "DNA helix", blurb: "Twin strands with base pairs" },
  { value: "double_sphere", label: "Double sphere", blurb: "Counter-rotating shells" },
  { value: "heart", label: "Heart", blurb: "Beating heart" },
  { value: "star", label: "Star", blurb: "Spinning five-point star" },
  { value: "wave", label: "Wave", blurb: "Rolling ocean surface" },
  { value: "logo", label: "Logo", blurb: "Your logo (or our emblem)" },
  { value: "text", label: "Text", blurb: "Your caption in drones" },
  { value: "custom", label: "Custom", blurb: "Upload JSON / CSV / image" },
];

export const PRESETS: { name: string; formations: FormationName[]; theme: string; blurb: string }[] = [
  { name: "Classic", formations: [], theme: "#4da3ff", blurb: "Vortex → sphere → portrait" },
  { name: "Romance", formations: ["heart"], theme: "#ff73ad", blurb: "Adds a beating heart" },
  { name: "Celebration", formations: ["star", "spiral"], theme: "#ffc75a", blurb: "Star and galaxy" },
  { name: "Science", formations: ["helix", "double_sphere"], theme: "#4df2ff", blurb: "DNA and twin spheres" },
  { name: "Ocean", formations: ["wave", "spiral"], theme: "#4da3ff", blurb: "Wave and spiral" },
  { name: "Brand", formations: ["logo", "text"], theme: "#a873ff", blurb: "Logo and name" },
];

export const SOUND_CUES: { cue: string; label: string }[] = [
  { cue: "startup", label: "Drone startup" },
  { cue: "takeoff", label: "Swarm takeoff" },
  { cue: "buzz", label: "Swarm buzz" },
  { cue: "riser", label: "Cinematic riser" },
  { cue: "wind", label: "Vortex wind" },
  { cue: "impact", label: "Sphere impact" },
  { cue: "transform", label: "Transformation" },
  { cue: "sparkle", label: "Sparkles" },
  { cue: "firework_launch", label: "Firework launch" },
  { cue: "firework_burst", label: "Firework burst" },
  { cue: "ambience", label: "Night ambience" },
  { cue: "music", label: "Cinematic score" },
  { cue: "reveal", label: "Final reveal" },
  { cue: "applause", label: "Applause" },
];

export function parseResolution(r: string): [number, number] {
  const [w, h] = r.split("x").map((v) => parseInt(v, 10));
  return [w, h];
}

/** Natural length of the default timeline for a set of extra formations (mirrors the engine). */
export function naturalDuration(extras: number): number {
  return 33 + 5 * extras;
}

export function toEngineConfig(s: ShowSettings) {
  const [width, height] = parseResolution(s.resolution);
  return {
    drones: s.drones,
    duration: s.duration,
    fps: s.fps,
    width,
    height,
    quality: s.quality,
    color: s.color,
    theme: s.theme,
    bg: s.bg,
    text: s.text.trim() || null,
    brightness: s.brightness,
    contrast: s.contrast,
    detail: s.detail,
    dark_cut: s.dark_cut,
    invert: s.invert,
    fireworks: s.fireworks,
    formations: s.formations,
    audio: {
      enabled: s.sound.enabled,
      master_volume: s.sound.master_volume,
      music_volume: s.sound.music_volume,
      effects_volume: s.sound.effects_volume,
      mute: s.sound.mute,
      applause: s.sound.applause,
    },
  };
}
