/*
 * Drone Show
 * Copyright (c) 2026 Sameer Ahmad Ansari.
 * Developed by Sameer Ahmad.
 * GitHub: https://github.com/sameerahmad005
 * All rights reserved.
 */
"use client";

import { useEffect, useRef, useState } from "react";
import { apiConfigured, soundPreviewUrl } from "@/lib/api";
import { ShowSettings, SOUND_CUES, SoundSettings } from "@/lib/settings";
import { Card, FilePick, Notice, Slider, Toggle } from "../ui";

export const MUSIC_EXT = /\.(mp3|wav|ogg)$/i;

export function SoundPanel({ s, setSound, music, setMusic }: {
  s: ShowSettings; setSound: (v: SoundSettings) => void; music: File | null; setMusic: (f: File | null) => void;
}) {
  const snd = s.sound;
  const up = (p: Partial<SoundSettings>) => setSound({ ...snd, ...p });
  const audio = useRef<HTMLAudioElement | null>(null);
  const [playing, setPlaying] = useState<string | null>(null);
  const [loading, setLoading] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [musicErr, setMusicErr] = useState<string | null>(null);

  useEffect(() => () => audio.current?.pause(), []);

  const vol = (cue: string) => (snd.mute ? 0 : snd.master_volume * (cue === "music" ? snd.music_volume : snd.effects_volume));

  // keep the volume of a playing preview in sync with the sliders
  useEffect(() => {
    if (audio.current && playing) audio.current.volume = Math.min(1, vol(playing));
  });

  const preview = (cue: string) => {
    setErr(null);
    if (playing === cue) {
      audio.current?.pause();
      setPlaying(null);
      return;
    }
    audio.current?.pause();
    const a = new Audio(soundPreviewUrl(cue));
    a.volume = Math.min(1, vol(cue));
    a.onended = () => setPlaying(null);
    a.onerror = () => { setPlaying(null); setLoading(null); setErr("Could not load the sound preview from the render service."); };
    a.oncanplay = () => setLoading(null);
    audio.current = a;
    setLoading(cue);
    setPlaying(cue);
    a.play().catch(() => { setPlaying(null); setLoading(null); });
  };

  return (
    <Card title="4 · Sound" subtitle="Every cue is synthesized by the engine (no third-party recordings) and timed to the show. The MP4 audio track always matches the video length.">
      <div className="space-y-6">
        <Toggle label="Sound" checked={snd.enabled} onChange={(v) => up({ enabled: v })} hint="Off renders a silent MP4 (no audio track)." />
        <div className={`grid gap-6 sm:grid-cols-3 ${snd.enabled ? "" : "pointer-events-none opacity-40"}`}>
          <Slider label="Master" value={snd.master_volume} min={0} max={1} step={0.05} onChange={(v) => up({ master_volume: v })} format={(v) => `${Math.round(v * 100)}%`} />
          <Slider label="Music" value={snd.music_volume} min={0} max={1} step={0.05} onChange={(v) => up({ music_volume: v })} format={(v) => `${Math.round(v * 100)}%`} />
          <Slider label="Effects" value={snd.effects_volume} min={0} max={1} step={0.05} onChange={(v) => up({ effects_volume: v })} format={(v) => `${Math.round(v * 100)}%`} />
        </div>
        <div className={`grid gap-4 sm:grid-cols-2 ${snd.enabled ? "" : "pointer-events-none opacity-40"}`}>
          <Toggle label="Mute" checked={snd.mute} onChange={(v) => up({ mute: v })} hint="Keeps a silent audio track in the MP4." />
          <Toggle label="Applause at the finale" checked={snd.applause} onChange={(v) => up({ applause: v })} />
        </div>
        <div className={snd.enabled ? "" : "pointer-events-none opacity-40"}>
          <FilePick label="Your own music (optional)" accept=".mp3,.wav,.ogg" file={music}
            onFile={(f) => {
              if (f && !MUSIC_EXT.test(f.name)) { setMusicErr("Music must be MP3, WAV or OGG."); return; }
              if (f && f.size > 15 * 1024 * 1024) { setMusicErr("Music file is larger than 15 MB."); return; }
              setMusicErr(null);
              setMusic(f);
            }}
            hint="Replaces the built-in score; it is trimmed or faded to the show length. Only upload music you have the rights to use." />
          {musicErr && <div className="mt-2"><Notice kind="error">{musicErr}</Notice></div>}
        </div>
        <div>
          <div className="text-sm font-medium">Preview sounds</div>
          {!apiConfigured ? (
            <div className="mt-2"><Notice kind="warn">Sound previews come from the render service. Set NEXT_PUBLIC_RENDER_API_URL to enable them.</Notice></div>
          ) : (
            <div className="mt-2 grid grid-cols-2 gap-2 sm:grid-cols-4">
              {SOUND_CUES.map((c) => (
                <button key={c.cue} type="button" onClick={() => preview(c.cue)} aria-pressed={playing === c.cue}
                  className={`flex items-center gap-2 rounded-lg border px-3 py-2 text-left text-sm transition ${playing === c.cue ? "border-violet bg-violet/15" : "border-line hover:border-violet/50"}`}>
                  <span aria-hidden className="w-4 text-violet-soft">{loading === c.cue ? "…" : playing === c.cue ? "■" : "▶"}</span>
                  {c.label}
                </button>
              ))}
            </div>
          )}
          {err && <div className="mt-2"><Notice kind="error">{err}</Notice></div>}
        </div>
      </div>
    </Card>
  );
}
