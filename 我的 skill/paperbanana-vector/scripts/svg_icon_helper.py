#!/usr/bin/env python3
"""
svg_icon_helper.py — Build Draw.io-safe inline vector SVG styles & cells.

CRITICAL DRAW.IO RULE:
mxGraph splits style strings on ';'. Therefore `image=data:image/svg+xml;base64,...`
silently BREAKS and renders blank! Always omit `;base64` -> `image=data:image/svg+xml,<b64>`.

Usage:
  python3 svg_icon_helper.py list
  python3 svg_icon_helper.py icon brain --stroke "#2563EB" --fill "#EFF6FF"
  python3 svg_icon_helper.py icon grid_matrix --stroke "#EA580C" --fill "#FFF7ED" --cell-id icon_attn --x 50 --y 58 --size 26 --parent stage_1
  python3 svg_icon_helper.py file custom_heatmap.svg --cell-id micro_hm --x 200 --y 120 --width 80 --height 60
"""

import argparse
import base64
import json
import os
import sys
from pathlib import Path

ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"
ICONS_PATH = ASSETS_DIR / "icons.json"


def load_icons() -> dict:
    if not ICONS_PATH.exists():
        sys.exit(f"Error: icons catalog not found at {ICONS_PATH}")
    with open(ICONS_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def encode_svg_data_uri(svg_text: str) -> str:
    b64 = base64.b64encode(svg_text.strip().encode("utf-8")).decode("ascii")
    # Intentionally NO ';base64' because mxGraph style uses ';' as delimiter
    return f"data:image/svg+xml,{b64}"


def build_style(data_uri: str) -> str:
    return (
        "shape=image;verticalLabelPosition=bottom;verticalAlign=top;"
        f"imageAspect=0;aspect=fixed;image={data_uri};"
    )


def build_mxcell(cell_id: str, style: str, x: float, y: float, w: float, h: float, parent: str) -> str:
    return (
        f'<mxCell id="{cell_id}" value="" style="{style}" vertex="1" parent="{parent}">\n'
        f'  <mxGeometry x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" as="geometry" />\n'
        f"</mxCell>"
    )


def main():
    parser = argparse.ArgumentParser(description="Draw.io-safe inline vector SVG helper.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("list", help="List available built-in vector icons.")

    p_icon = sub.add_parser("icon", help="Encode a built-in icon with custom stroke/fill.")
    p_icon.add_argument("name", help="Icon name from icons.json")
    p_icon.add_argument("--stroke", default="#2563EB", help="Hex stroke color (default: #2563EB)")
    p_icon.add_argument("--fill", default="none", help="Hex fill color or 'none' (default: none)")
    p_icon.add_argument("--cell-id", default=None, help="If set, emit full <mxCell> XML snippet")
    p_icon.add_argument("--parent", default="1", help="Parent cell ID (default: 1)")
    p_icon.add_argument("--x", type=float, default=0)
    p_icon.add_argument("--y", type=float, default=0)
    p_icon.add_argument("--size", type=float, default=24)

    p_file = sub.add_parser("file", help="Encode any custom .svg file into a Draw.io-safe style/cell.")
    p_file.add_argument("svg_path", help="Path to custom .svg file")
    p_file.add_argument("--cell-id", default=None, help="If set, emit full <mxCell> XML snippet")
    p_file.add_argument("--parent", default="1", help="Parent cell ID (default: 1)")
    p_file.add_argument("--x", type=float, default=0)
    p_file.add_argument("--y", type=float, default=0)
    p_file.add_argument("--width", type=float, default=48)
    p_file.add_argument("--height", type=float, default=48)

    args = parser.parse_args()

    if args.cmd == "list":
        icons = load_icons()
        print(f"Available icons ({len(icons)}):")
        for k in sorted(icons.keys()):
            print(f"  - {k}")
        return

    if args.cmd == "icon":
        icons = load_icons()
        if args.name not in icons:
            sys.exit(f"Error: unknown icon '{args.name}'. Run `list` to inspect available icons.")
        svg = icons[args.name].format(stroke=args.stroke, fill=args.fill)
        uri = encode_svg_data_uri(svg)
        style = build_style(uri)
        if args.cell_id:
            print(build_mxcell(args.cell_id, style, args.x, args.y, args.size, args.size, args.parent))
        else:
            print(style)
        return

    if args.cmd == "file":
        p = Path(args.svg_path)
        if not p.exists():
            sys.exit(f"Error: SVG file not found: {p}")
        svg = p.read_text(encoding="utf-8")
        uri = encode_svg_data_uri(svg)
        style = build_style(uri)
        if args.cell_id:
            print(build_mxcell(args.cell_id, style, args.x, args.y, args.width, args.height, args.parent))
        else:
            print(style)


if __name__ == "__main__":
    main()
