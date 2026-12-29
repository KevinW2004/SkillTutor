#!/usr/bin/env python3
"""
validate_drawio.py — Deterministic quality gate for PaperBanana-Vector .drawio diagrams.

Checks:
  1. Valid uncompressed XML with mandatory root cells id="0" and id="1"
  2. Unique IDs, valid parent/source/target references, vertex vs edge exclusivity
  3. Draw.io semicolon bug detection (`data:image/svg+xml;base64`)
  4. Offline MathJax leak detection (`$$...$$` or `\\(...\\)`)
  5. Positive geometry dimensions for vertices
  6. Substantial accidental overlap detection among non-container sibling vertices
  7. Text clipping / overflow risk estimation
  8. Explicit edge routing style & port anchoring (exitX/exitY/entryX/entryY)
  9. Minimum legible font size check (>= 9.5px)
 10. Optional frozen palette hex compliance check (`--palette paper-palette.yaml`)
 11. Local font availability & 2+1 typography hygiene check (prevents silent fallback to Arial/Helvetica)

Exit code: 0 if no ERRORs (and no WARNs when `--strict` is set), else 1.
"""

import argparse
import html
import os
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

PREFERRED_FONTS = {"plus jakarta sans", "comic neue", "maple mono", "lxgw wenkai"}
GENERIC_FALLBACK_FONTS = {"arial", "helvetica", "times new roman", "comic sans ms"}


def discover_local_font_tokens() -> set:
    """Scan macOS / Linux font directories and return normalized filename tokens for quick existence check."""
    font_dirs = [
        Path.home() / "Library" / "Fonts",
        Path("/Library/Fonts"),
        Path("/System/Library/Fonts"),
        Path("/System/Library/Fonts/Supplemental"),
        Path.home() / ".local" / "share" / "fonts",
        Path("/usr/share/fonts"),
    ]
    tokens = set()
    for d in font_dirs:
        if not d.exists():
            continue
        for p in d.rglob("*"):
            if p.suffix.lower() in {".ttf", ".otf", ".ttc", ".woff2"}:
                norm = re.sub(r"[^a-z0-9]", "", p.stem.lower())
                tokens.add(norm)
    return tokens


def is_font_installed(font_name: str, local_tokens: set) -> bool:
    norm = re.sub(r"[^a-z0-9]", "", font_name.lower())
    if not norm:
        return True
    # Standard system aliases always present on macOS
    if norm in {"helvetica", "helveticaneue", "arial", "avenirnext", "sfpro", "sfmono", "menlo", "optima", "georgia"}:
        return True
    return any(norm in tok for tok in local_tokens)


def parse_style(style_str: str) -> dict:
    res = {}
    if not style_str:
        return res
    for part in style_str.split(";"):
        part = part.strip()
        if not part:
            continue
        if "=" in part:
            k, v = part.split("=", 1)
            res[k.strip()] = v.strip()
        else:
            res[part] = "1"
    return res


