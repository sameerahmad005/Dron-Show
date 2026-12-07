<!--
  Drone Show
  Copyright (c) 2026 Sameer Ahmad Ansari.
  Developed by Sameer Ahmad.
  GitHub: https://github.com/sameerahmad005
  All rights reserved.
-->
# Drone Show

**Turn a photograph into a cinematic drone light show.** It comes with an original soundtrack and exports as an MP4.

A swarm lifts off the ground, spins into a vortex, and locks into a rotating sphere. It then flies through the formations you choose (galaxy, DNA helix, heart, star, wave, logo, text and more) and finally reveals your portrait over a night skyline, with fireworks and a score timed to every beat.

| | |
|---|---|
| Owner | Sameer Ahmad Ansari |
| Developer | Sameer Ahmad |
| GitHub | https://github.com/sameerahmad005 |
| Website | https://sameerahmadansari.me |
| Version | 2.0.0 |

### Preview

[![Drone Show preview: every formation, then the portrait, then the drones scatter away](docs/preview.gif)](docs/preview.mp4)

*Captured from the live web page (click it for the [full 73-second MP4 with the soundtrack](docs/preview.mp4)).*

The site's homepage is this show running live in the browser. It is not a video. The drones are drawn in real time as round LED lights over the whole page, the soundtrack stays in sync, and the show loops forever.

---

## Contents

