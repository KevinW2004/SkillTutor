# Visual Critic Rubric (PaperBanana 4 Axes + Vector Trace Audit)

After every render (`render_drawio.py`), inspect `<name>_preview.png` directly via `read_file` (and compare against `prototype.png` if in Mode A or Mode C). Score each axis from 1 to 5. **Do not stop until every axis is >= 4 and zero Critical Defects remain.**

## Scoring Axes

1. **Faithfulness (忠实度)**
   - Are all module names, mathematical symbols, data directions, and stage boundaries 100% faithful to the paper's method/claim?
   - Zero hallucinated modules, zero dropped inputs/outputs, zero garbled text.
2. **Visual Fidelity to Top-Venue Aesthetics (顶会质感 / 描图还原度)**
   - Does the traced vector figure retain the balanced composition, spatial rhythm, visual focal point, and illustrative richness of the PaperBanana prototype (rather than regressing into a bare, rigid flowchart)?
   - Is the novel contribution ("Ours") unmistakably highlighted as the visual hero?
3. **Readability & Spatial Hygiene (可读性与几何清洁度)**
   - **Zero text clipping or overflow** (no text touching box borders or wrapping awkwardly onto 4+ lines).
   - **Zero accidental overlap** between boxes, icons, and text.
   - **Zero arrow collisions**: no arrow slicing through a box, no edge label overlapping a line or card.
   - Still crisp and legible when mentally scaled down to actual LaTeX column width (3.3 in single-col / 6.8 in double-col).
4. **Aesthetics & Editability (审美与可编辑性)**
   - Strict compliance with the frozen `paper-palette.yaml` (no color drift, no neon/harsh colors).
   - Consistent corner radii, stroke weights, locked 2+1 typography (`Plus Jakarta Sans` / `Comic Neue` / `Maple Mono`, never raw `Arial`/`Helvetica`), and clean horizontal/vertical alignment.
   - Proper container hierarchy in `.drawio` so the author can drag any stage/card, edit any text, or recolor any module effortlessly.

## Critical Defects (Auto-Fail — Must Fix Before Delivery)
- Any raw LaTeX `$$...$$` or unescaped HTML `&lt;` / `<b>` visibly leaked in the rendered PNG.
- Missing / blank icon boxes (caused by `;base64` semicolon bug or malformed SVG).
- Any text clipped, truncated, or colliding with an icon or border.
- Any arrow passing straight through an unrelated box.
- Any stage container clipping its children or misaligned panel headers.
- Unbalanced empty void (>35% dead corner) or overly cramped layout (<12px gap between unrelated blocks).

## Iteration Budget
- Run up to **3 Critic → Edit → Validate → Re-render** cycles.
- In each critic pass, list **concrete coordinate/style fixes** (e.g., `"widen card_enc from 140 to 176"`, `"shift e_skip waypoint y from 310 to 345"`, `"align stage_1..3 heights to 260"`) instead of vague advice.
