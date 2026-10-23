"""
Crawl / Download meeting video & audio from YouTube for AIMeetingAssistant.
Requires: yt-dlp (pip install yt-dlp)
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path

DATA_JSON = Path(__file__).resolve().parent.parent / "data" / "meeting_sources.json"
OUTPUT_DIR = Path(__file__).resolve().parent.parent / "data" / "raw_meetings"


def check_ytdlp() -> bool:
    try:
        subprocess.run(["yt-dlp", "--version"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
        return True
    except Exception:
        return False


def download_item(url: str, output_path: str, format_type: str = "audio") -> None:
    if format_type == "audio":
        cmd = [
            "yt-dlp",
            "-x",
            "--audio-format", "wav",
            "--audio-quality", "0",
            "--postprocessor-args", "ffmpeg:-ar 16000 -ac 1",
            "-o", f"{output_path}.%(ext)s",
            url
        ]
    else:  # video
        cmd = [
            "yt-dlp",
            "-f", "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
            "-o", f"{output_path}.%(ext)s",
            url
        ]

    print(f"\n[+] Executing: {' '.join(cmd)}")
    subprocess.run(cmd, check=True)


def main():
    parser = argparse.ArgumentParser(description="Download meeting recordings from sources list")
    parser.add_argument("--id", type=str, default=None, help="Specific ID to download (e.g. vietnamese_daily_scrum_tuan_anh)")
    parser.add_argument("--format", choices=["audio", "video"], default="audio", help="Download as audio (.wav 16kHz) or full video (.mp4)")
    args = parser.parse_args()

    if not check_ytdlp():
        print("[!] ERROR: 'yt-dlp' is not installed or not in PATH.")
        print("    Install it via: pip install yt-dlp")
        sys.exit(1)

    if not DATA_JSON.exists():
        print(f"[!] Error: {DATA_JSON} not found.")
        sys.exit(1)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    with open(DATA_JSON, "r", encoding="utf-8") as f:
        sources = json.load(f)

    if args.id:
        sources = [s for s in sources if s.get("id") == args.id]
        if not sources:
            print(f"[!] No item found with id: {args.id}")
            sys.exit(1)

    print(f"[*] Found {len(sources)} source(s) to process. Output directory: {OUTPUT_DIR}")

    for idx, item in enumerate(sources, 1):
        item_id = item["id"]
        url = item["url"]
        title = item["title"]
        print(f"\n[{idx}/{len(sources)}] Downloading '{title}' ({url})...")
        out_file = str(OUTPUT_DIR / item_id)
        try:
            download_item(url, out_file, format_type=args.format)
            print(f"[✓] Success: {item_id}")
        except subprocess.CalledProcessError as err:
            print(f"[✗] Failed to download {url}: {err}")


if __name__ == "__main__":
    main()
