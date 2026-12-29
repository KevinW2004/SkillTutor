---
name: paperbanana-vector
description: "Top-venue academic figure generation & vector tracing pipeline combining PaperBanana's multi-stage aesthetic workflow (Retriever -> Planner -> Stylist -> Visual Prototype -> Critic) with automated editable vector reconstruction (.drawio / .svg / .pdf). Use whenever creating or refining paper Teasers, Overview/Method diagrams, architecture schematics, statistical plots, or tracing an existing raster/AI-generated figure into a clean, editable Draw.io + SVG + PDF vector master."
---

# PaperBanana-Vector: Top-Venue Aesthetics + 100% Editable Vector Delivery

A unified academic figure workflow inspired by **PaperBanana** (NeurIPS/ICML visual aesthetics & multi-agent critique) fused with **Draw.io / SVG vector engineering** (inspired by *Scientific-Figure-Design*, *AutoIllustrate*, and *AutoFigure-Edit*).

**Core Guarantee**: Every figure—including **Teasers, Overviews, Method diagrams, and Statistical Plots**—ends as a **100% editable vector source** (`.drawio` or Python script) plus publication-ready `.pdf` (LaTeX) and `.svg` (Figma / PowerPoint / Illustrator), eliminating manual redrawing.

Skill root: `~/.agents/skills/paperbanana-vector/`
- Aesthetic guidelines: `references/aesthetic-guidelines.md`
- Draw.io XML & tracing spec: `references/drawio-vector-spec.md`
- Visual critic rubric: `references/critic-rubric.md`
- Palette templates: `assets/palettes.yaml`
- Vector icon catalog: `assets/icons.json`
- Scripts: `scripts/validate_drawio.py`, `scripts/render_drawio.py`, `scripts/svg_icon_helper.py`

---

## Mode Selection (Choose First)

1. **Mode A — Visual Prototype → Vector Trace (Default for Teaser / Figure 1 / Rich Overview / Concept Diagrams)**
   Run all 6 stages: generate a high-aesthetic PaperBanana-style visual prototype first, then trace & reconstruct it into a crisp 4-layer editable `.drawio` + `.svg` + `.pdf`, verified by deterministic lint + side-by-side Visual Critic.
2. **Mode B — Direct Vector Pipeline (Structured Architecture / Algorithm / System Pipelines)**
   Skip Stage 4 raster prototyping when topology is already clear; run `Stage 1 → 2 → 3 → 5 (Direct .drawio) → 6 (Lint + Visual Critic)`.
3. **Mode C — Trace Existing Image ("一键描图")**
   When the user provides an existing PaperBanana / AI-generated PNG, PPT screenshot, or hand sketch: inspect it via `read_file`, lock palette (Stage 3), then jump straight to **Stage 5 (4-Layer Vector Trace)** + **Stage 6 (Side-by-Side Visual Critic)**.
4. **Mode D — Statistical / Experimental Plots (Bar / Line / Scatter / Heatmap / Ablation)**
   **NEVER** use an image-generation model for numerical plots. Load the paper's frozen `paper-palette.yaml` and write clean Python (`matplotlib`/`seaborn`) using `Plus Jakarta Sans` (`plt.rcParams['font.sans-serif'] = ['Plus Jakarta Sans', 'Avenir Next']`, `plt.rcParams['pdf.fonttype'] = 42`, `plt.rcParams['svg.fonttype'] = 'none'`) so text stays crisp and editable in Illustrator/Figma, plus a 300 dpi `_preview.png` inspected by Visual Critic.

---

## The 6-Stage Closed-Loop Pipeline

Before starting, read `references/aesthetic-guidelines.md` and `references/drawio-vector-spec.md`.

### Stage 1: Claim Contract & Retriever
- **Lock the Figure Contract** (state briefly before drawing):
  - **5-Second Takeaway**: What single insight must a reviewer grasp immediately?
  - **Column Target**: Single-column (`~480px` wide) or double-column (`~1040px` wide, typical aspect `2.0:1–2.7:1`).
  - **Canonical Symbols**: Exact variable names, module names, and panel labels `(a), (b), (c)` that must not drift from the paper text.
- **Retriever**: If the user gave a reference figure or existing paper figure, extract its layout rhythm and visual conventions. Otherwise pick a canonical layout archetype from `references/aesthetic-guidelines.md` (Horizontal Pipeline, Teaser Before/After, Closed-Loop Multi-Agent, Dual-Branch Fusion, or Macro+Micro Zoom-In).

### Stage 2: Planner (Structure & Flow Blueprint)
Produce a concise structural blueprint (do not jump straight into XML):
- **Stages / Panels (L0)** and their spatial order (left-to-right or top-to-bottom).
- **Module Cards (L1)** with short 2–5 word titles + optional 6–10 word subtitles (never full sentences).
- **Visual Metaphors / Micro-Visuals (L2)** needed so the figure feels rich rather than plain boxes (e.g., attention heatmap, token chips, tensor cube, database, agent icon, mini curve).
- **Directed Edges (L3)**: exact `source -> target` pairs, edge type (solid forward vs. dashed feedback/skip), and short edge labels.

### Stage 3: Stylist & Frozen Style Contract (Palette + 2+1 Typography)
- Check whether the paper workspace already has a `paper-palette.yaml`.
  - If **yes**, load and obey its colors and typography mode strictly (zero cross-figure drift).
  - If **no**, pick the best-fit preset from `assets/palettes.yaml` (default palette: `neurips_soft_pastel`; default typography mode: `hybrid_default` = `Comic Neue` for stage/panel/narrative titles + `Plus Jakarta Sans` for crisp module body/subtitles + `Maple Mono` for tensor shapes/code tags), bind semantic slots to this paper's concepts, and save `paper-palette.yaml` in the figure output directory.
