# Google Colab production: McDonald's Short

The committed project package and `notebooks/colab_mcdonalds_short.ipynb` are
project-specific. They reuse the repository's existing Blender CLI renderer and
locked `characters/rick.js`; the only renderer addition is a project-owned
`parts/e_mcdonalds.py` extension copied into the working Blender package by the
notebook. `RENDER_BLENDER.bat`, `characters/rick.js`, and the renderer parts are
not edited.

## What you need

- A Google account with Drive and Colab access. Select a T4 GPU runtime; GPU
  availability and session limits depend on Google's current free-tier policy.
- Your GitHub repository URL and branch. The notebook defaults to
  `Uma-mahesh69/ricksclips-animation-engine`, `main`; no GitHub token is needed
  while the fork is public.
- A voice recording in English (free and integrated), or ElevenLabs API key and
  voice ID if you explicitly select paid TTS. The paid path displays the
  repository's approximate character credit cost and asks for an interactive
  confirmation before its one-take call.
- One newly licensed music track and licensed SFX files you are allowed to use.
  Add them to the Drive project's `Raw/audio` directory and edit
  `sfx_cues.json`. The repository does not bundle these media assets.
- No local GPU, Docker, or Windows computer is needed for the Colab render.

The notebook installs Blender 3.6.18 (the existing renderer uses Blender's
`BLENDER_EEVEE` and `scene.eevee` API), Node.js 20.18.1 (for the pinned
Playwright release), Playwright/Chromium, FFmpeg, Faster-Whisper, NumPy,
SoundFile, and Pillow. Whisper runs on CPU; Blender uses the selected Colab GPU
for the existing EEVEE scene pipeline.

## Run order

1. Open the notebook in Colab, choose **Runtime → Change runtime type → T4 GPU**,
   then run the Drive and repository cells. It clones or fast-forwards the
   configured fork's branch to its latest commit.
2. Read `Raw/script.txt` and `SOURCES.md`. The script is a sourced draft; the
   historical attribution and the company's current property/franchise
   disclosures need manual verification. The development session could not
   retrieve those sources, so no factual verification is claimed. Check current
   YouTube results for copycat saturation before publication.
3. Generate and review the new-cast design sheet. Enter the notebook's cast
   approval only after reviewing it. The next production cell also requires
   explicit confirmation that you checked the script's sources.
4. Record the approved script and place the audio in `Raw/voice.wav` (or
   `Raw/voice.mp3`), or change the notebook's `VOICE_MODE` to `elevenlabs`.
   Upload a self-recording for the free path. The default does not call any TTS
   service.
5. Run voice tightening, CPU word-level timing, and caption generation. Listen
   to the full narration and inspect/fix `Claude/audio/words.json` and the
   caption spelling before continuing.
6. Put a new, licensed music track and SFX files in `Raw/audio/`. Create cue
   entries with start times in seconds and gains near `-12 dB`; target about
   eight SFX hits per ten seconds. The mixer targets music 20 dB below voice,
   voice compression around 3:1, and a -14 LUFS / -2 dBTP master. It uses
   FFmpeg's two-pass `loudnorm`.
7. Export the browser-authored character cards and per-frame story data, build
   the existing Blender scene plus the project extension, then render the
   complete 45-50 second moving preview at half resolution. Preview frames,
   logs, source timing and checkpoints are saved to Drive.
8. The notebook assembles an MP4 with the same 0.4 screen-blend glow and ASS
   captions as `blender/RENDER_BLENDER.bat`, then runs:

   ```text
   python3 tools/study/qa_motion.py <preview.mp4>
   ```

   Do not render full resolution unless QA passes. If it fails, revise the
   story actions/camera and rerun the preview.
9. The 1080x1920 EEVEE render is a separate, opt-in notebook cell requiring you
   to type an explicit confirmation. It renders frame chunks, mirrors completed
   frames to Drive, restores valid frames after a runtime disconnect, and
   assembles a uniquely named MP4 in `Rendered`.

All rendering runs in Colab, never in the GitHub agent session. The notebook
does not estimate render speed; measure a real preview chunk in Colab first.

## Source-verified renderer interfaces

The notebook follows repository interfaces:

- `python3 tools/build_toon.py projects/mcdonalds-burger-company`
- `python3 build.py` from the staged `blender/` directory
- `node export.mjs data` from that directory
- `blender -b -P scene.py -- --data data --out frames --frames 0-N --engine EEVEE --samples 16 --resume`
- `tools/tighten_voice.py`, `tools/timing.py`, `tools/captions.py`, and
  `tools/study/qa_motion.py`

`tools/new_project.py` is intentionally not called: it scaffolds a Three.js
project, while this package targets the existing Blender scene exporter.
`RENDER_BLENDER.bat` is not used because it searches Windows installation
paths and uses Windows batch syntax. The notebook calls the cross-platform
`scene.py` CLI directly.
