# McDonald's Isn't Really a Burger Company

Project package for a 45-50 second, 9:16 Ricks Clips-style Short. The existing
Blender renderer and `characters/rick.js` are reused unchanged; this project adds
its own story adapter, cast, and 3D sets.

## Status

- `script.txt` is the authoritative 168-word narration draft. Colab prints its
  exact path, count and estimated duration, then checks the latest SEC annual
  report and saves an evidence report before paid narration.
- The cast sheet is generated in Colab from the repository's locked Rick renderer.
- Music and sound-effect files are not included. Supply licensed files and
  accurate source/license declarations in Drive before running the notebook.
- The GitHub development session does not call ElevenLabs or render video.

## Package layout

- `script.txt`: single source-of-truth narration draft.
- `SOURCES.md`: source links and verification scope.
- `mcdonalds_cast.js`: new character designs using the existing character API.
- `web/story.js`: timed character, camera, and shot adapter consumed by
  `blender/web/export_page.js`.
- `web/cast_sheet.html`: cast design sheet using `characters/rick.js`.
- `parts/e_mcdonalds.py`: project-only 3D sets, props, animation, lighting, and FX.
- `audio/sfx_cues.json`: editable cue list; audio itself is not bundled.

## Colab workflow

Open `notebooks/colab_mcdonalds_short.ipynb`, set up the T4, Drive authorization,
and Colab Secret `ELEVEN_API_KEY`, then use **Runtime → Run all**. Add licensed
`music.mp3`, `sfx_cues.json`, cue files and `LICENSES.txt` to the Drive project's
`Raw/audio` directory first. The notebook uses the SEC report gate, guarded
ElevenLabs credit ledger, resumable frame checkpoints and automatic preview QA.
Full-resolution rendering starts automatically only after the complete preview
passes `tools/study/qa_motion.py`.

Keep the project's `Raw`, `Claude`, and `Rendered` folders in Google Drive.
The exact Run-all requirements, license manifest format, credit accounting and
remaining account-owner actions are in `docs/GOOGLE_COLAB_PRODUCTION.md`.