- Reserve `ours_highlight` **strictly** for the paper's novel contribution / key win. Never regress to generic `Helvetica` / `Arial`.

### Stage 4: Visual Prototype (Mode A Only — PaperBanana Aesthetic Anchor)
- Synthesize a crisp visual design brief combining Stage 2 (layout) + Stage 3 (NeurIPS flat pastel aesthetic, pure white `#FFFFFF` background, clean typography, subtle rounded containers, clear left-to-right flow, micro-illustrations).
- Invoke the `image-generator` subagent to generate `<name>_prototype.png` (prefer wide 16:9 / 21:9 for double-column Teaser/Overview).
- Inspect `<name>_prototype.png` via `read_file`:
  - Evaluate **composition, visual hierarchy, balance, and aesthetic appeal**.
  - Ignore minor text typos in the raster prototype (Stage 5 will replace every word with crisp editable vector text!).
  - Only regenerate once if the layout or visual metaphor is fundamentally weak.

### Stage 5: 4-Layer Vector Tracing & Reconstruction (".drawio 描图")
Reconstruct the design (tracing `<name>_prototype.png` in Mode A/C, or building directly in Mode B) into an **uncompressed** `<name>.drawio` file strictly following `references/drawio-vector-spec.md`:

1. **L0 — Stage Containers**: Rounded dashed/hairline background zones (`container=1;collapsible=0`) with bold top-left panel/stage titles. Put child nodes inside their parent container with relative coordinates so dragging a stage moves everything cleanly.
2. **L1 — Module Cards**: Snap coordinates to an `8px`/`10px` grid; unify sibling heights and baselines; use soft pastel fills + 1.5px semantic borders + our locked **2+1 typography** (`Plus Jakarta Sans` body, `Comic Neue` stage/focal titles, `Maple Mono` for code/dimensions).
3. **L2 — Vector Icons & Micro-Visuals (Key to Avoiding "Plain Flowchart" Look)**:
   - Use `scripts/svg_icon_helper.py` to generate Draw.io-safe inline vector SVG styles (`image=data:image/svg+xml,<base64>` — **NEVER** include `;base64`!).
   - For bespoke micro-illustrations seen in the prototype (e.g., 3×3 heatmaps, token chips, stacked tensors, mini before/after charts, decision trees), write tiny clean standalone `.svg` snippets and embed them via `scripts/svg_icon_helper.py file <snippet.svg>`—or compose them with clean mxGraph primitives.
   - Only if a Teaser contains an irreducibly photorealistic inset (e.g., real photo, 3D scene render, microscopy image), crop that inset cleanly and mount it inside a vector card frame; every surrounding frame, arrow, badge, and label MUST remain editable vector.
4. **L3 — Connectors, Labels & Math**:
   - Every edge MUST declare `edgeStyle=orthogonalEdgeStyle;rounded=1;` and explicit `exitX/exitY/entryX/entryY` ports. Use `<Array as="points">` waypoints for feedback/skip arcs so no line slices through a box.
   - Use **HTML + Unicode math** (`<i>x</i><sub><i>t</i></sub>`, `∑`, `ℒ`, `θ`, `→`, `⊕`) inside `html=1` labels (`math="0"`) so offline CLI export never leaks raw `$$...$$` and text stays editable in Draw.io / Figma / PPT.

### Stage 6: Deterministic Lint + Visual Critic Closed Loop
Never deliver an unrendered or uninspected `.drawio` file. Run this exact loop (up to **3 iterations**):

1. **Static Lint**:
   ```bash
   python3 ~/.agents/skills/paperbanana-vector/scripts/validate_drawio.py <name>.drawio --palette paper-palette.yaml
   ```
   Fix all `[ERROR]` items and any genuine `[WARN]` items (overlap, text clipping, missing edge ports, color drift).
2. **Headless Render** (fast PNG preview during iteration; full SVG+PDF on final pass):
   ```bash
   # During iteration:
   python3 ~/.agents/skills/paperbanana-vector/scripts/render_drawio.py <name>.drawio --only-preview
   # Final export (PNG + SVG + cropped PDF):
   python3 ~/.agents/skills/paperbanana-vector/scripts/render_drawio.py <name>.drawio
   ```
3. **Visual Critic Inspection**:
   - Call `read_file` on `<name>_preview.png` (and compare against `<name>_prototype.png` in Mode A/C).
   - Score strictly against `references/critic-rubric.md` (Faithfulness, Visual Fidelity, Readability, Aesthetics & Editability).
   - If any Critical Defect exists or any axis < 4/5, list concrete coordinate/style patches, edit `<name>.drawio`, and repeat Steps 1–3.
4. **Final Export & Verification**:
   - Once Visual Critic passes, run full `render_drawio.py <name>.drawio` (without `--only-preview`) to generate the final `<name>.svg` and `<name>.pdf`.

---

## Delivery Checklist
Present the user with clickable links to:
1. **Editable Vector Source**: `<name>.drawio` (open directly in Draw.io Desktop to nudge boxes, edit text, or recolor)
2. **Vector Interchange Master**: `<name>.svg` (drag directly into Figma, PowerPoint, or Illustrator to ungroup & edit)
3. **LaTeX-Ready Vector PDF**: `<name>.pdf` (cropped vector PDF ready for `\includegraphics[width=\textwidth]{...}`)
4. **Frozen Palette**: `paper-palette.yaml` (reused automatically for subsequent figures in the same paper)
5. *(Mode A only)* **Visual Prototype Reference**: `<name>_prototype.png` + brief summary of Critic fixes made during tracing.
