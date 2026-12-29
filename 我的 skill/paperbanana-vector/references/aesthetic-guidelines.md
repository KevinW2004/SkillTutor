# Top-Venue Academic Aesthetic Guidelines (PaperBanana × Scientific-Figure-Design)

These guidelines synthesize the visual principles of **PaperBanana** (NeurIPS/ICML/CVPR aesthetic benchmarking) and **Scientific-Figure-Design** (frozen palette contracts & publication typography).

## 1. Claim-First & Five-Second Takeaway
Before drawing a single shape, lock down a **Figure Contract**:
- **Core Claim**: One crisp sentence stating what the reader must understand in 5 seconds.
- **Target Width**:
  - Single-column figure (`~3.3 in` / `84 mm`): Canvas width `440–520 px`, max 2–3 horizontal columns, minimal text.
  - Double-column figure (`~6.8 in` / `172 mm`, typical for Teaser / Overview): Canvas width `960–1160 px`, height `340–560 px` (keep aspect ratio clean, ~`2.0:1` to `2.8:1` so it doesn't eat half a page vertically).
- **Panel Structure**: If multi-panel, label panels explicitly as **(a)**, **(b)**, **(c)** in top-left corners with bold sans-serif badges.

## 2. The "NeurIPS Look" Visual Hierarchy
1. **Pure White Canvas (`#FFFFFF`)**: Never use dark themes, heavy gradients, or noisy textured backgrounds.
2. **Soft Pastel Fills + Crisp Darker Strokes**:
   - Module fills use ultra-light tints (luminance > 92%), paired with medium-saturation 1.5px borders (`strokeWidth=1.5`).
   - Reserve **one** accent hue (`ours_highlight`) strictly for the paper's novel mechanism or key takeaway. Keep everything else calm and neutral.
   - **Never** use default primary colors (`#FF0000`, `#00FF00`, `#0000FF`, bright yellow `#FFFF00`) or rainbow boxes where every box has a random color.
3. **3-Tier Containment Depth**:
   - **L0 Stage Container**: Light cool gray (`#F8FAFC`) or very soft tinted backdrop, dashed or hairline solid border (`strokeWidth=1`, `dashed=1;dashPattern=6 4`), rounded corners (`arcSize=8`), with a clean pill/tag label at top-left.
   - **L1 Primary Module Card**: White or soft semantic tint fill, `strokeWidth=1.5`, `rounded=1;arcSize=14`, optional ultra-subtle drop shadow (`shadow=0` by default for crisp vector print; use `shadow=1` sparingly on focal hero cards only).
   - **L2 Micro-Visuals & Inline Vector Icons**: Use minimal 24px–32px line icons (`assets/icons.json`) or tiny vector illustrations (e.g., 3x3 attention heatmap, mini bar chart, stacked tensor slices) inside or beside module cards. This is what elevates a diagram from "plain flowchart" to "NeurIPS Teaser/Overview".
4. **Fixed 2+1 Typography System (Zero Font Bloat)**:
   Never fall back to generic `Arial` or `Helvetica` (which make diagrams look rigid and dated). Every figure uses this locked **2+1 font system**:
   - **Primary Tech Sans (`Plus Jakarta Sans`)**: Airy, refined, modern top-venue feel. Default for module titles, subtitles, edge labels, and all Matplotlib statistical plots.
   - **Friendly Title / Narrative Accent (`Comic Neue`)**: Warm, readable, gently organic without looking sloppy. Use for **Stage / Panel headers, Teaser story callouts, or focal narrative titles** (pairs harmoniously with `Plus Jakarta Sans` without visual clash).
   - **Technical Mono (`Maple Mono`)**: Strictly for tensor shapes (`[B, L, D]`), prompts, JSON keys, API/tool names, or code tokens. Mixing crisp sans + mono for technical specs immediately elevates visual polish.
   - **Typography Modes** (pick one per paper in `paper-palette.yaml`):
     - `hybrid_default` *(default)*: `Comic Neue` for stage/panel titles & narrative highlights + `Plus Jakarta Sans` for module bodies & details + `Maple Mono` for code/dims.
     - `tech_pure`: `Plus Jakarta Sans` everywhere + `Maple Mono` for code/dims (strict systems / theory / plots).
     - `friendly_story`: `Comic Neue` for stage titles, module titles & flow labels + `Plus Jakarta Sans` for crisp subtitles (Multi-Agent / Teaser storyboards / talks).
   - **Size & Weight Hierarchy** (on a `~1040 px` double-column canvas; never go below `10px`):
     - Stage / Panel Title: `13.5–15px` Bold (`Comic Neue` in `hybrid_default`, `#0F172A` or semantic badge color)
     - Module Title: `12.5–13px` Bold (`#1E293B`)
     - Subtitle / Short descriptor: `10.5–11.5px` Regular or *Italic* (`#475569`) — subtle muted gray + italic creates effortless visual separation from bold titles
     - Edge / Arrow Annotation: `10.5–11px` Regular/Medium (`#475569`), with white label background (`labelBackgroundColor=#FFFFFF`) if near lines
     - Technical Tag / Tensor Shape: `10–10.5px` `Maple Mono` (`#334155`)
   - **Conciseness Rule**: No full sentences inside boxes! Max 2–5 words for titles, max 6–10 words for subtitles. Move prose to the LaTeX caption.
5. **Whitespace & Alignment**:
   - Snap all coordinates and sizes to an `8px` or `10px` grid.
   - Maintain consistent gaps: `24–40px` between modules, `16–24px` inner padding inside containers, `16px` outer export border.
   - Target ~30–40% breathing whitespace. If a diagram looks crowded, split into sub-panels or trim redundant text instead of shrinking fonts below `10px`.

## 3. Canonical Top-Venue Layout Archetypes (Retriever Library)
Pick the archetype that matches the paper's narrative before Stage 2 planning:
1. **Horizontal Left-to-Right Pipeline (Overview Classic)**: `Input → Stage 1 (Encode/Retrieve) → Stage 2 (Core Novel Mechanism, visually larger & accented) → Stage 3 (Decode/Optimize) → Output`.
2. **Teaser Comparison (Before vs. Ours)**: Left/Top shows *Prior Work / Limitation* in muted cool gray with subtle failure indicator (`✗` in muted red); Right/Bottom shows *Ours* in crisp semantic colors with clear visual win (`✓` in emerald) + mini quantitative callout.
3. **Closed-Loop Multi-Agent / Iterative Refinement**: Top forward path (Draft / Generate) + Bottom feedback arc (Evaluate / Critique → Refine) with dashed feedback arrow and loop badge (`× K rounds`).
4. **Dual-Branch / Multimodal Fusion**: Parallel upper & lower streams converging at a central Fusion/Cross-Attention diamond or highlighted hub, then projecting right to downstream tasks.
5. **Hierarchical Zoom-In (Macro + Micro Callout)**: Top compact full pipeline; dashed projection cone expanding one highlighted stage into a detailed bottom panel showing exact tensor/operator algebra.

## 4. Frozen Paper-Level Palette Contract
- On the first figure of a paper, pick a preset from `assets/palettes.yaml` (default: `neurips_soft_pastel`) and copy it to the paper workspace as `paper-palette.yaml` (mapping semantic roles to concrete paper concepts, e.g., `ours_highlight: Causal Gate`, `backbone: Frozen VLM`).
- On every subsequent figure (including Python Matplotlib statistical plots!), load that exact `paper-palette.yaml` so the entire manuscript reads as one cohesive visual system.
