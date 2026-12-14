#!/usr/bin/env python3
"""Mix a voice, one fresh music track, and timestamped SFX into a WAV master.

Usage:
  python3 tools/mix_audio.py voice.wav music.mp3 sfx_cues.json mix.wav --duration 49

sfx_cues.json format:
  {"cues": [{"file": "whoosh.wav", "start": 2.4, "gain_db": -12}]}

Cue file paths are relative to the JSON file. FFmpeg is required.
"""
import argparse
import json
import math
import os
import re
import subprocess
import sys


def load_cues(path, duration):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    cues = data.get("cues")
    if not isinstance(cues, list):
        raise ValueError("cue JSON must contain a 'cues' list")

    root = os.path.dirname(os.path.abspath(path))
    result = []
    for index, cue in enumerate(cues):
        if not isinstance(cue, dict):
            raise ValueError(f"cue {index} must be an object")
        filename = cue.get("file")
        start = cue.get("start")
        gain_db = cue.get("gain_db", -12.0)
        if not filename or not isinstance(start, (int, float)) or not isinstance(gain_db, (int, float)):
            raise ValueError(f"cue {index} needs file, numeric start, and optional numeric gain_db")
        absolute = filename if os.path.isabs(filename) else os.path.join(root, filename)
        if not os.path.isfile(absolute):
            raise FileNotFoundError(f"cue {index} audio file does not exist: {absolute}")
        if start < 0 or start >= duration:
            raise ValueError(f"cue {index} start must be between 0 and {duration:.2f} seconds")
        result.append({"file": os.path.abspath(absolute), "start": float(start), "gain_db": float(gain_db)})
    return result


def build_filter(cues, duration, target_lufs=-14.0, measured=None):
    chains = [
        "[0:a]atrim=duration={d},asetpts=PTS-STARTPTS,"
        "aformat=sample_rates=48000:channel_layouts=stereo,"
        "highpass=f=75,"
        "acompressor=threshold=-18dB:ratio=3:attack=10:release=100:makeup=2dB,"
        "apad=pad_dur={d},atrim=duration={d}[voice]".format(d=duration),
        "[1:a]atrim=duration={d},asetpts=PTS-STARTPTS,"
        "aformat=sample_rates=48000:channel_layouts=stereo,volume=0.1[music]".format(d=duration),
    ]
    labels = ["[voice]", "[music]"]
    for index, cue in enumerate(cues):
        input_index = index + 2
        start = cue["start"]
        remaining = max(0.01, duration - start)
        delay_ms = round(start * 1000)
        label = f"sfx{index}"
        chains.append(
            f"[{input_index}:a]atrim=duration={remaining:.3f},asetpts=PTS-STARTPTS,"
            "aformat=sample_rates=48000:channel_layouts=stereo,"
            f"volume={cue['gain_db']:.3f}dB,adelay={delay_ms}:all=1[{label}]"
        )
        labels.append(f"[{label}]")
    chains.append(
        "".join(labels)
        + f"amix=inputs={len(labels)}:duration=longest:dropout_transition=0,"
        "alimiter=limit=0.95:level=disabled[aout]"
    )
    normalize = f"loudnorm=I={target_lufs}:TP=-2:LRA=7"
    if measured:
        fields = ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset")
        vals = [measured[key] for key in fields]
        normalize += (
            f":measured_I={vals[0]}:measured_TP={vals[1]}:measured_LRA={vals[2]}"
            f":measured_thresh={vals[3]}:offset={vals[4]}:linear=true"
        )
    normalize += ":print_format=json"
    fade_duration = min(0.3, duration)
    fade_start = duration - fade_duration
    chains.append(f"[aout]afade=t=out:st={fade_start:.3f}:d={fade_duration:.3f}[faded]")
    chains.append(f"[faded]{normalize}[normalized]")
    return ";".join(chains)


def ffmpeg_base(voice, music, cues, duration, target_lufs):
    command = ["ffmpeg", "-hide_banner", "-nostats", "-y", "-i", voice, "-stream_loop", "-1", "-i", music]
    for cue in cues:
        command.extend(["-i", cue["file"]])
    command.extend(["-t", f"{duration:.3f}", "-filter_complex_threads", "1"])
    return command


def loudnorm_measurement(stderr):
    matches = re.findall(r"\{[^{}]*\}", stderr, flags=re.DOTALL)
    for block in reversed(matches):
        try:
            data = json.loads(block)
        except json.JSONDecodeError:
            continue
        if all(key in data for key in ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset")):
            return data
    raise RuntimeError("FFmpeg did not return loudnorm measurement data")


def run_mix(voice, music, cue_path, output, duration, target_lufs=-14.0):
    if duration <= 0 or not math.isfinite(duration):
        raise ValueError("duration must be a positive finite number")
    for path in (voice, music):
        if not os.path.isfile(path):
            raise FileNotFoundError(f"audio input does not exist: {path}")
    cues = load_cues(cue_path, duration)
    command = ffmpeg_base(voice, music, cues, duration, target_lufs)

    measure = subprocess.run(
        command
        + [
            "-filter_complex",
            build_filter(cues, duration, target_lufs),
            "-map",
            "[normalized]",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if measure.returncode:
        raise RuntimeError(f"FFmpeg loudness analysis failed:\n{measure.stderr}")
    stats = loudnorm_measurement(measure.stderr)

    os.makedirs(os.path.dirname(os.path.abspath(output)), exist_ok=True)
    final = subprocess.run(
        command
        + [
            "-filter_complex",
            build_filter(cues, duration, target_lufs, stats),
            "-map",
            "[normalized]",
            "-ar",
            "48000",
            "-ac",
            "2",
            "-c:a",
            "pcm_s24le",
            output,
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if final.returncode:
        raise RuntimeError(f"FFmpeg audio mix failed:\n{final.stderr}")
    print(f"mixed {len(cues)} SFX cues with voice/music -> {output}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("voice")
    parser.add_argument("music")
    parser.add_argument("cues")
    parser.add_argument("output")
    parser.add_argument("--duration", required=True, type=float, help="target duration in seconds")
    parser.add_argument("--target-lufs", type=float, default=-14.0)
    args = parser.parse_args()
    run_mix(args.voice, args.music, args.cues, args.output, args.duration, args.target_lufs)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"mix_audio: {exc}", file=sys.stderr)
        sys.exit(1)
