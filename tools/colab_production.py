#!/usr/bin/env python3
"""Run the McDonald's Short production workflow inside Google Colab."""
from __future__ import annotations

import contextlib
import difflib
import hashlib
import html.parser
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from threading import Thread
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer


FPS = 30
CHUNK_SIZE = 90
BLENDER_VERSION = "3.6.18"
NODE_VERSION = "v20.18.1"
PLAYWRIGHT_VERSION = "1.49.1"
MIN_SCRIPT_WORDS = 145
MAX_SCRIPT_WORDS = 250


class ProductionGateError(RuntimeError):
    """A required production precondition failed."""


class _TextExtractor(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


class _Tee:
    def __init__(self, original, path):
        self.original = original
        self.log = path.open("a", encoding="utf-8", buffering=1)

    def write(self, text):
        self.original.write(text)
        self.log.write(text)

    def flush(self):
        self.original.flush()
        self.log.flush()


def _run(command, **kwargs):
    return subprocess.run(command, check=True, **kwargs)


def _sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _script_words(text):
    narration = re.sub(r"\[[^]]+\]", "", text)
    return re.findall(r"\b[\w’'-]+\b", narration, flags=re.UNICODE)


def _script_hash(text):
    return hashlib.sha256(text.strip().encode("utf-8")).hexdigest()


def _valid_media(path, minimum_seconds=0.1):
    path = Path(path)
    if not path.is_file() or path.stat().st_size == 0:
        return False
    probe = subprocess.run(
        [
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    try:
        return probe.returncode == 0 and float(probe.stdout.strip()) >= minimum_seconds
    except ValueError:
        return False


def _duration(path):
    if not _valid_media(path):
        raise ProductionGateError(f"Missing, invalid, or empty audio file: {path}")
    return float(subprocess.check_output(
        [
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(path),
        ],
        text=True,
    ).strip())


def _valid_video(path, resolution, minimum_seconds):
    if not _valid_media(path, minimum_seconds=minimum_seconds):
        return False
    probe = subprocess.run(
        [
            "ffprobe", "-v", "error", "-show_entries",
            "stream=codec_type,width,height", "-of", "json", str(path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if probe.returncode:
        return False
    try:
        streams = json.loads(probe.stdout)["streams"]
    except (KeyError, json.JSONDecodeError):
        return False
    videos = [stream for stream in streams if stream.get("codec_type") == "video"]
    audios = [stream for stream in streams if stream.get("codec_type") == "audio"]
    if (
        len(videos) != 1
        or not audios
        or (videos[0].get("width"), videos[0].get("height")) != tuple(resolution)
    ):
        return False
    decode = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(path), "-f", "null", "-"],
        capture_output=True,
        text=True,
        check=False,
    )
    return decode.returncode == 0


def _hash_tree_inputs(paths, commit):
    digest = hashlib.sha256(commit.encode("utf-8"))
    for path in paths:
        path = Path(path)
        digest.update(path.name.encode("utf-8"))
        digest.update(_sha256(path).encode("ascii"))
    return digest.hexdigest()[:16]


def _write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temporary.replace(path)


def _fetch(url):
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "McDonaldsShortColab/1.0 (GitHub repository production workflow)"},
    )
    with urllib.request.urlopen(request, timeout=40) as response:
        return response.read().decode("utf-8", errors="replace"), response.geturl()


def _verify_sources(script_path, report_path):
    """Fetch the cited SEC filing and report phrase-level evidence conservatively."""
    report_path = Path(report_path)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    script_text = Path(script_path).read_text(encoding="utf-8")
    script_digest = _script_hash(script_text)
    if report_path.is_file():
        cached_report = report_path.read_text(encoding="utf-8")
        if (
            f"- Script SHA-256: {script_digest}" in cached_report
            and "- Result: three source-term indicators found; not full editorial verification." in cached_report
            and cached_report.count("SOURCE_TERMS_FOUND") == 3
        ):
            print(f"Reusing SEC source report for unchanged script: {report_path}")
            return
    source_url = "https://data.sec.gov/submissions/CIK0000063908.json"
    findings = []
    try:
        submissions, submissions_url = _fetch(source_url)
        payload = json.loads(submissions)
        recent = payload["filings"]["recent"]
        row = next(
            (i for i, form in enumerate(recent["form"]) if form == "10-K"),
            None,
        )
        if row is None:
            raise ProductionGateError("SEC submissions data contains no recent annual 10-K filing.")
        accession = recent["accessionNumber"][row].replace("-", "")
        document = recent["primaryDocument"][row]
        filing_url = f"https://www.sec.gov/Archives/edgar/data/63908/{accession}/{document}"
        page, filing_url = _fetch(filing_url)
        extractor = _TextExtractor()
        extractor.feed(page)
        filing = re.sub(r"\s+", " ", " ".join(extractor.parts)).lower()
        script = script_text
        rent_hits = list(re.finditer(r"\brent\b", filing))
        royalty_hits = list(re.finditer(r"\broyalt\w*", filing))
        rent_royalty_context = None
        for rent_hit in rent_hits:
            for royalty_hit in royalty_hits:
                left, right = sorted((rent_hit.start(), royalty_hit.start()))
                if right - left <= 1500:
                    context_start = max(0, left - 500)
                    context_end = min(len(filing), right + 800)
                    context = filing[context_start:context_end]
                    if re.search(r"\b(revenue|income|earnings)\w*\b", context):
                        rent_royalty_context = context
                        break
            if rent_royalty_context:
                break
        claims = [
            (
                "The company has a franchise model.",
                bool(re.search(r"\bfranchis\w*", filing)),
                r"\bfranchis\w*",
            ),
            (
                "The annual report discusses leases/rent in connection with franchisees or restaurants.",
                bool(re.search(
                    r"(?:franchis\w*|restaurant\w?).{0,600}(?:lease\w*|rent\w*)|"
                    r"(?:lease\w*|rent\w*).{0,600}(?:franchis\w*|restaurant\w?)",
                    filing,
                )),
                r"\b(?:lease\w*|rent\w*)\b",
            ),
            (
                "Rent and royalties are both discussed as revenue sources.",
                rent_royalty_context is not None,
                None,
            ),
        ]
        for description, supported, pattern in claims:
            match = re.search(pattern, filing) if pattern else None
            excerpt = ""
            if description.startswith("Rent and royalties") and rent_royalty_context:
                excerpt = rent_royalty_context
            elif match:
                excerpt = filing[max(0, match.start() - 180):min(len(filing), match.end() + 260)]
            findings.append({
                "claim": description,
                "status": "SOURCE_TERMS_FOUND" if supported else "UNVERIFIED",
                "evidence_excerpt": excerpt,
            })
        if not script.strip():
            raise ProductionGateError("Authoritative script file is empty.")
        report = [
            "# Automated factual-source check",
            "",
            f"- Script: `{Path(script_path)}`",
            f"- Script SHA-256: {script_digest}",
            f"- Filing index: {submissions_url}",
            f"- Filing checked: {filing_url}",
            "- Result: three source-term indicators found; not full editorial verification.",
            "- Method: retrieved the latest SEC 10-K and searched for the stated concepts; excerpts are included below.",
            "- Scope: keyword evidence is not legal advice or a substitute for editorial review. This workflow does not claim that a keyword alone proves a broad or universal statement.",
            "",
        ]
        for item in findings:
            report.extend([
                f"## {item['status']}: {item['claim']}",
                "",
                f"> {item['evidence_excerpt'] or 'No matching passage was found in the retrieved filing.'}",
                "",
            ])
        report_path.write_text("\n".join(report), encoding="utf-8")
        missing = [item["claim"] for item in findings if item["status"] != "SOURCE_TERMS_FOUND"]
        if missing:
            raise ProductionGateError(
                f"Source check could not verify {len(missing)} claim(s); see {report_path}. "
                "No narration API call was made."
            )
        print(f"SEC source report saved: {report_path}")
    except Exception as error:
        if not report_path.is_file():
            report_path.write_text(
                "# Automated factual-source check\n\n"
                f"- Status: UNVERIFIED (source retrieval/check failed: {type(error).__name__}: {error})\n"
                f"- Script: `{Path(script_path)}`\n"
                "- No factual verification is claimed. Review connectivity and the cited primary sources.\n",
                encoding="utf-8",
            )
        if isinstance(error, ProductionGateError):
            raise
        raise ProductionGateError(
            f"Could not verify the cited SEC source; report saved to {report_path}. "
            "No narration API call was made."
        ) from error


def _download_runtime(config, work, repo):
    _run(["apt-get", "-qq", "update"])
    _run([
        "apt-get", "-qq", "install", "-y", "ffmpeg", "fontconfig", "libnss3",
        "libgbm1", "libgl1", "libegl1", "libxkbcommon0", "libxkbcommon-x11-0",
        "libxi6", "libxrender1", "libxxf86vm1",
    ])
    _run([
        sys.executable, "-m", "pip", "install", "-q",
        "faster-whisper", "numpy", "soundfile", "pillow",
    ])

    node_dir = Path(f"/content/node-{NODE_VERSION}-linux-x64")
    node_archive = Path(f"/content/node-{NODE_VERSION}-linux-x64.tar.xz")
    if not (node_dir / "bin" / "node").is_file():
        _run([
            "wget", "-q", "-O", str(node_archive),
            f"https://nodejs.org/dist/{NODE_VERSION}/node-{NODE_VERSION}-linux-x64.tar.xz",
        ])
        _run(["tar", "-xJf", str(node_archive), "-C", "/content"])
    os.environ["PATH"] = str(node_dir / "bin") + os.pathsep + os.environ["PATH"]

    blender_dir = Path(f"/content/blender-{BLENDER_VERSION}-linux-x64")
    blender_archive = Path(f"/content/blender-{BLENDER_VERSION}-linux-x64.tar.xz")
    if not (blender_dir / "blender").is_file():
        _run([
            "wget", "-q", "-O", str(blender_archive),
            f"https://download.blender.org/release/Blender3.6/blender-{BLENDER_VERSION}-linux-x64.tar.xz",
        ])
        _run(["tar", "-xJf", str(blender_archive), "-C", "/content"])
    config["BLENDER_BIN"] = str(blender_dir / "blender")
    _run([config["BLENDER_BIN"], "--version"])
    gpu = subprocess.check_output(
        ["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
        text=True,
    ).strip()
    print("GPU:", gpu)
    if config["GPU_NAME"] not in gpu:
        raise ProductionGateError(
            f"Expected an NVIDIA {config['GPU_NAME']} runtime; detected {gpu or 'no NVIDIA GPU'}."
        )

    blender_work = work / "blender"
    blender_work.mkdir(parents=True, exist_ok=True)
    shutil.copytree(
        repo / "blender",
        blender_work,
        dirs_exist_ok=True,
        ignore=shutil.ignore_patterns(
            "node_modules", "data", "frames", "demo", "Rendered", "scene.py",
        ),
    )
    _run([
        "npm", "install", "--prefix", str(blender_work), "--no-save",
        f"playwright@{PLAYWRIGHT_VERSION}",
    ])
    playwright = blender_work / "node_modules" / ".bin" / "playwright"
    _run([str(playwright), "install-deps", "chromium"])
    _run([str(playwright), "install", "chromium"])
    print("Runtime dependencies installed; locked renderer sources are unchanged.")
    return blender_work


def _render_cast_sheet(project_src, project_local, blender_work, repo, drive_dir):
    from IPython.display import Image, display

    shutil.copytree(project_src, project_local, dirs_exist_ok=True)
    _run([sys.executable, str(repo / "tools" / "build_toon.py"), str(project_local)])
    shutil.copy2(
        project_local / "parts" / "e_mcdonalds.py",
        blender_work / "parts" / "e_mcdonalds.py",
    )
    for name in ("story.js", "timing.js", "mcdonalds_cast.js", "cast_sheet.html", "toon.js"):
        shutil.copy2(project_local / "web" / name, blender_work / "web" / name)

    from functools import partial
    from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
    from threading import Thread

    handler = partial(SimpleHTTPRequestHandler, directory=str(blender_work / "web"))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    cast_sheet = Path(drive_dir) / "cast_sheet.png"
    env = os.environ.copy()
    env["NODE_PATH"] = str(blender_work / "node_modules")
    try:
        _run([
            "node", str(project_local / "tools" / "render_cast_sheet.cjs"),
            f"http://127.0.0.1:{server.server_port}/cast_sheet.html", str(cast_sheet),
        ], env=env)
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=10)
    if not cast_sheet.is_file() or cast_sheet.stat().st_size == 0:
        raise ProductionGateError(f"Cast sheet generation failed: {cast_sheet}")
    display(Image(filename=str(cast_sheet)))
    print("Cast sheet generated and saved. AUTO_APPROVE does not waive technical checks.")


def _sync_authoritative_script(project_src, raw, claude):
    canonical = (Path(project_src) / "script.txt").read_text(encoding="utf-8").strip() + "\n"
    script_path = Path(raw) / "script.txt"
    state_path = Path(claude) / "script_sync.json"
    canonical_hash = _script_hash(canonical)
    previous = {}
    if state_path.is_file():
        try:
            previous = json.loads(state_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            previous = {}
    current_hash = _script_hash(script_path.read_text(encoding="utf-8")) if script_path.is_file() else ""
    # Keep an auto-shortened script across a disconnect, but always replace stale Drive edits when
    # the committed source changes.
    if not (
        previous.get("canonical_sha256") == canonical_hash
        and previous.get("active_sha256") == current_hash
    ):
        script_path.write_text(canonical, encoding="utf-8")
        current_hash = canonical_hash
    _write_json(state_path, {
        "canonical_sha256": canonical_hash,
        "active_sha256": current_hash,
        "source_commit": previous.get("source_commit"),
    })
    return script_path, state_path


def _display_script(script_path, text):
    words = _script_words(text)
    estimate = len(words) / 3.7
    print(f"Authoritative script: {script_path}")
    print(f"Characters (including delivery tags): {len(text)}")
    print(f"Spoken words (excluding delivery tags): {len(words)}")
    print(f"Duration estimate at 3.7 words/second: {estimate:.1f}s")
    print("--- Exact narration input ---")
    print(text)
    print("--- End narration input ---")
    return len(words), estimate


def _validate_license_assets(raw_audio, duration_max, cue_cutoff=None):
    audio_dir = Path(raw_audio)
    music = audio_dir / "music.mp3"
    cues_path = audio_dir / "sfx_cues.json"
    manifest_path = audio_dir / "LICENSES.txt"
    for path in (music, cues_path, manifest_path):
        if not path.is_file():
            raise ProductionGateError(
                f"Required user-provided licensed audio file is missing: {path}"
            )
    if not _valid_media(music):
        raise ProductionGateError(f"Music file is missing, empty, or invalid: {music}")
    data = json.loads(cues_path.read_text(encoding="utf-8"))
    cues = data.get("cues")
    if not isinstance(cues, list):
        raise ProductionGateError("SFX cue JSON must contain a cues array.")
    minimum_cues = math.ceil(7 * duration_max / 10)
    if len(cues) < minimum_cues:
        raise ProductionGateError(
            f"At least {minimum_cues} licensed SFX cues are required for a "
            f"{duration_max}s production; found {len(cues)}."
        )
    manifest = {}
    for line in manifest_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        fields = [part.strip() for part in line.split("|")]
        if len(fields) < 3 or not all(fields[:3]):
            raise ProductionGateError(
                "LICENSES.txt entries must be `filename | source URL | license/permission`."
            )
        if any(re.search(r"\b(tbd|unknown|todo|not sure)\b", field, re.I) for field in fields):
            raise ProductionGateError(f"Unresolved license declaration in: {line}")
        manifest[Path(fields[0]).name] = {
            "source": fields[1],
            "license": fields[2],
        }
    if music.name not in manifest:
        raise ProductionGateError("LICENSES.txt must declare music.mp3 and its source/license.")
    licensed_files = {music.resolve()}
    for index, cue in enumerate(cues):
        if not isinstance(cue, dict):
            raise ProductionGateError(f"SFX cue {index} must be a JSON object.")
        filename = cue.get("file")
        start = cue.get("start")
        if not filename or not isinstance(start, (int, float)) or not math.isfinite(start):
            raise ProductionGateError(f"SFX cue {index} needs a file and finite start time.")
        path = Path(filename)
        if not path.is_absolute():
            path = audio_dir / path
        path = path.resolve()
        if not _valid_media(path):
            raise ProductionGateError(f"SFX cue {index} file is missing or invalid: {path}")
        final_cue_cutoff = cue_cutoff if cue_cutoff is not None else duration_max
        if start < 0 or start >= final_cue_cutoff:
            raise ProductionGateError(
                f"SFX cue {index} must start before {final_cue_cutoff}s."
            )
        if path.name not in manifest:
            raise ProductionGateError(
                f"LICENSES.txt has no source/license declaration for SFX file {path.name}."
            )
        licensed_files.add(path)
    # This is an auditable user declaration, not an automated legal certification.
    license_rows = [
        {"file": path.name, **manifest[path.name]}
        for path in sorted(licensed_files, key=lambda item: item.name)
    ]
    return music, cues_path, data, license_rows


def _check_music_reuse(music_log, music, script_hash):
    music_hash = _sha256(music)
    if not Path(music_log).is_file():
        return music_hash
    rows = Path(music_log).read_text(encoding="utf-8").splitlines()
    header = rows[0].split(",") if rows else []
    for row in rows[1:]:
        fields = row.split(",")
        if len(fields) >= 3 and fields[2] == music_hash:
            if len(header) < 5 or len(fields) < 5 or fields[3] != script_hash:
                raise ProductionGateError(
                    "This music file was logged for a different script/build; supply a fresh track."
                )
    return music_hash


def _load_ledger(path):
    if not Path(path).is_file():
        return {"estimated_credits_reserved": 0, "attempts": []}
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ProductionGateError(f"ElevenLabs credit ledger is unreadable: {path}") from error
    if not isinstance(data.get("attempts"), list):
        raise ProductionGateError(f"ElevenLabs credit ledger is malformed: {path}")
    return data


def _generate_or_reuse_voice(script_path, text, script_hash, config, claude_audio, api_key):
    audio_dir = Path(claude_audio)
    audio_dir.mkdir(parents=True, exist_ok=True)
    voice = audio_dir / f"voice_{script_hash[:16]}.mp3"
    ledger_path = audio_dir / "elevenlabs_credit_ledger.json"
    ledger = _load_ledger(ledger_path)
    if _valid_media(voice):
        print(f"Reusing valid cached ElevenLabs narration: {voice}")
        return voice

    prior = [row for row in ledger["attempts"] if row.get("script_sha256") == script_hash]
    if prior:
        raise ProductionGateError(
            "A paid ElevenLabs attempt for this script is already recorded but its audio is "
            "missing or invalid. To prevent a duplicate charge, inspect the ledger and resolve "
            f"the prior request manually: {ledger_path}"
        )
    estimated_credits = len(text.strip())
    reserved = sum(int(row.get("estimated_credits", 0)) for row in ledger["attempts"])
    maximum = int(config["MAX_ELEVENLABS_CREDITS"])
    if estimated_credits + reserved > maximum:
        raise ProductionGateError(
            f"ElevenLabs budget would be exceeded: {reserved} already reserved + "
            f"{estimated_credits} estimated = {reserved + estimated_credits}, "
            f"limit {maximum}. No API request was made."
        )

    print(
        f"ElevenLabs one-take estimate: {estimated_credits} credits; "
        f"cumulative reservation {reserved + estimated_credits}/{maximum}."
    )
    attempt = {
        "script_sha256": script_hash,
        "estimated_credits": estimated_credits,
        "status": "reserved_before_request",
        "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    ledger["attempts"].append(attempt)
    ledger["estimated_credits_reserved"] = reserved + estimated_credits
    _write_json(ledger_path, ledger)
    env = os.environ.copy()
    env["ELEVEN_API_KEY"] = api_key
    env["ELEVEN_VOICE_ID"] = config["ELEVENLABS_VOICE_ID"]
    _run([
        sys.executable, str(config["REPO"] / "tools" / "tts.py"),
        str(script_path), str(voice),
        "--voice", config["ELEVENLABS_VOICE_ID"], "--yes",
    ], env=env)
    if not _valid_media(voice):
        attempt["status"] = "request_returned_invalid_audio"
        _write_json(ledger_path, ledger)
        raise ProductionGateError(
            "ElevenLabs returned no valid narration. The reserved cost remains in the ledger "
            "to prevent an accidental duplicate charge."
        )
    attempt["status"] = "completed"
    attempt["audio_sha256"] = _sha256(voice)
    _write_json(ledger_path, ledger)
    print(
        f"ElevenLabs narration saved: {voice}; estimated {estimated_credits} credits "
        f"(cumulative reserved: {ledger['estimated_credits_reserved']}/{maximum})."
    )
    return voice


def _shorten_script(text):
    revised = text.replace(
        "Customers see a menu; underneath, the lease keeps ticking.",
        "",
    ).replace(" after lunch.", ".")
    revised = re.sub(r"[ \t]+\n", "\n", revised)
    revised = re.sub(r"\n{3,}", "\n\n", revised).strip() + "\n"
    if revised == text:
        return None
    words = _script_words(revised)
    if len(words) < MIN_SCRIPT_WORDS:
        return None
    for required in ("Wait", "Monopoly", "twist", "lease slides"):
        if required.lower() not in revised.lower():
            return None
    return revised


def _make_narration(config, script_path, script_state_path, claude, raw_audio):
    from google.colab import userdata

    try:
        api_key = userdata.get(config["ELEVENLABS_SECRET_NAME"])
    except Exception as error:
        raise ProductionGateError(
            f"Colab Secret `{config['ELEVENLABS_SECRET_NAME']}` is missing or unavailable. "
            "Add it in Colab Secrets and grant this notebook access; the key is never stored in source."
        ) from error
    if not api_key or not isinstance(api_key, str):
        raise ProductionGateError(
            f"Colab Secret `{config['ELEVENLABS_SECRET_NAME']}` is empty. No API call was made."
        )

    text = script_path.read_text(encoding="utf-8").strip()
    words, _ = _display_script(script_path, text)
    if not MIN_SCRIPT_WORDS <= words <= MAX_SCRIPT_WORDS:
        raise ProductionGateError(
            f"Script has {words} spoken words; expected {MIN_SCRIPT_WORDS}-{MAX_SCRIPT_WORDS}."
        )

    # Verify cited claims and required licensed audio before any paid call.
    _verify_sources(script_path, Path(claude) / "fact_check_report.md")
    music, cues_path, cue_data, license_rows = _validate_license_assets(
        Path(raw_audio), config["TARGET_DURATION"][1], config["TARGET_DURATION"][0]
    )
    music_log = Path(claude) / "music_log.csv"
    music_hash = _check_music_reuse(music_log, music, _script_hash(text))
    _write_json(Path(claude) / "audio_license_declarations.json", license_rows)

    claude_audio = Path(claude) / "audio"
    active_hash = _script_hash(text)
    voice_source = _generate_or_reuse_voice(
        script_path, text, active_hash, config, claude_audio, api_key,
    )
    audio_work = Path(config["WORK"]) / "audio"
    audio_work.mkdir(parents=True, exist_ok=True)
    tight = claude_audio / f"voice_tight_{active_hash[:16]}.wav"
    if not _valid_media(tight):
        _run([
            sys.executable, str(config["REPO"] / "tools" / "tighten_voice.py"),
            str(voice_source), str(tight),
        ])
    tight_duration = _duration(tight)
    if tight_duration > config["TARGET_DURATION"][1]:
        revised = _shorten_script(text)
        if not revised:
            raise ProductionGateError(
                f"Narration is {tight_duration:.2f}s, over the {config['TARGET_DURATION'][1]}s "
                "limit, and the script has no safe shortened version. No further paid take was made."
            )
        revised_hash = _script_hash(revised)
        ledger = _load_ledger(claude_audio / "elevenlabs_credit_ledger.json")
        reserved = sum(int(row.get("estimated_credits", 0)) for row in ledger["attempts"])
        needed = len(revised.strip())
        if reserved + needed > int(config["MAX_ELEVENLABS_CREDITS"]):
            raise ProductionGateError(
                f"Narration is {tight_duration:.2f}s. An automatic shorter take is available "
                f"({needed} estimated credits), but {reserved}+{needed} would exceed the "
                f"{config['MAX_ELEVENLABS_CREDITS']} credit budget. No second paid call was made."
            )
        script_path.write_text(revised, encoding="utf-8")
        _check_music_reuse(music_log, music, revised_hash)
        _write_json(script_state_path, {
            "canonical_sha256": _script_hash(
                (Path(config["PROJECT_SRC"]) / "script.txt").read_text(encoding="utf-8")
            ),
            "active_sha256": revised_hash,
            "source_commit": config["SOURCE_COMMIT"],
        })
        print("First narration exceeded 50 seconds; applying the bounded script trim.")
        _display_script(script_path, revised)
        voice_source = _generate_or_reuse_voice(
            script_path, revised, revised_hash, config, claude_audio, api_key,
        )
        tight = claude_audio / f"voice_tight_{revised_hash[:16]}.wav"
        if not _valid_media(tight):
            _run([
                sys.executable, str(config["REPO"] / "tools" / "tighten_voice.py"),
                str(voice_source), str(tight),
            ])
        tight_duration = _duration(tight)
        if tight_duration > config["TARGET_DURATION"][1]:
            raise ProductionGateError(
                f"Second narration is still {tight_duration:.2f}s; refusing a third paid take."
            )
        text = revised
        active_hash = revised_hash

    timing_dir = claude_audio / f"timing_{active_hash[:16]}"
    words_path = timing_dir / "words.json"
    if not words_path.is_file():
        timing_dir.mkdir(parents=True, exist_ok=True)
        timing_script = audio_work / "timing_script.txt"
        timing_script.write_text(re.sub(r"\[[^]]+\]", "", text), encoding="utf-8")
        _run([
            sys.executable, str(config["REPO"] / "tools" / "timing.py"),
            str(tight), str(timing_script), "--out", str(timing_dir),
        ])
    try:
        timed_words = json.loads(words_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ProductionGateError(f"Word timing file is missing or invalid: {words_path}") from error
    if not timed_words or any(
        not isinstance(row.get("s"), (int, float))
        or not isinstance(row.get("e"), (int, float))
        or row["s"] < 0 or row["e"] <= row["s"] or row["e"] > tight_duration + 0.5
        for row in timed_words
    ):
        raise ProductionGateError(f"Word-level timing contains invalid bounds: {words_path}")
    expected_words = [
        re.sub(r"[^a-z0-9]+", "", word.lower())
        for word in _script_words(text)
    ]
    recognized_words = [
        re.sub(r"[^a-z0-9]+", "", str(row.get("w", "")).lower())
        for row in timed_words
    ]
    expected_words = [word for word in expected_words if word]
    recognized_words = [word for word in recognized_words if word]
    transcript_similarity = difflib.SequenceMatcher(
        a=expected_words,
        b=recognized_words,
        autojunk=False,
    ).ratio()
    if transcript_similarity < 0.90:
        raise ProductionGateError(
            f"Timed transcript differs from the authoritative narration "
            f"(similarity {transcript_similarity:.1%}); captions and rendering are blocked."
        )
    print(f"ASR/script transcript similarity: {transcript_similarity:.1%}")
    total_frames = math.ceil((max(row["e"] for row in timed_words) + 0.35) * FPS)
    video_seconds = total_frames / FPS
    minimum, maximum = config["TARGET_DURATION"]
    if not minimum <= video_seconds <= maximum or not minimum <= tight_duration <= maximum:
        raise ProductionGateError(
            f"Audio/story duration outside {minimum}-{maximum}s: audio={tight_duration:.2f}s, "
            f"story={video_seconds:.2f}s. No audio is clipped and no render will start."
        )

    captions = claude_audio / f"captions_{active_hash[:16]}.ass"
    if not captions.is_file():
        _run([
            sys.executable, str(config["REPO"] / "tools" / "captions.py"),
            str(words_path), str(captions),
        ])
    caption_text = captions.read_text(encoding="utf-8")
    if "Dialogue:" not in caption_text or len(timed_words) == 0:
        raise ProductionGateError(f"Caption generation failed: {captions}")
    _write_json(Path(claude) / "active_audio_state.json", {
        "script_sha256": active_hash,
        "script_path": str(script_path),
        "voice_path": str(voice_source),
        "tight_voice_path": str(tight),
        "words_path": str(words_path),
        "captions_path": str(captions),
        "duration_seconds": tight_duration,
        "video_seconds": video_seconds,
    })
    return {
        "script": script_path,
        "text": text,
        "script_hash": active_hash,
        "voice": voice_source,
        "tight_voice": tight,
        "words_path": words_path,
        "words": timed_words,
        "captions": captions,
        "duration": video_seconds,
        "frames": total_frames,
        "music": music,
        "cues": cues_path,
        "cue_data": cue_data,
        "license_rows": license_rows,
    }


def _assemble(frame_dir, output, preview, config, audio, mix_wav, font_dir):
    ass_file = str(audio["captions"]).replace("\\", "/").replace(":", r"\:")
    fonts = str(font_dir).replace("\\", "/").replace(":", r"\:")
    upscale = "scale=1080:1920:flags=lanczos," if preview else ""
    downscale = ",scale=540:960:flags=lanczos" if preview else ""
    graph = (
        f"[0:v]{upscale}format=gbrp,split[a][b];"
        "[b]curves=all='0/0 0.5/0 1/1',gblur=sigma=20[g];"
        "[a][g]blend=all_mode=screen:all_opacity=0.4,format=yuv420p,"
        f"ass='{ass_file}':fontsdir='{fonts}'{downscale},format=yuv420p[v]"
    )
    command = [
        "ffmpeg", "-hide_banner", "-y", "-framerate", str(FPS),
        "-start_number", "0", "-i", str(Path(frame_dir) / "f%04d.jpg"),
        "-i", str(mix_wav), "-filter_complex", graph, "-map", "[v]", "-map", "1:a:0",
        "-t", f"{audio['duration']:.3f}", "-c:v", "libx264", "-preset", "medium",
        "-crf", "18", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
        str(output),
    ]
    _run(command)
    resolution = config["PREVIEW_RESOLUTION"] if preview else config["FINAL_RESOLUTION"]
    if not _valid_video(output, resolution, audio["duration"] - 0.5):
        raise ProductionGateError(f"FFmpeg did not create a valid output: {output}")


def _valid_jpeg(path, expected_resolution=None):
    from PIL import Image

    try:
        with Image.open(path) as image:
            if expected_resolution and image.size != tuple(expected_resolution):
                return False
            image.verify()
        return True
    except Exception:
        return False


def _render_chunks(config, audio, run_dir, drive_run, scale, samples, tier):
    frame_dir = run_dir / f"{tier}_frames"
    checkpoint_dir = drive_run / "checkpoints" / tier
    log_path = drive_run / "logs" / f"{tier}.log"
    expected_resolution = (
        config["PREVIEW_RESOLUTION"] if tier == "preview" else config["FINAL_RESOLUTION"]
    )
    frame_dir.mkdir(parents=True, exist_ok=True)
    checkpoint_dir.mkdir(parents=True, exist_ok=True)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    total_frames = audio["frames"]
    for checkpoint in checkpoint_dir.iterdir():
        if re.fullmatch(r"f\d{4}\.jpg", checkpoint.name):
            target = frame_dir / checkpoint.name
            shutil.copy2(checkpoint, target)
            if not _valid_jpeg(target, expected_resolution):
                target.unlink()

    started = time.monotonic()
    for start in range(0, total_frames, CHUNK_SIZE):
        end = min(total_frames - 1, start + CHUNK_SIZE - 1)
        frames = [frame_dir / f"f{frame:04d}.jpg" for frame in range(start, end + 1)]
        for image in frames:
            if image.exists() and not _valid_jpeg(image, expected_resolution):
                image.unlink()
        if all(image.is_file() for image in frames):
            for image in frames:
                mirror = checkpoint_dir / image.name
                if not mirror.is_file() or not _valid_jpeg(mirror, expected_resolution):
                    shutil.copy2(image, mirror)
            continue
        command = [
            config["BLENDER_BIN"], "-b", "-P", str(config["BLENDER_WORK"] / "scene.py"),
            "--", "--data", str(config["DATA_DIR"]), "--out", str(frame_dir),
            "--frames", f"{start}-{end}", "--engine", "EEVEE", "--scale", str(scale),
            "--samples", str(samples), "--resume",
        ]
        with log_path.open("a", encoding="utf-8") as log:
            log.write("\nCOMMAND: " + " ".join(command) + "\n")
            process = subprocess.Popen(
                command,
                cwd=config["BLENDER_WORK"],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
            )
            for line in process.stdout:
                print(line, end="")
                log.write(line)
            status = process.wait()
        if status:
            raise ProductionGateError(
                f"Blender failed on {tier} frames {start}-{end}; see {log_path}"
            )
        invalid = [
            str(path) for path in frames
            if not path.is_file() or not _valid_jpeg(path, expected_resolution)
        ]
        if invalid:
            raise ProductionGateError(
                f"Blender frame sequence is incomplete; first invalid frame: {invalid[0]}"
            )
        for image in frames:
            shutil.copy2(image, checkpoint_dir / image.name)
        elapsed = time.monotonic() - started
        print(
            f"Checkpointed {tier} frames {start}-{end}; elapsed {elapsed:.1f}s, "
            f"{elapsed / (end - start + 1):.2f}s/frame measured."
        )
    expected = [frame_dir / f"f{frame:04d}.jpg" for frame in range(total_frames)]
    if not all(_valid_jpeg(path, expected_resolution) for path in expected):
        raise ProductionGateError(f"Required {tier} frame sequence is incomplete.")
    return frame_dir, time.monotonic() - started


def _build_story(config, audio, project_local, blender_work, drive_run):
    for name in ("story.js", "timing.js", "mcdonalds_cast.js", "cast_sheet.html", "toon.js"):
        source = project_local / "web" / name
        if source.is_file():
            shutil.copy2(source, blender_work / "web" / name)
    timing_module = blender_work / "web" / "timing.js"
    timing_module.write_text(
        "export const WORDS = "
        + json.dumps(audio["words"], ensure_ascii=False)
        + ";\n",
        encoding="utf-8",
    )
    shutil.copy2(
        project_local / "parts" / "e_mcdonalds.py",
        blender_work / "parts" / "e_mcdonalds.py",
    )
    data_dir = config["DATA_DIR"]
    data_dir.mkdir(parents=True, exist_ok=True)
    _run([sys.executable, "build.py"], cwd=blender_work)
    _run(["node", "export.mjs", str(data_dir)], cwd=blender_work)
    try:
        exported = json.loads((data_dir / "frames.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ProductionGateError("Browser story export did not create valid frames.json.") from error
    if len(exported) != audio["frames"] or [row.get("f") for row in exported] != list(range(audio["frames"])):
        raise ProductionGateError("Story exporter frame count does not match word timings.")
    if any(not row.get("actors") for row in exported):
        raise ProductionGateError("Story export contains a frame with no character cards.")
    if sum(len(row["actors"]) >= 3 for row in exported) / len(exported) < 0.25:
        raise ProductionGateError("Three-character extras are below the 25% frame requirement.")
    cards = list((data_dir / "cards").glob("*.webp"))
    if not cards:
        raise ProductionGateError("Story exporter did not create character cards.")
    shutil.copytree(data_dir, drive_run / "data", dirs_exist_ok=True)
    font_dir = blender_work / "fonts"
    font_dir.mkdir(exist_ok=True)
    shutil.copy2(config["REPO"] / "tools" / "fonts" / "LilitaOne.ttf", font_dir / "LilitaOne.ttf")
    return exported, font_dir


def _mix_audio(config, audio, run_dir, drive_run):
    mix = run_dir / "mix.wav"
    if not _valid_media(mix):
        _run([
            sys.executable, str(config["REPO"] / "tools" / "mix_audio.py"),
            str(audio["tight_voice"]), str(audio["music"]), str(audio["cues"]),
            str(mix), "--duration", f"{audio['duration']:.3f}",
        ])
    shutil.copy2(mix, drive_run / "mix.wav")
    shutil.copy2(audio["captions"], drive_run / "captions.ass")
    shutil.copy2(audio["words_path"], drive_run / "words.json")
    shutil.copy2(audio["script"], drive_run / "script.txt")
    return mix


def _render_contact_sheet(exported, frame_dir, drive_run):
    from PIL import Image, ImageDraw

    shots = {}
    for item in exported:
        shots.setdefault(item["sid"], []).append(item["f"])
    if not shots:
        raise ProductionGateError("No shot data available for contact sheet.")
    columns, tile_w, tile_h, label_h = 4, 270, 480, 28
    rows = math.ceil(len(shots) / columns)
    contact = Image.new("RGB", (columns * tile_w, rows * (tile_h + label_h)), "white")
    draw = ImageDraw.Draw(contact)
    for index, (shot_id, frames) in enumerate(shots.items()):
        frame = frames[len(frames) // 2]
        path = frame_dir / f"f{frame:04d}.jpg"
        if not _valid_jpeg(path):
            raise ProductionGateError(f"Shot middle frame is missing or invalid: {path}")
        with Image.open(path) as image:
            tile = image.convert("RGB").resize((tile_w, tile_h))
        x, y = (index % columns) * tile_w, (index // columns) * (tile_h + label_h)
        contact.paste(tile, (x, y + label_h))
        draw.text((x + 6, y + 6), f"{shot_id} - frame {frame}", fill="black")
    output = Path(drive_run) / "shot_middles.png"
    contact.save(output)
    return output


def _get_colab_secret(name):
    try:
        from google.colab import userdata
        return userdata.get(name)
    except Exception:
        return None


def _run_pipeline(config):
    from google.colab import drive

    required = (
        "VOICE_MODE", "ELEVENLABS_VOICE_ID", "ELEVENLABS_SECRET_NAME",
        "MAX_ELEVENLABS_CREDITS", "AUTO_APPROVE", "AUTO_CONTINUE",
        "AUTO_FULL_RENDER", "TARGET_DURATION", "PREVIEW_RESOLUTION",
        "FINAL_RESOLUTION", "GPU_NAME", "REPO_URL", "BRANCH",
    )
    missing = [key for key in required if key not in config]
    if missing:
        raise ProductionGateError(f"Central configuration is missing: {', '.join(missing)}")
    if config["VOICE_MODE"] != "elevenlabs":
        raise ProductionGateError("This production notebook requires VOICE_MODE='elevenlabs'.")
    if not all(config[key] is True for key in ("AUTO_APPROVE", "AUTO_CONTINUE", "AUTO_FULL_RENDER")):
        raise ProductionGateError(
            "Automatic run is disabled by configuration; set all AUTO_* switches to True."
        )
    if tuple(config["TARGET_DURATION"]) != (45, 50):
        raise ProductionGateError("TARGET_DURATION must remain (45, 50) seconds.")
    if tuple(config["PREVIEW_RESOLUTION"]) != (540, 960) or tuple(config["FINAL_RESOLUTION"]) != (1080, 1920):
        raise ProductionGateError("Configured preview/final sizes do not match the scene pipeline.")
    if int(config["MAX_ELEVENLABS_CREDITS"]) <= 0:
        raise ProductionGateError("MAX_ELEVENLABS_CREDITS must be positive.")
    if not config["ELEVENLABS_VOICE_ID"]:
        raise ProductionGateError("ElevenLabs voice ID is required.")

    if not config.get("DRIVE_MOUNTED"):
        drive.mount("/content/drive")
    root = Path("/content/drive/MyDrive/Projects/McDonalds-Not-Really-a-Burger-Company")
    raw, claude, rendered = root / "Raw", root / "Claude", root / "Rendered"
    raw_audio = raw / "audio"
    for folder in (raw, claude, rendered, raw_audio):
        folder.mkdir(parents=True, exist_ok=True)
    master_log = claude / "production.log"
    with contextlib.ExitStack() as stack:
        stdout_tee = _Tee(sys.stdout, master_log)
        stderr_tee = _Tee(sys.stderr, master_log)
        stack.callback(stdout_tee.log.close)
        stack.callback(stderr_tee.log.close)
        stack.enter_context(contextlib.redirect_stdout(stdout_tee))
        stack.enter_context(contextlib.redirect_stderr(stderr_tee))
        return _run_pipeline_mounted(config, root, raw, claude, rendered, raw_audio)


def _run_pipeline_mounted(config, root, raw, claude, rendered, raw_audio):
    from IPython.display import display

    repo = Path(config.get("REPO_PATH", "/content/ricksclips-animation-engine"))
    if not config.get("REPO_SYNCED"):
        if repo.exists():
            _run(["git", "-C", str(repo), "fetch", "origin", config["BRANCH"]])
            _run(["git", "-C", str(repo), "checkout", config["BRANCH"]])
            _run(["git", "-C", str(repo), "pull", "--ff-only", "origin", config["BRANCH"]])
        else:
            _run([
                "git", "clone", "--branch", config["BRANCH"], "--single-branch",
                config["REPO_URL"], str(repo),
            ])
    config["REPO"] = repo
    config["SOURCE_COMMIT"] = subprocess.check_output(
        ["git", "-C", str(repo), "rev-parse", "HEAD"], text=True
    ).strip()
    config["PROJECT_SRC"] = repo / "projects" / "mcdonalds-burger-company"
    if not (config["PROJECT_SRC"] / "script.txt").is_file():
        raise ProductionGateError("Latest repository is missing the project script.")
    script_path, script_state_path = _sync_authoritative_script(
        config["PROJECT_SRC"], raw, claude,
    )
    state = json.loads(script_state_path.read_text(encoding="utf-8"))
    state["source_commit"] = config["SOURCE_COMMIT"]
    _write_json(script_state_path, state)

    # Fail before installing packages or spending TTS credits when no key is configured.
    if not _get_colab_secret(config["ELEVENLABS_SECRET_NAME"]):
        raise ProductionGateError(
            f"Colab Secret `{config['ELEVENLABS_SECRET_NAME']}` is required. "
            "Add it securely in Colab Secrets and allow this notebook to access it."
        )

    work = Path("/content/mcdonalds_work")
    work.mkdir(parents=True, exist_ok=True)
    config["WORK"] = work
    blender_work = _download_runtime(config, work, repo)
    config["BLENDER_WORK"] = blender_work
    project_local = work / "project_source"
    _render_cast_sheet(
        config["PROJECT_SRC"], project_local, blender_work, repo, claude,
    )

    # Audio assets and source evidence are checked before the first billable TTS call.
    audio = _make_narration(
        config, script_path, script_state_path, claude, raw_audio,
    )

    cue_data = audio["cue_data"]
    if any(cue.get("start", audio["duration"]) >= audio["duration"] for cue in cue_data["cues"]):
        raise ProductionGateError("An SFX cue starts after the measured narration duration.")
    source_parts = [
        script_path, audio["tight_voice"], audio["music"], audio["cues"],
    ]
    for cue in cue_data["cues"]:
        cue_path = Path(cue["file"])
        if not cue_path.is_absolute():
            cue_path = raw_audio / cue_path
        source_parts.append(cue_path.resolve())
    build_id = _hash_tree_inputs(source_parts, config["SOURCE_COMMIT"])
    run_dir = work / "runs" / build_id
    drive_run = claude / "runs" / build_id
    for folder in (run_dir, drive_run, drive_run / "logs", drive_run / "data"):
        folder.mkdir(parents=True, exist_ok=True)
    config["DATA_DIR"] = run_dir / "data"

    # Check and log the declared licences; their legal validity remains the asset owner's assertion.
    build_id = _hash_tree_inputs(source_parts, config["SOURCE_COMMIT"])
    music_log = claude / "music_log.csv"
    if not music_log.exists():
        music_log.write_text("date,filename,sha256,script_sha256,build_id\n", encoding="utf-8")
    existing_rows = music_log.read_text(encoding="utf-8").splitlines()
    entry = (
        f"{time.strftime('%Y-%m-%d')},{audio['music'].name},{music_hash},"
        f"{audio['script_hash']},{build_id}"
    )
    if entry not in existing_rows:
        with music_log.open("a", encoding="utf-8") as stream:
            stream.write(entry + "\n")
    _write_json(drive_run / "audio_license_declarations.json", audio["license_rows"])
    mix_wav = _mix_audio(config, audio, run_dir, drive_run)

    exported, font_dir = _build_story(
        config, audio, project_local, blender_work, drive_run,
    )
    preview_dir, preview_elapsed = _render_chunks(
        config, audio, run_dir, drive_run, 0.5, 8, "preview",
    )
    preview_path = drive_run / "preview.mp4"
    if not _valid_video(
        preview_path, config["PREVIEW_RESOLUTION"], audio["duration"] - 0.5,
    ):
        local_preview = run_dir / "preview.mp4"
        _assemble(preview_dir, local_preview, True, config, audio, mix_wav, font_dir)
        shutil.copy2(local_preview, preview_path)
    if not _valid_video(
        preview_path, config["PREVIEW_RESOLUTION"], audio["duration"] - 0.5,
    ):
        raise ProductionGateError(f"Preview MP4 is missing or invalid: {preview_path}")
    contact_sheet = _render_contact_sheet(exported, preview_dir, drive_run)
    from IPython.display import Image
    display(Image(filename=str(contact_sheet)))
    display(ImageOrVideo(preview_path))
    print(f"Preview contact sheet: {contact_sheet}")
    print(
        f"Measured complete preview render: {preview_elapsed:.1f}s, "
        f"{preview_elapsed / audio['frames']:.2f}s/frame."
    )

    qa_log = drive_run / "logs" / "qa_motion.log"
    qa = subprocess.run(
        [sys.executable, str(repo / "tools" / "study" / "qa_motion.py"), str(preview_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    qa_log.write_text(qa.stdout + qa.stderr, encoding="utf-8")
    print(qa.stdout)
    if qa.stderr:
        print(qa.stderr)
    if qa.returncode or "RESULT: PASS" not in qa.stdout:
        raise ProductionGateError(
            f"Motion QA failed; full rendering is blocked. Review {preview_path}, "
            f"{contact_sheet}, and {qa_log}."
        )

    if not config["AUTO_FULL_RENDER"]:
        print("AUTO_FULL_RENDER=False; QA passed and the full render was intentionally skipped.")
        return {"preview": str(preview_path), "qa": str(qa_log), "contact_sheet": str(contact_sheet)}
    full_dir, full_elapsed = _render_chunks(
        config, audio, run_dir, drive_run, 1.0, 16, "full",
    )
    if len(list(full_dir.glob("f????.jpg"))) != audio["frames"] or not all(
        _valid_jpeg(full_dir / f"f{frame:04d}.jpg", config["FINAL_RESOLUTION"])
        for frame in range(audio["frames"])
    ):
        raise ProductionGateError("Full-resolution frame sequence is incomplete.")

    # A prior valid final for this exact input build is reused, never overwritten.
    final_candidates = sorted(rendered.glob(f"McDonalds_Short_{build_id}*.mp4"))
    final_path = next(
        (
            path for path in final_candidates
            if _valid_video(path, config["FINAL_RESOLUTION"], audio["duration"] - 0.5)
        ),
        None,
    )
    if final_path is None:
        final_path = rendered / f"McDonalds_Short_{build_id}.mp4"
        if final_path.exists():
            final_path = rendered / f"McDonalds_Short_{build_id}_{int(time.time())}.mp4"
        _assemble(full_dir, final_path, False, config, audio, mix_wav, font_dir)
    if not final_path.is_file() or not _valid_video(
        final_path, config["FINAL_RESOLUTION"], audio["duration"] - 0.5,
    ):
        raise ProductionGateError(f"Final MP4 is missing or invalid: {final_path}")
    _write_json(drive_run / "final_output.json", {
        "path": str(final_path),
        "build_id": build_id,
        "duration_seconds": _duration(final_path),
        "sha256": _sha256(final_path),
    })
    print(f"Final MP4: {final_path}")
    print(
        f"Measured full-resolution render: {full_elapsed:.1f}s, "
        f"{full_elapsed / audio['frames']:.2f}s/frame."
    )
    return {
        "preview": str(preview_path),
        "contact_sheet": str(contact_sheet),
        "qa": str(qa_log),
        "final": str(final_path),
    }


def ImageOrVideo(path):
    from IPython.display import Video
    return Video(filename=str(path), embed=False)


def run_pipeline(config):
    """Public notebook entry point; all progress is tee'd to Drive."""
    return _run_pipeline(config)


def validate_script(text):
    """Small pure validation helper used by notebook tests."""
    count = len(_script_words(text))
    if not MIN_SCRIPT_WORDS <= count <= MAX_SCRIPT_WORDS:
        raise ValueError(f"expected {MIN_SCRIPT_WORDS}-{MAX_SCRIPT_WORDS} spoken words; got {count}")
    if len(text.strip()) > 1200:
        raise ValueError("script text exceeds the configured default 1200-credit single-take budget")
    return {"words": count, "characters": len(text.strip()), "estimated_seconds": count / 3.7}