- [Features](#features)
- [Quick start](#quick-start)
- [Your own show page on Vercel](#your-own-show-page-on-vercel)
- [Installation](#installation)
- [Command line](#command-line)
- [Video export](#video-export)
- [Sound](#sound)
- [Timeline](#timeline)
- [Web app and deployment](#web-app-and-deployment)
- [Architecture](#architecture)
- [Performance](#performance)
- [Tests](#tests)
- [Troubleshooting](#troubleshooting)
- [Copyright and licence](#copyright-and-licence)

---

## Features

**Visuals**
- 3D drone simulation with a perspective camera, scripted camera moves, subtle handheld motion and depth-based size and brightness.
- Light trails, a two-level bloom pyramid, and sub-pixel anti-aliased drones (Gaussian splats).
- A sky with gradient, haze, city glow, a Milky Way band and twinkling stars, plus a two-layer parallax skyline with lit windows and aircraft beacons.
- Transitions between every pair of formations. Each drone is matched to its nearest slot (O(N log N) bisection), then follows a curved Bézier path in one of five styles: launch, swirl, burst, cascade or morph. Delays are staggered and drones glow while moving.
- Formations: ground grid, vortex, sphere, double counter-rotating sphere, spiral galaxy, DNA helix, heart, star, wave, logo, text, portrait, and portrait with caption. You can also supply your own from JSON, CSV or a silhouette image.
- Fireworks in nine styles: peony, chrysanthemum, ring, willow, palm, comet, strobe, heart and crackle. They use an analytic drag-and-gravity model, so they are deterministic and can be sought to any time.

**Portrait**
- Accepts JPG, JPEG, PNG, WEBP and BMP in any orientation; EXIF rotation is applied.
- Subject isolation:
  - alpha channel → AI background removal (`rembg`, optional) → adaptive flood fill from the border → keep everything;
  - each step falls back to the next and the reason is reported.
- Face-aware detail: OpenCV face detection if installed, otherwise a heuristic. Edges are emphasised and the dithered hex lattice is denser on features.
- Drone spacing never goes below a readable minimum, so asking for more drones never smears the face.
- Controls: colour profile (warm, photo, white, gold, ice, neon, sunset), brightness, contrast, dark cut-off, detail, density, invert, rotate and drone count.

**Sound**
- A separate audio engine. Every cue and the music score are synthesized in NumPy, so no third-party recordings are bundled.
- Cues follow the timeline and every firework: startup, takeoff, swarm buzz, riser, vortex wind, sphere impact, transformation, sparkles, firework launch and burst, night ambience, cinematic score, final reveal and optional applause.
- Separate music and effects buses, master, music and effects volume, mute, previews and smooth fades. An overlap limiter keeps busy moments clean.
- Custom music and per-cue replacements in WAV, MP3, OGG, FLAC or M4A. Non-WAV files are decoded with FFmpeg.

**Delivery**
- Live window (pygame) with pause, restart, fullscreen, screenshots, mute and volume keys.
- MP4 export: H.264 + AAC. The audio length equals the video length exactly. Ownership metadata is embedded.
- Quality presets Low, Medium, High and Ultra. Everything runs on the CPU; no GPU is needed.
- Web app (Next.js on Vercel). The homepage is a live, looping show of one photo with every formation and a synced soundtrack, drawn as steady round LED dots that scatter off-screen at the end. A real-time preview and a Python render service produce downloadable MP4s.

---

## Quick start

```powershell
pip install -r requirements.txt
python drone_show.py --photo me.jpg
```

Without `--photo`, the newest image in the current folder is used. By default the show flies a double sphere and a heart between the sphere and your portrait (plus your text, if you pass `--text`). Use `--formations none` for the short classic show, or list your own. Export a video:

```powershell
python drone_show.py --photo me.jpg --text "HAPPY BIRTHDAY" --formations heart,spiral --export show.mp4
```

---

## Your own show page on Vercel

The homepage plays one fixed show: one photo, one name and every formation, looping with its soundtrack. To make the same page with your own photo and name:

> **Licence first.** This project is proprietary (see [LICENSE](LICENSE)). Running it yourself for personal, non-commercial use is allowed. Copying or changing the code, or putting your copy online for other people, needs written permission from the owner. Ask before you publish a copy.

**1. Get the code**

Fork this repository on GitHub, or clone it:

```powershell
git clone https://github.com/sameerahmad005/Dron-Show.git
cd Dron-Show
```

**2. Change the photo**

Replace `web/public/me/photo.jpg` with your own photo. Keep the name `photo.jpg` (it must be a JPG). A clear, front-facing head-and-shoulders photo with a plain background works best. Any size is fine; it is scaled down automatically.

**3. Change the name**

| What | Where |
|---|---|
| Name in drones (the caption formation) | `MY_TEXT` in `web/src/components/MyShow.tsx`, e.g. `"AARZOO"`. Short names in capitals look best. |
| Name on the page, links and footer | `owner`, `developer`, `github`, `repo` and `website` in `web/src/lib/about.ts` |
| Formations and their order | `ALL_SHAPES` in `web/src/components/MyShow.tsx` |

**4. Remake the soundtrack (only if you changed the formations)**

`web/public/me/soundtrack.mp3` is timed to the show. Changing the photo or the name keeps the same timing, so the current file still fits. If you add, remove or reorder formations, render a new one with the Python engine, using the same list as `ALL_SHAPES`:

```powershell
pip install -r requirements.txt
python -m droneshow --photo web/public/me/photo.jpg --text "AARZOO" --formations spiral,helix,double_sphere,heart,star,wave,logo,text --export-audio soundtrack.wav
```

Then convert it to MP3 with FFmpeg (the copy bundled with `imageio-ffmpeg` works too):

```powershell
ffmpeg -i soundtrack.wav -codec:a libmp3lame -b:a 160k web/public/me/soundtrack.mp3
```

**5. Check it locally**

```powershell
cd web; npm install; npm run dev
```

Open http://localhost:3000. Add `?t=60` to the address to jump to 60 seconds in. Browsers start every visit muted, so click **Tap for sound**.

**6. Deploy on Vercel**

1. Push your copy to your own GitHub repository.
2. In Vercel, choose **Add New → Project** and import that repository.
3. Set **Root Directory** to `web`. Keep the Next.js preset and the default build command.
4. Click **Deploy**. No environment variables are needed for the show page.

Every push to the main branch redeploys the site automatically. `NEXT_PUBLIC_RENDER_API_URL` and the render service are only needed for the **MP4 export** feature of the `/create` page (see [Web app and deployment](#web-app-and-deployment)).

---

## Installation

Requires Python 3.10 or newer on Windows, macOS or Linux (developed on 3.14; CI runs 3.10, 3.12 and 3.13).

```powershell
pip install -r requirements.txt        # numpy, Pillow, pygame-ce, imageio-ffmpeg
```

| Package | Why | Required |
|---|---|---|
| numpy | All rendering, sampling and audio DSP | yes |
| Pillow | Image loading and text rasterising | yes |
| pygame-ce | Window, compositing, live audio | yes |
| imageio-ffmpeg | Bundled FFmpeg binary for MP4 export (a system `ffmpeg` on PATH is used first) | for export |
| rembg + onnxruntime (`requirements-ai.txt`) | AI background removal (`--bg ai`) | optional |
| opencv-python-headless 4.x (`pip install .[face]`) | Face detection for framing and detail. OpenCV 5 no longer ships the face model, so use `pip install "opencv-python-headless<5"` | optional |
| fastapi, uvicorn, python-multipart | Render service | server only |
| pytest, psutil (`requirements-dev.txt`) | Tests | dev only |

You can also install it as a package with `pip install .`, which provides a `droneshow` command. `python -m droneshow` works as well.

---

## Command line

```text
python drone_show.py [options]          (same as: python -m droneshow / droneshow)
```

| Group | Options |
|---|---|
| Input | `--photo FILE`, `--text "CAPTION"`, `--logo FILE`, `--custom-formation FILE.json/.csv/.png` |
| Show | `--quality low/medium/high/ultra`, `--drones N`, `--formations a,b,c / auto / none`, `--timeline FILE.json`, `--config FILE.json`, `--duration S`, `--fps N`, `--size WxH`, `--theme NAME/#rrggbb`, `--no-fireworks`, `--seed N` |
| Portrait | `--color PROFILE`, `--bg auto/ai/keep`, `--dark-cut 0-60`, `--invert`, `--brightness 0.2-2`, `--contrast 0-3`, `--density 0.25-2`, `--detail 0-1`, `--rotate 0/90/180/270` |
| Sound | `--no-sound`, `--mute`, `--music FILE/auto`, `--no-music`, `--master-volume`, `--music-volume`, `--effects-volume`, `--sfx CUE=FILE`, `--applause`, `--list-sounds`, `--preview-sound CUE [--preview-out FILE.wav]` |
| Output | `--export OUT.mp4`, `--export-audio OUT.wav`, `--progress-json`, `--loop`, `--loop-after S`, `--dump-timeline FILE.json` |
| About | `--about`, `--version`, `--verify-integrity` |

Run `python drone_show.py --help` for the full text.

**Live keys:** `SPACE` pause · `R` restart · `F` fullscreen · `S` screenshot · `M` mute · `+`/`-` volume · `ESC` quit.

**Exit codes:**

| Code | Meaning |
|---|---|
| 0 | OK |
| 1 | Unexpected error |
| 2 | Invalid configuration or photo |
| 3 | Integrity check failed |
| 4 | Export failed |
| 5 | Audio error |

Examples:

```powershell
# landscape 4K, gold theme, DNA + double sphere
python drone_show.py --photo me.jpg --quality ultra --size 3840x2160 --theme gold --formations helix,double_sphere --export 4k.mp4
# your own music, louder effects, no fireworks
python drone_show.py --photo me.jpg --music song.mp3 --effects-volume 1 --no-fireworks --export show.mp4
# listen to one cue
python drone_show.py --preview-sound firework_burst
```

---

## Video export

`--export out.mp4` renders offline at the exact frame rate (no dropped frames), using these steps:

1. Frames are composited into a ring of three RGBX buffers and piped to FFmpeg without copying (`libx264`, `yuv420p`, preset and CRF from the quality preset).
2. While the frames render, the soundtrack is synthesized in a separate thread to the same frame-accurate length.
3. FFmpeg muxes AAC 192 kbps audio, applies `+faststart`, and writes title, artist, author, copyright, comment and encoder tags.

| Preset | Default size | Drones | x264 |
|---|---|---|---|
| low | 540×960 | 3,000 | veryfast, CRF 23 |
| medium | 720×1280 | 5,000 | faster, CRF 20 |
| high | 1080×1920 | 7,000 | medium, CRF 18 |
| ultra | 2160×3840 | 12,000 | slow, CRF 16 |

FFmpeg is looked up on `PATH` first, then in the `imageio-ffmpeg` package. If neither exists, export stops with exit code 4 and a clear message.

---

## Sound

All built-in sounds are generated at runtime, so the repository contains no audio files. Cues:

| Cue | When |
|---|---|
| `startup` | Intro: motors spin up |
| `takeoff` | Swarm lifts off |
| `buzz` | Swarm hum while drones fly |
| `riser` | Builds into the sphere and the reveal |
| `wind` | Vortex |
| `impact` | Sphere locks in |
| `transform` | Every formation change |
| `sparkle` | Portrait sparkles |
| `whoosh` | Fast transitions |
| `firework_launch` | Each shell launch, panned to its position |
| `firework_burst` | Each shell burst, panned to its position |
| `ambience` | Night ambience |
| `music` | The score |
| `reveal` | Final reveal |
| `applause` | Optional applause |

- **Music:** an original procedural score (A minor → A major at the reveal, at the timeline's BPM). Its intensity follows the show phases.
- **Mixing:**
  - stems are exactly `round(duration × sample_rate)` samples long;
  - music and effects buses have their own volumes;
  - master fade-in is 0.4 s and fade-out is up to 1.5 s;
  - a soft-knee limiter prevents clipping;
  - per-cue overlap limits stop, for example, 30 bursts from stacking.
- **Custom audio:** `--music song.mp3` replaces the score; it is looped or trimmed and faded to the show. `--sfx impact=boom.wav` replaces one cue. Unreadable files fall back to the built-in sound with a warning.
- **Live playback** uses dedicated `pygame.mixer` Channels (music, effects, preview). The soundtrack is rendered *before* the show starts, behind a progress screen, so picture and sound start together at 0:00 and stay in sync after pauses. If no audio device exists, the show runs silently and says so.
- **Speed and cache:** cues render in parallel threads (about 5 s for a 43 s show). The finished soundtrack is cached per show in `%LOCALAPPDATA%\droneshow\audio` (or `~/.cache/droneshow/audio`; override with `DRONESHOW_CACHE_DIR`), keeping the 4 most recent. Running the same show again starts in about 2 s. The cache is only an optimisation; if it can't be read or written, the soundtrack is rendered normally.

Only use music you have the rights to. No commercial music or sound effects are bundled.

---

## Timeline

Classic 33 s show (`--formations none`); the command-line default adds a double sphere and a heart (43 s). The timeline is scaled when you pass `--duration`, and each extra formation adds 5 s before the portrait.

| Time | Phase |
|---|---|
| 0–3 s | Intro: drones on the ground |
| 3–7 s | Launch |
| 7–11 s | Vortex |
| 11–15 s | Sphere forming |
| 15–19 s | Rotating sphere |
| 19–24 s | Portrait forming (cascade) |
| 24–30 s | Reveal with fireworks |
| 30–33 s | Finale with optional caption |

`--dump-timeline t.json` writes the active timeline (segments, transition styles, camera keys, firework and sparkle windows, BPM). Edit it and pass it back with `--timeline t.json`. Audio cues are derived from the same timeline, so the sound follows your edits.

---

## Web app and deployment

```
 Browser (Next.js on Vercel)                          Render service (Docker host)
 ┌──────────────────────────────┐   multipart POST    ┌───────────────────────────────────┐
 │ Upload · settings · sound    │ ──────────────────▶ │ FastAPI  /v1/jobs                 │
 │ Formation presets            │   poll status       │   validates + caps every value    │
 │ Real-time Canvas preview     │ ◀────────────────── │ SQLite job queue (persistent)     │
 │ Progress · cancel · download │   MP4 (or 302 to    │ Worker → python -m droneshow      │
 └──────────────────────────────┘   presigned URL)    │        --export --progress-json   │
                                                       │ FFmpeg (H.264 + AAC)              │
                                                       │ Storage: local disk or S3/R2/MinIO│
                                                       └───────────────────────────────────┘
```

**Why the renderer is not on Vercel.** Vercel functions are a poor fit for rendering:

- Request bodies are limited to 4.5 MB, so phone photos often exceed it.
- Maximum duration is 300 s on Hobby and up to 800 s on Pro (Fluid compute). A 1080p, 60 s render with audio can take longer.
- The Python bundle limit is 500 MB.
- There is no persistent worker or local disk between invocations.

Sources:
- [Vercel function limitations](https://vercel.com/docs/functions/limitations)
- [Bypassing the 4.5 MB body limit](https://vercel.com/kb/guide/how-to-bypass-vercel-body-size-limit-serverless-functions)

So the site on Vercel is entirely static. The browser uploads directly to the render service, which runs as a long-lived container with FFmpeg, a durable SQLite queue and object storage. The two deploy independently.

**Run everything locally (free):**

```powershell
pip install -r requirements-dev.txt
python -m uvicorn droneshow_server.app:app --app-dir server --port 8000
```

```powershell
cd web; npm install; copy .env.example .env.local; npm run dev
```

Or start both with `docker compose up --build`.

**Render service API**

| Method | Path | Description |
|---|---|---|
| GET | `/health` | Liveness |
| GET | `/v1/meta` | Limits, formations, sound cues, about |
| POST | `/v1/jobs` | Multipart form: `photo` plus optional `logo`, `custom_formation`, `music`; `config` is a JSON ShowConfig |
| GET | `/v1/jobs/{id}` | Status, progress, stage, queue position, `video_url` |
| GET | `/v1/jobs/{id}/video` | MP4 (or a redirect to a presigned URL) |
| DELETE | `/v1/jobs/{id}` | Cancel or delete |
| GET | `/v1/sounds/{cue}.wav` | Sound preview |

**Server environment** (all optional; no secrets are hard-coded):

| Variable | Default | |
|---|---|---|
| `DRONESHOW_DATA_DIR` | `server/data` | Queue database, uploads, videos |
| `DRONESHOW_CORS_ORIGINS` | `http://localhost:3000` | Comma-separated front-end origins |
| `DRONESHOW_MAX_UPLOAD_MB` | 15 | Per file |
| `DRONESHOW_MAX_DRONES` / `_MAX_DURATION` / `_MAX_LONG_SIDE` / `_MAX_FPS` | 12000 / 60 / 1920 / 60 | Caps applied to every job |
| `DRONESHOW_WORKERS` | 1 | Concurrent renders |
| `DRONESHOW_JOB_TIMEOUT` / `_JOB_TTL_HOURS` | 1800 / 24 | Kill slow jobs; delete old files |
| `DRONESHOW_MAX_ACTIVE_PER_CLIENT` | 2 | Plus 20 submissions per hour per client |
| `DRONESHOW_STORAGE` | `local` | `s3` for S3-compatible storage (Cloudflare R2, AWS S3, MinIO) |
| `DRONESHOW_S3_BUCKET`, `_S3_ENDPOINT_URL`, `_S3_REGION`, `_S3_URL_TTL` | | With `s3`; credentials come from the standard `AWS_*` variables |

**Deploying**
- **Render service:** any Docker host. `render.yaml` is a Render.com blueprint with a persistent disk; Fly.io, Railway or a VPS also work. Build `server/Dockerfile` from the repository root.
- **Front end:** in Vercel, set Root Directory to `web` and `NEXT_PUBLIC_RENDER_API_URL` to the service URL. Then set `DRONESHOW_CORS_ORIGINS` on the service to the Vercel domain. See [web/README.md](web/README.md).

---

## Architecture

```
droneshow/
  cli.py            argument parsing, modes, exit codes, JSON progress
  config.py         ShowConfig / AudioConfig / quality presets / validation
  about.py          ownership and MP4 metadata
  integrity.py      SHA-256 manifest check of packaged assets
  photo.py          discovery, safe loading, preprocessing, subject mask, face region
  portrait.py       tone, edges, dithered lattice, colour profiles, 3-D relief
  shapes2d.py       text / mask / image rasterising helpers
  formations.py     every formation (fixed N slots, hidden spare drones)
  timeline.py       segments, phases, camera keys, windows, JSON load/save
  choreography.py   assignment matching + Bézier transitions
  fireworks.py      analytic shells, styles, event list for audio
  camera.py         camera path + projector
  scene.py          sky, stars, skyline (pre-rendered once)
  renderer.py       splatting, trails, bloom, compositing (zero-copy NumPy ↔ pygame)
  show.py           puts it together: Show.frame(t)
  live.py           real-time loop, clock, adaptive quality
  export.py         FFmpeg pipeline, mux, probe
  audio/            dsp, synth (cues), music, engine (cue sheet + mix), io, live channels
  assets/           logo.png, NOTICE.txt, MANIFEST.json
server/             FastAPI render service, job queue, storage, Dockerfile
web/                Next.js front end + TypeScript preview engine
tests/              pytest suite
drone_show.py       backwards-compatible entry point
```

`Show.frame(t)` is a pure function of time: formations, transitions, fireworks and the camera are all closed-form. This is what makes seeking, deterministic exports and the audio cue sheet possible.

---

## Performance

I profiled the original single-file version before changing anything. At 1080×1920 it spent about **94 ms per frame**, mostly on full-frame NumPy passes: a lookup table, re-zeroing buffers, and `np.maximum` over the whole image.

The new renderer:
- works in place on pygame surfaces that share memory with NumPy (no per-frame full-frame allocations);
- splats only the pixels drones touch;
- decays trails with a single SDL blend;
- computes bloom at 1/4 and 1/16 resolution;
- caches the sky and skyline.

Measured on the development machine (CPU only):

| Scenario | Result |
|---|---|
| 1080×1920, 7,000 drones, High | ~25–45 ms/frame (vs ~94 ms before) |
| 33 s show, 720×1280, Medium, with audio → MP4 | ~26 s total (≈45 fps render) |
| 20 s show, 720×1280, Low, 24 fps, via the web app and render service | ~10 s from click to playable video |

In the live window, `AdaptiveQuality` lowers bloom and splat taps when frames run slow and restores them when there is headroom.

**Why no GPU path:** a GPU backend (ModernGL or CUDA) would add a driver-dependent dependency that breaks on headless servers and CPU-only machines. The CPU path already exports faster than real time at Medium.

---

## Tests

```powershell
pip install -r requirements-dev.txt
python -m pytest -q
```

The suite covers:
- **Engine:** photo discovery and explicit selection; invalid, corrupt, tiny and huge images; supported formats and EXIF orientation; preprocessing; background-removal fallbacks; portrait accuracy; zero and low drone counts; finite positions in every phase; all transitions; firework lifecycle and determinism.
- **Audio:** init failure, missing and invalid files, exact duration, clipping, overlap limits, determinism.
- **Export:** MP4 export with probe of streams, durations and metadata; FFmpeg missing; invalid resolution, FPS and duration.
- **CLI:** every mode and exit code; restart and pause clock; memory stability; a performance budget (`DRONESHOW_PERF_MS`, default 120 ms).
- **Render service:** validation, caps, limits, path safety, the full job lifecycle with a real render, cancel, and sound previews.

Export tests are skipped (not failed) when FFmpeg is unavailable. CI (`.github/workflows/ci.yml`) runs the suite on Linux (Python 3.10, 3.12, 3.13) and Windows, runs a CLI smoke export, and lints, type-checks and builds the web app.

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `No photo found` | Pass `--photo path`, or put a JPG/PNG/WEBP/BMP in the folder. |
| `FFmpeg not found` | `pip install imageio-ffmpeg` or install FFmpeg and add it to PATH. |
| No sound in the live window | No audio device or the mixer failed to start. The show continues silently, and the reason is printed. Export still includes audio. |
| Background not removed | Use a plain backdrop, try `--bg ai` (needs `requirements-ai.txt`), or `--invert` for a dark subject on a light background. |
| Face looks noisy or blotchy | Raise `--detail`, lower `--dark-cut`, or use a sharper, evenly lit photo. More drones help only up to the readable-spacing limit. |
| Live window is slow | Use `--quality low` or `medium`, or fewer `--drones`. Adaptive quality also steps in automatically. |
| `Integrity check failed` | A packaged asset under `droneshow/assets/` is missing or changed. Reinstall, or after an intentional change run `python -m droneshow.integrity build`. |
| Web app shows “No render service configured” | Set `NEXT_PUBLIC_RENDER_API_URL` and restart `npm run dev`. |
| Browser shows a CORS error | Add the site's origin to `DRONESHOW_CORS_ORIGINS` on the service. |
| Render fails with HTTP 413 / 422 | The file is too large, or a value is above the service caps. The message says which. |

---

## Copyright and licence

Copyright (c) 2026 Sameer Ahmad Ansari. Developed by Sameer Ahmad. All rights reserved.

Drone Show is proprietary software; see [LICENSE](LICENSE), [COPYRIGHT](COPYRIGHT) and [NOTICE](NOTICE). The source code, emblem, synthesized music and sound design are original works. Third-party libraries keep their own licences (listed in NOTICE).

Copyright notices, the About screen and MP4 metadata identify the author. They are legal notices, not technical locks: they can be edited out of a copy, and removing them does not change who owns the work. The integrity check only confirms that packaged assets are present and intact, so the program can fail with a clear message instead of a confusing one. It does not phone home, disable features or punish edits.
