import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import colab_production as production


ROOT = Path(__file__).resolve().parents[1]


class ProductionNotebookTests(unittest.TestCase):
    def test_notebook_has_one_central_config_and_no_typed_prompts(self):
        notebook = json.loads((ROOT / "notebooks/colab_mcdonalds_short.ipynb").read_text())
        code = [
            "".join(cell["source"])
            for cell in notebook["cells"]
            if cell["cell_type"] == "code"
        ]
        self.assertIn('VOICE_MODE = "elevenlabs"', code[0])
        self.assertIn('ELEVENLABS_VOICE_ID = "CwhRBWXzGAHq8TQ4Fs17"', code[0])
        self.assertIn("MAX_ELEVENLABS_CREDITS = 1200", code[0])
        self.assertIn("AUTO_FULL_RENDER = True", code[0])
        self.assertNotIn("input(", "\n".join(code))
        self.assertNotIn("ELEVEN_API_KEY =", "\n".join(code))
        self.assertIn("from tools.colab_production import run_pipeline", code[1])

    def test_script_fits_word_and_duration_target(self):
        script = (ROOT / "projects/mcdonalds-burger-company/script.txt").read_text()
        metrics = production.validate_script(script)
        self.assertEqual(metrics["words"], 168)
        self.assertGreaterEqual(metrics["estimated_seconds"], 45)
        self.assertLessEqual(metrics["estimated_seconds"], 50)
        shortened = production._shorten_script(script)
        self.assertIsNotNone(shortened)
        self.assertGreaterEqual(len(production._script_words(shortened)), 145)

    def test_drive_script_sync_replaces_stale_edits_and_preserves_auto_trim(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            project, raw, claude = root / "project", root / "Raw", root / "Claude"
            for directory in (project, raw, claude):
                directory.mkdir()
            canonical = "[quick] committed narration\n"
            (project / "script.txt").write_text(canonical)
            script, state_path = production._sync_authoritative_script(project, raw, claude)
            script.write_text("stale Drive copy")
            production._sync_authoritative_script(project, raw, claude)
            self.assertEqual(script.read_text(), canonical)

            shortened = "[quick] bounded shortened narration\n"
            script.write_text(shortened)
            production._write_json(state_path, {
                "canonical_sha256": production._script_hash(canonical),
                "active_sha256": production._script_hash(shortened),
            })
            production._sync_authoritative_script(project, raw, claude)
            self.assertEqual(script.read_text(), shortened)

    def test_source_report_records_evidence_and_unverified_failures(self):
        submissions = {
            "filings": {
                "recent": {
                    "form": ["10-K"],
                    "accessionNumber": ["0000063908-26-000001"],
                    "primaryDocument": ["annual.htm"],
                }
            }
        }
        filing = (
            "<p>Franchisees operate restaurants.</p>"
            "<p>The company leases locations to franchisees.</p>"
            "<p>Revenue includes rent and royalties from franchise operations.</p>"
        )

        def good_fetch(url):
            return (json.dumps(submissions), url) if "submissions" in url else (filing, url)

        with tempfile.TemporaryDirectory() as temp:
            report = Path(temp) / "fact-check.md"
            with patch.object(production, "_fetch", side_effect=good_fetch):
                production._verify_sources(ROOT / "projects/mcdonalds-burger-company/script.txt", report)
            self.assertEqual(report.read_text().count("SOURCE_TERMS_FOUND"), 3)
            with patch.object(
                production, "_fetch", side_effect=AssertionError("cached report should be reused")
            ):
                production._verify_sources(
                    ROOT / "projects/mcdonalds-burger-company/script.txt", report
                )

            blocked_report = Path(temp) / "blocked.md"
            with patch.object(production, "_fetch", side_effect=OSError("offline")):
                with self.assertRaises(production.ProductionGateError):
                    production._verify_sources(
                        ROOT / "projects/mcdonalds-burger-company/script.txt",
                        blocked_report,
                    )
            self.assertIn("UNVERIFIED", blocked_report.read_text())

    def test_elevenlabs_cache_and_budget_prevent_duplicate_requests(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            audio_dir = root / "audio"
            script_path = root / "script.txt"
            script_path.write_text("fixture")
            config = {
                "MAX_ELEVENLABS_CREDITS": 1200,
                "ELEVENLABS_VOICE_ID": "configured-voice",
                "REPO": ROOT,
            }

            def fake_run(command, **_kwargs):
                Path(command[3]).write_bytes(b"synthetic audio fixture")

            with patch.object(production, "_valid_media", side_effect=lambda path, **_: Path(path).is_file()):
                with patch.object(production, "_run", side_effect=fake_run) as run:
                    voice = production._generate_or_reuse_voice(
                        script_path, "x" * 100, "script-hash", config, audio_dir, "secret"
                    )
                    again = production._generate_or_reuse_voice(
                        script_path, "x" * 100, "script-hash", config, audio_dir, "secret"
                    )
                    self.assertEqual(voice, again)
                    self.assertEqual(run.call_count, 1)

                ledger_path = audio_dir / "elevenlabs_credit_ledger.json"
                production._write_json(ledger_path, {
                    "attempts": [{"estimated_credits": 1190, "script_sha256": "old"}]
                })
                with patch.object(
                    production, "_run", side_effect=AssertionError("request must not run")
                ):
                    with self.assertRaisesRegex(production.ProductionGateError, "budget would be exceeded"):
                        production._generate_or_reuse_voice(
                            script_path, "y" * 20, "another-hash", config, audio_dir, "secret"
                        )

    def test_audio_assets_require_declared_licenses_and_a_full_sfx_timeline(self):
        with tempfile.TemporaryDirectory() as temp:
            audio = Path(temp)
            (audio / "music.mp3").write_bytes(b"music fixture")
            (audio / "hit.wav").write_bytes(b"sfx fixture")
            cues = [{"file": "hit.wav", "start": i, "gain_db": -12} for i in range(35)]
            (audio / "sfx_cues.json").write_text(json.dumps({"cues": cues}))
            (audio / "LICENSES.txt").write_text(
                "music.mp3 | https://example.invalid/music | fixture license\n"
                "hit.wav | https://example.invalid/sfx | fixture license\n"
            )
            with patch.object(
                production, "_valid_media", side_effect=lambda path, **_: Path(path).is_file()
            ):
                music, cues_path, data, licenses = production._validate_license_assets(
                    audio, 50, 45
                )
                self.assertEqual(len(data["cues"]), 35)
                self.assertEqual(len(licenses), 2)
                with self.assertRaisesRegex(production.ProductionGateError, "must start before"):
                    (audio / "sfx_cues.json").write_text(json.dumps({
                        "cues": cues[:-1] + [{"file": "hit.wav", "start": 46, "gain_db": -12}]
                    }))
                    production._validate_license_assets(audio, 50, 45)

    def test_music_reuse_is_allowed_only_for_the_same_script(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            music = root / "music.mp3"
            music.write_bytes(b"music fixture")
            music_hash = production._sha256(music)
            log = root / "music_log.csv"
            log.write_text(
                "date,filename,sha256,script_sha256,build_id\n"
                f"2026-01-01,music.mp3,{music_hash},script-one,build-one\n"
            )
            self.assertEqual(
                production._check_music_reuse(log, music, "script-one"),
                music_hash,
            )
            with self.assertRaisesRegex(production.ProductionGateError, "fresh track"):
                production._check_music_reuse(log, music, "script-two")

    def test_render_resume_restores_checkpoint_without_rendering_again(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            drive_run = root / "drive"
            blender_work = root / "blender"
            blender_work.mkdir()
            config = {
                "BLENDER_BIN": "test-blender",
                "BLENDER_WORK": blender_work,
                "DATA_DIR": root / "data",
                "PREVIEW_RESOLUTION": (540, 960),
                "FINAL_RESOLUTION": (1080, 1920),
            }

            class FinishedProcess:
                stdout = ()

                def wait(self):
                    return 0

            def fake_popen(command, **_kwargs):
                output = Path(command[command.index("--out") + 1])
                output.mkdir(parents=True, exist_ok=True)
                start, end = map(int, command[command.index("--frames") + 1].split("-"))
                for frame in range(start, end + 1):
                    (output / f"f{frame:04d}.jpg").write_bytes(b"frame fixture")
                return FinishedProcess()

            valid_fixture = lambda path, _resolution=None: Path(path).is_file()
            with patch.object(production, "_valid_jpeg", side_effect=valid_fixture):
                with patch("subprocess.Popen", side_effect=fake_popen):
                    frame_dir, _ = production._render_chunks(
                        config, {"frames": 3}, root / "work", drive_run, 0.5, 8, "preview"
                    )
                shutil.rmtree(frame_dir)
                with patch(
                    "subprocess.Popen",
                    side_effect=AssertionError("all frames should restore from Drive"),
                ):
                    restored, _ = production._render_chunks(
                        config, {"frames": 3}, root / "work", drive_run, 0.5, 8, "preview"
                    )
            self.assertTrue(all((restored / f"f{frame:04d}.jpg").is_file() for frame in range(3)))


if __name__ == "__main__":
    unittest.main()
