#transcription.py
import os
import subprocess
import json

def convert_to_wav(mp3_path, wav_path):
    if not os.path.exists(mp3_path):
        raise Exception(f"MP3 does not exist: {mp3_path}")

    subprocess.run([
        "ffmpeg",
        "-y",
        "-i", mp3_path,
        "-ar", "16000",
        "-ac", "1",
        "-c:a", "pcm_s16le",
        wav_path
    ], check=True)


def transcribe_audio(wav_path: str) -> dict:
    output_json_base = wav_path 

    cmd = [
        "whisper-cli",
        "-m", "models/ggml-base.en.bin",
        "-f", wav_path,
        "--output-json",
        "--output-file", output_json_base
    ]

    result = subprocess.run(cmd, capture_output=True, text=True)

    print("WHISPER STDERR:", result.stderr)

    if result.returncode != 0:
        raise Exception("Whisper failed")

    output_json_path = wav_path + ".json"

    if not os.path.exists(output_json_path):
        raise Exception("Whisper did not produce JSON output file")

    try:
        with open(output_json_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as e:
        raise Exception(f"Failed to load Whisper JSON file: {str(e)}")

    return data
