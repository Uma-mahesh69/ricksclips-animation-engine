# McDonald's Isn't Really a Burger Company

Project package for a 45-50 second, 9:16 Ricks Clips-style Short. The existing
Blender renderer and `characters/rick.js` are reused unchanged; this project adds
its own story adapter, cast, and 3D sets.

## Status

- Script and storyboard are a sourced draft, not a historically fact-checked final.
- The cast sheet is generated in Colab from the repository's locked Rick renderer.
  Review it before rendering the preview.
- No narration, music, or sound-effect files are included. Use a self-recorded
  voice (free), and add newly licensed music/SFX from your own collection.
- No API is called and no video is rendered by the GitHub development session.

## Package layout

- `script.txt`: narration draft.
- `SOURCES.md`: source links and claims that need checking.
- `mcdonalds_cast.js`: new character designs using the existing character API.
- `web/story.js`: timed character, camera, and shot adapter consumed by
  `blender/web/export_page.js`.
- `web/cast_sheet.html`: cast design sheet using `characters/rick.js`.
- `parts/e_mcdonalds.py`: project-only 3D sets, props, animation, lighting, and FX.
- `audio/sfx_cues.json`: editable cue list; audio itself is not bundled.

## Colab workflow

Open `notebooks/colab_mcdonalds_short.ipynb` in Colab, select a T4 GPU runtime,
and run the cells in order. The notebook stages this project with the existing
Blender renderer, renders a full-length low-resolution preview, assembles it with
voice/captions/audio, then runs `tools/study/qa_motion.py`. Full-resolution
rendering is a separate, opt-in notebook cell and is not started automatically.

Keep the project's `Raw`, `Claude`, and `Rendered` folders in Google Drive.
The notebook checkpoints rendered frames to Drive after each chunk and can
restore them after a Colab disconnect.
