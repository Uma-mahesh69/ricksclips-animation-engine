# Automated Google Colab production: McDonald's Short

The production notebook is designed for **Runtime → Run all**:

<https://colab.research.google.com/github/Uma-mahesh69/ricksclips-animation-engine/blob/main/notebooks/colab_mcdonalds_short.ipynb>

It uses the repository's existing browser story exporter and Blender EEVEE
renderer. It does not replace 3D animation with stills. The project-only
`parts/e_mcdonalds.py` extension is staged in a working copy; locked renderer
files and `characters/rick.js` are not modified.

## One-time setup

1. In Colab, select **Runtime → Change runtime type → T4 GPU**.
2. Open **Secrets** in the Colab sidebar, create `ELEVEN_API_KEY`, and enable
   notebook access. Never put the key in the notebook or repository.
3. On the first run, authorize Google Drive when Google presents its OAuth
   dialog. Colab requires this account-level authorization; code cannot safely
   bypass it. Later sessions may still require reauthorization.
4. Put a fresh, licensed `music.mp3`, `sfx_cues.json`, all cue-referenced SFX
   files, and `LICENSES.txt` in:

   `MyDrive/Projects/McDonalds-Not-Really-a-Burger-Company/Raw/audio/`

   The manifest must include a line for every media filename:

   ```text
   music.mp3 | https://source.example/track | License name and permitted use
   whoosh.wav | https://source.example/whoosh | License name and permitted use
   ```

   Replace the example with the real source and rights. The notebook verifies
   that files, cue entries and declarations exist; it cannot legally certify
   the license. The project requires at least 35 SFX cue entries for its maximum
   50-second duration. The repository intentionally ships no audio files or
   license declarations.

## Configure and run

All production settings are in the notebook's first code cell. Defaults select
ElevenLabs voice `CwhRBWXzGAHq8TQ4Fs17`, retrieve `ELEVEN_API_KEY` from Colab
Secrets, and set a cumulative 1200-credit limit. The script is the committed
`projects/mcdonalds-burger-company/script.txt`; every run synchronizes it to
Drive's `Raw/script.txt` so an old Drive edit cannot silently take precedence.
Before narration, the notebook prints the exact active script path, character
count, spoken-word count and approximate duration.

With the one-time setup complete, choose **Runtime → Run all**. The workflow
mounts Drive, pulls `main`, installs Blender 3.6.18 and runtime dependencies,
checks the T4, renders/saves the cast sheet, retrieves the SEC annual filing for
a factual-source report, and checks licensed-audio declarations before making
any paid TTS request. It then generates or reuses narration, tightens it without
clipping words, creates word timings/captions and the audio mix, exports
character cards/story frames, and builds the existing Blender scene.

The full 540×960 moving preview is rendered first. Frames are checkpointed to
Drive after each 90-frame chunk; on rerun, valid Drive frames are restored and
only missing/invalid frames are rendered. The preview MP4, all shot-middle
stills in a contact sheet, source report, narration, captions, audio, data and
logs are saved under the project's `Claude` folder. The repository's
`tools/study/qa_motion.py` must pass before any full-resolution rendering. If it
fails, or any other technical gate fails, execution stops and no final render
starts. If it passes, `AUTO_FULL_RENDER=True` starts the 1080×1920 render and
assembles a uniquely named MP4 in `Rendered`.

## ElevenLabs cost and restart behavior

The existing `tools/tts.py` estimates one v3 credit per script character. The
notebook reserves the exact character count (including delivery tags) in
`Claude/audio/elevenlabs_credit_ledger.json` **before** each request. The
reservation is cumulative and survives runtime disconnects. If adding a
request would exceed `MAX_ELEVENLABS_CREDITS`, it fails before contacting the
API. An incomplete/ambiguous prior attempt is not retried automatically, to
avoid accidentally paying twice.

Valid narration is keyed by the active script hash and reused after a
disconnect. If the measured tightened narration exceeds 50 seconds, the
notebook applies its single bounded script trim and retries only if the
cumulative credit reservation still fits the limit. It never makes a third
take; if the shortened narration still misses the 45–50-second range, it stops.
The normal path makes one TTS request. `AUTO_APPROVE=True` removes the typed
spend confirmation: it is explicit authorization to make the configured
request within the stated cap.

## What remains account-owner controlled

- T4 availability, Colab/Drive OAuth and Colab Secret access are controlled by
  Google; the first Drive mount may pause Run all for Google authorization.
- The API key must be active and have sufficient account credits. The notebook
  does not print, save, or commit it.
- You must supply actual licensed music/SFX and accurate source/license
  declarations. Missing or incomplete files stop the run; license validity
  itself is not automatically certified.
- The SEC source check writes `Claude/fact_check_report.md`. It reports the
  filing and evidence excerpts and blocks paid narration if the source cannot
  be retrieved or the expected franchise/lease/rent/royalty terms are absent.
  Keyword evidence is not a claim that every location uses the same
  arrangement. The script avoids a named historical attribution; any claim
  not supported by the report must be revised before production.
- The motion QA result, frame completeness, Blender success, audio duration,
  output validity and credit limit remain hard gates. Automation does not
  override them.

## Verification boundary

The notebook/helper syntax, configuration, core validation and recovery logic
are tested in the repository session. This session cannot authenticate to
Google Colab/Drive, access the user's Colab Secret, legally verify supplied
audio licenses, or run the T4 render. Therefore a successful fresh-Colab
Run-all execution and an actual preview QA pass cannot be claimed until you run
it in your Colab account.
