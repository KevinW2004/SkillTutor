#!/usr/bin/env python3
"""
render_drawio.py — Headless vector & review renderer using local Draw.io Desktop CLI.

Exports from `<stem>.drawio`:
  - `<stem>_preview.png` (2x HiDPI PNG with border for Visual Critic inspection)
  - `<stem>.svg`         (Vector master with embedded fonts & vector icons — Figma/PPT/Illustrator ready)
  - `<stem>.pdf`         (Cropped vector PDF — ready for LaTeX `\\includegraphics`)

Usage:
  python3 render_drawio.py figure1.drawio
  python3 render_drawio.py figure1.drawio --only-preview
  python3 render_drawio.py figure1.drawio --out-dir ./exports --scale 3 --border 16
"""

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

MAC_DRAWIO = Path("/Applications/draw.io.app/Contents/MacOS/draw.io")


def find_drawio() -> str:
    if MAC_DRAWIO.exists():
        return str(MAC_DRAWIO)
    for name in ("drawio", "draw.io"):
        found = shutil.which(name)
        if found:
            return found
    sys.exit(
        "Error: Draw.io Desktop CLI not found.\n"
        "Install Draw.io Desktop (e.g., `brew install --cask drawio`) so "
        "`/Applications/draw.io.app/Contents/MacOS/draw.io` or `drawio` is available."
    )


def run_export(cmd: list, label: str):
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        print(f"[FAIL] {label}:")
        print(res.stdout)
        print(res.stderr)
        sys.exit(res.returncode)
    print(f"[OK] {label}")


def main():
    parser = argparse.ArgumentParser(description="Export .drawio to PNG preview, SVG, and cropped PDF.")
    parser.add_argument("input_file", type=Path, help="Input .drawio file")
    parser.add_argument("--out-dir", type=Path, default=None, help="Output directory (default: same as input)")
    parser.add_argument("--scale", type=float, default=2.0, help="PNG preview scale factor (default: 2.0)")
    parser.add_argument("--border", type=int, default=16, help="Border padding in px (default: 16)")
    parser.add_argument("--only-preview", action="store_true", help="Fast mode: only render _preview.png")
    parser.add_argument("--embed-diagram", action="store_true", help="Embed editable .drawio inside SVG/PDF")
    args = parser.parse_args()

    inp = args.input_file.resolve()
    if not inp.exists():
        sys.exit(f"Error: input file not found: {inp}")

    out_dir = (args.out_dir or inp.parent).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = inp.stem

    drawio = find_drawio()
    png_out = out_dir / f"{stem}_preview.png"
    svg_out = out_dir / f"{stem}.svg"
    pdf_out = out_dir / f"{stem}.pdf"

    # 1. HiDPI PNG preview for Visual Critic
    run_export(
        [
            drawio, "-x", "-f", "png",
            "--scale", str(args.scale),
            "--border", str(args.border),
            "--normalize",
            "-o", str(png_out),
            str(inp),
        ],
        f"PNG preview -> {png_out}",
    )

    if args.only_preview:
        return

    # 2. Editable Vector SVG (for Figma / PowerPoint / Illustrator / Web)
    svg_cmd = [
        drawio, "-x", "-f", "svg",
        "--border", str(args.border),
        "--embed-svg-fonts", "true",
        "--embed-svg-images",
        "--normalize",
        "-o", str(svg_out),
        str(inp),
    ]
    if args.embed_diagram:
        svg_cmd.insert(2, "--embed-diagram")
    run_export(svg_cmd, f"Vector SVG  -> {svg_out}")

    # 3. Cropped Vector PDF (for LaTeX \includegraphics)
    pdf_cmd = [
        drawio, "-x", "-f", "pdf",
        "--crop",
        "--border", str(args.border),
        "--normalize",
        "-o", str(pdf_out),
        str(inp),
    ]
    if args.embed_diagram:
        pdf_cmd.insert(2, "--embed-diagram")
    run_export(pdf_cmd, f"Vector PDF  -> {pdf_out}")


if __name__ == "__main__":
    main()