def strip_html_lines(val: str) -> list:
    if not val:
        return []
    text = html.unescape(val)
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.I)
    text = re.sub(r"</(div|p|tr|li)>", "\n", text, flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    return lines


def load_palette_hexes(palette_path: Path) -> set:
    content = palette_path.read_text(encoding="utf-8")
    hexes = {m.upper() for m in re.findall(r"#[0-9A-Fa-f]{6}\b", content)}
    # Always allow standard neutral white/black/none
    hexes.update({"#FFFFFF", "#000000"})
    return hexes


def compute_abs_boxes(cells: dict) -> dict:
    """Resolve absolute (x, y, w, h) for every vertex by walking parent chain."""
    abs_boxes = {}

    def get_origin(cid):
        if cid in ("0", "1", None) or cid not in cells:
            return 0.0, 0.0
        c = cells[cid]
        px, py = get_origin(c["parent"])
        return px + c["x"], py + c["y"]

    for cid, c in cells.items():
        if c["is_vertex"] and c["has_geom"]:
            px, py = get_origin(c["parent"])
            abs_boxes[cid] = (px + c["x"], py + c["y"], c["w"], c["h"])
    return abs_boxes


def box_overlap_area(a, b) -> float:
    ax1, ay1, aw, ah = a
    bx1, by1, bw, bh = b
    ax2, ay2 = ax1 + aw, ay1 + ah
    bx2, by2 = bx1 + bw, by1 + bh
    ix = min(ax2, bx2) - max(ax1, bx1)
    iy = min(ay2, by2) - max(ay1, by1)
    if ix <= 0 or iy <= 0:
        return 0.0
    return ix * iy


def validate_file(drawio_path: Path, palette_path: Path = None, strict: bool = False) -> int:
    errors = []
    warnings = []

    if not drawio_path.exists():
        print(f"[ERROR] File not found: {drawio_path}")
        return 1

    raw = drawio_path.read_text(encoding="utf-8")
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as e:
        print(f"[ERROR] Invalid XML: {e}")
        return 1

    diagrams = root.findall(".//diagram")
    if not diagrams:
        errors.append("Missing <diagram> element inside <mxfile>.")
    for idx, diag in enumerate(diagrams):
        model = diag.find("mxGraphModel")
        if model is None:
            text_payload = (diag.text or "").strip()
            if text_payload:
                errors.append(
                    f"Diagram #{idx+1} appears compressed (no inline <mxGraphModel>). "
                    "Always save uncompressed XML."
                )
            else:
                errors.append(f"Diagram #{idx+1} missing <mxGraphModel>.")
            continue

        root_el = model.find("root")
        if root_el is None:
            errors.append(f"Diagram #{idx+1} missing <root> inside <mxGraphModel>.")
            continue

        cells = {}
        seen_ids = set()
        mxcells = root_el.findall("mxCell")
        for el in mxcells:
            cid = el.get("id")
            if not cid:
                errors.append("Found <mxCell> without an 'id' attribute.")
                continue
            if cid in seen_ids:
                errors.append(f"Duplicate mxCell id='{cid}'.")
            seen_ids.add(cid)

            is_vertex = el.get("vertex") == "1"
            is_edge = el.get("edge") == "1"
            if is_vertex and is_edge:
                errors.append(f"Cell '{cid}' has both vertex='1' and edge='1'.")

            style_raw = el.get("style", "")
            style = parse_style(style_raw)
            value = el.get("value", "")

            geom = el.find("mxGeometry")
            has_geom = geom is not None
            x = float(geom.get("x", 0)) if (has_geom and geom.get("x") is not None) else 0.0
            y = float(geom.get("y", 0)) if (has_geom and geom.get("y") is not None) else 0.0
            w = float(geom.get("width", 0)) if (has_geom and geom.get("width") is not None) else 0.0
            h = float(geom.get("height", 0)) if (has_geom and geom.get("height") is not None) else 0.0

            cells[cid] = {
                "id": cid,
                "parent": el.get("parent"),
                "source": el.get("source"),
                "target": el.get("target"),
                "is_vertex": is_vertex,
                "is_edge": is_edge,
                "style_raw": style_raw,
                "style": style,
                "value": value,
                "has_geom": has_geom,
                "x": x,
                "y": y,
                "w": w,
                "h": h,
                "children": [],
            }

        # Check mandatory roots
        if "0" not in cells:
            errors.append("Missing mandatory root cell id='0'.")
        if "1" not in cells:
            errors.append("Missing mandatory default layer cell id='1'.")

        # Build parent->children map & verify references
        for cid, c in cells.items():
            if cid == "0":
                continue
            p = c["parent"]
            if p and p not in cells:
                errors.append(f"Cell '{cid}' references missing parent='{p}'.")
            elif p:
                cells[p]["children"].append(cid)

            if c["is_edge"]:
                if c["source"] and c["source"] not in cells:
                    errors.append(f"Edge '{cid}' references missing source='{c['source']}'.")
                if c["target"] and c["target"] not in cells:
                    errors.append(f"Edge '{cid}' references missing target='{c['target']}'.")

        allowed_hexes = load_palette_hexes(palette_path) if palette_path else None
        local_font_tokens = discover_local_font_tokens()
        warned_fonts = set()

        # Per-cell checks
        for cid, c in cells.items():
            if cid in ("0", "1"):
                continue

            style_raw = c["style_raw"]
            style = c["style"]
            val = c["value"]

            # 1. Semicolon data-URI trap
            if "data:image/svg+xml;base64" in style_raw or "data:image/png;base64" in style_raw:
                errors.append(
                    f"Cell '{cid}' uses ';base64' inside mxGraph style, which breaks Draw.io parsing! "
                    "Remove ';base64' (use `image=data:image/svg+xml,<b64>` via svg_icon_helper.py)."
                )

            # 2. MathJax offline leak
            if "$$" in val or r"\(" in val or r"\)" in val:
                msg = (
                    f"Cell '{cid}' contains MathJax delimiters ($$ or \\(...\\)), which leak as raw text "
                    "in offline Draw.io CLI export. Use HTML+Unicode math (e.g., <i>x</i><sub>i</sub>) or inline SVG."
                )
                if strict:
                    errors.append(msg)
                else:
                    warnings.append(msg)

            # 3. Palette check
            if allowed_hexes is not None:
                for key in ("fillColor", "strokeColor", "fontColor"):
                    col = style.get(key, "")
                    if re.fullmatch(r"#[0-9A-Fa-f]{6}", col) and col.upper() not in allowed_hexes:
                        warnings.append(
                            f"Cell '{cid}' {key}={col} is not in frozen palette {palette_path.name}."
                        )

            # 4. Font size & typography hygiene check
            fs = style.get("fontSize")
            if fs is not None:
                try:
                    fs_val = float(fs)
                    if fs_val < 9.5:
                        warnings.append(
                            f"Cell '{cid}' fontSize={fs_val} is smaller than 9.5px (risks illegibility in paper print)."
                        )
                except ValueError:
                    pass

            # Check fontFamily in style and inline <font face="...">
            cell_fonts = []
            if "fontFamily" in style and style["fontFamily"]:
                cell_fonts.append(style["fontFamily"])
            for m in re.findall(r'face=["\']([^"\']+)["\']', html.unescape(val), flags=re.I):
                cell_fonts.append(m.strip())
            for fn in cell_fonts:
                fn_low = fn.lower()
                if fn_low in GENERIC_FALLBACK_FONTS and fn_low not in warned_fonts:
                    warned_fonts.add(fn_low)
                    warnings.append(
                        f"Font '{fn}' is a generic fallback (first seen in '{cid}'). "
                        "Use the locked 2+1 typography system: 'Plus Jakarta Sans', 'Comic Neue', or 'Maple Mono'."
                    )
                elif local_font_tokens and not is_font_installed(fn, local_font_tokens) and fn_low not in warned_fonts:
                    warned_fonts.add(fn_low)
                    warnings.append(
                        f"Font '{fn}' (used in '{cid}') was not found in local font directories — "
                        "Draw.io CLI may silently fall back to Arial/Helvetica!"
                    )

            if c["is_vertex"]:
                # Geometry validity
                if not c["has_geom"] or c["w"] <= 0 or c["h"] <= 0:
                    errors.append(f"Vertex '{cid}' has missing or non-positive geometry (w={c['w']}, h={c['h']}).")

                # Text clipping risk heuristic (skip containers with children and pure images)
                is_container = style.get("container") == "1" or len(c["children"]) > 0
                is_image = style.get("shape") == "image"
                lines = strip_html_lines(val)
                if lines and not is_container and not is_image and c["w"] > 0 and c["h"] > 0:
                    fs_val = float(style.get("fontSize", 12))
                    spacing_l = float(style.get("spacingLeft", 6))
                    spacing_r = float(style.get("spacingRight", 6))
                    avail_w = max(10.0, c["w"] - spacing_l - spacing_r - 8.0)
                    # Estimate wrapped line count
                    est_lines = 0
                    char_w = fs_val * 0.54
                    for ln in lines:
                        # Wide CJK chars count ~1.7x
                        eff_len = sum(1.7 if ord(ch) > 0x2E80 else 1.0 for ch in ln)
                        needed_w = eff_len * char_w
                        est_lines += max(1, int((needed_w / avail_w) + 0.92))
                    needed_h = est_lines * (fs_val * 1.32) + 8.0
                    if needed_h > c["h"] * 1.15:
                        warnings.append(
                            f"Vertex '{cid}' may clip text (box {c['w']:g}x{c['h']:g}, "
                            f"est. {est_lines} lines needing ~{needed_h:.0f}px height; text='{lines[0][:30]}...')."
                        )

            if c["is_edge"]:
                if "edgeStyle" not in style:
                    warnings.append(
                        f"Edge '{cid}' omits `edgeStyle=orthogonalEdgeStyle` (may create messy diagonal crossings)."
                    )
                if c["source"] and ("exitX" not in style or "exitY" not in style):
                    warnings.append(
                        f"Edge '{cid}' omits explicit exit anchor (`exitX`/`exitY`)."
                    )
                if c["target"] and ("entryX" not in style or "entryY" not in style):
                    warnings.append(
                        f"Edge '{cid}' omits explicit entry anchor (`entryX`/`entryY`)."
                    )

        # 5. Sibling vertex overlap check (same parent, neither is container nor pure icon/badge <= 36px)
        abs_boxes = compute_abs_boxes(cells)
        by_parent = {}
        for cid, c in cells.items():
            if not c["is_vertex"] or cid not in abs_boxes:
                continue
            is_container = c["style"].get("container") == "1" or len(c["children"]) > 0
            is_decorative = (
                c["style"].get("shape") == "image"
                or c["style"].get("text") == "1"
                or (c["w"] <= 40 and c["h"] <= 40)
            )
            if is_container or is_decorative:
                continue
            by_parent.setdefault(c["parent"], []).append(cid)

        for parent_id, siblings in by_parent.items():
            for i in range(len(siblings)):
                for j in range(i + 1, len(siblings)):
                    c1, c2 = siblings[i], siblings[j]
                    b1, b2 = abs_boxes[c1], abs_boxes[c2]
                    ov = box_overlap_area(b1, b2)
                    min_area = min(b1[2] * b1[3], b2[2] * b2[3])
                    if min_area > 0 and ov / min_area > 0.12:
                        warnings.append(
                            f"Vertices '{c1}' and '{c2}' (parent='{parent_id}') overlap by "
                            f"{(ov / min_area) * 100:.0f}% — check coordinates to prevent collision."
                        )

    # Summary output
    print(f"=== Draw.io Validation: {drawio_path.name} ===")
    print(f"Errors: {len(errors)} | Warnings: {len(warnings)}")
    for e in errors:
        print(f"  [ERROR] {e}")
    for w in warnings:
        print(f"  [WARN]  {w}")

    if errors:
        return 1
    if strict and warnings:
        return 1
    print("PASS")
    return 0


def main():
    parser = argparse.ArgumentParser(description="Validate a PaperBanana-Vector .drawio file.")
    parser.add_argument("drawio_file", type=Path, help="Path to .drawio file")
    parser.add_argument("--palette", type=Path, default=None, help="Optional frozen paper-palette.yaml")
    parser.add_argument("--strict", action="store_true", help="Treat warnings as errors")
    args = parser.parse_args()
    sys.exit(validate_file(args.drawio_file, args.palette, args.strict))


if __name__ == "__main__":
    main()
