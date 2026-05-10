#!/usr/bin/env python3
"""SVG 애니메이션을 투명 배경 ProRes 4444 .mov 영상으로 변환합니다.

요구사항:
    pip install playwright
    playwright install chromium
    ffmpeg (시스템 PATH 등록 필요)

사용법:
    아래 상수를 수정한 뒤 실행: `python svg2mov.py`
"""

import shutil
import subprocess
import sys
import tempfile
import tkinter as tk
from pathlib import Path
from tkinter import filedialog

from playwright.sync_api import sync_playwright


# === 설정 (필요에 따라 수정) =========================================
OUTPUT_PATH = "out.mov"   # 결과 영상 경로
FRAMERATE = 30            # fps
DURATION = 4              # 총 길이(초)
WIDTH = 1280              # 뷰포트 가로(px)
HEIGHT = 800              # 뷰포트 세로(px)
# =====================================================================


def pick_svg_file() -> Path:
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    selected = filedialog.askopenfilename(
        title="변환할 SVG 파일을 선택하세요",
        filetypes=[("SVG files", "*.svg"), ("All files", "*.*")],
    )
    root.destroy()
    if not selected:
        sys.exit("취소되었습니다.")
    return Path(selected).resolve()


HTML_TEMPLATE = """<!DOCTYPE html>
<html>
<head>
<style>
  html, body {{
    margin: 0;
    padding: 0;
    background: transparent;
  }}
  body {{
    display: grid;
    place-items: center;
    height: 100vh;
  }}
  svg {{
    width: 100vmin;
    height: 100vmin;
  }}
</style>
</head>
<body>
{svg}
</body>
</html>
"""


def render_frames(svg_markup: str, frames_dir: Path, total_frames: int) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        html_path = Path(tmp) / "index.html"
        html_path.write_text(HTML_TEMPLATE.format(svg=svg_markup), encoding="utf-8")

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(
                viewport={"width": WIDTH, "height": HEIGHT}
            )
            page = context.new_page()
            page.goto(html_path.as_uri())

            page.evaluate(
                """
                () => {
                    const svg = document.querySelector('svg');
                    if (!svg) throw new Error('No <svg> element found');
                    svg.pauseAnimations();
                    svg.setCurrentTime(0);
                }
                """
            )

            for frame in range(total_frames):
                t = frame / FRAMERATE
                page.evaluate(
                    "t => document.querySelector('svg').setCurrentTime(t)", t
                )
                frame_path = frames_dir / f"frame-{frame:05d}.png"
                page.screenshot(path=str(frame_path), omit_background=True)
                pct = (frame + 1) / total_frames * 100
                sys.stdout.write(
                    f"\r캡처 중: {pct:5.1f}% ({frame + 1}/{total_frames})"
                )
                sys.stdout.flush()
            sys.stdout.write("\n")
            browser.close()


def encode_prores(frames_dir: Path, output_path: Path) -> None:
    cmd = [
        "ffmpeg", "-y",
        "-framerate", str(FRAMERATE),
        "-i", str(frames_dir / "frame-%05d.png"),
        "-c:v", "prores_ks",
        "-profile:v", "4444",
        "-pix_fmt", "yuva444p10le",
        str(output_path),
    ]
    subprocess.run(cmd, check=True)


def main() -> None:
    if shutil.which("ffmpeg") is None:
        sys.exit("ffmpeg를 PATH에서 찾을 수 없습니다. 먼저 ffmpeg를 설치하세요.")

    svg_path = pick_svg_file()
    if not svg_path.is_file():
        sys.exit(f"SVG 파일을 찾을 수 없습니다: {svg_path}")
    print(f"입력 파일: {svg_path}")

    svg_markup = svg_path.read_text(encoding="utf-8")
    total_frames = FRAMERATE * DURATION

    with tempfile.TemporaryDirectory() as tmp:
        frames_dir = Path(tmp) / "frames"
        frames_dir.mkdir()
        render_frames(svg_markup, frames_dir, total_frames)
        print("ffmpeg로 인코딩 중...")
        encode_prores(frames_dir, Path(OUTPUT_PATH))

    print(f"완료: {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
