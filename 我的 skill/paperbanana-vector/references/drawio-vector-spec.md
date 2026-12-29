# Draw.io (mxGraph XML) Vector Engineering & Tracing Specification

All rules below are **verified against local Draw.io Desktop CLI (`draw.io 32.6+`)**. Follow them strictly when tracing a prototype image or building a `.drawio` diagram from scratch.

## 1. Mandatory File Skeleton (Uncompressed XML Only)
Never compress `<diagram>` contents (no deflate/base64). Always emit clean, human-diffable XML:

```xml
<mxfile host="PaperBanana-Vector" modified="2026-01-01T00:00:00.000Z" agent="paperbanana-vector" version="24.0.0">
  <diagram id="page-1" name="Page-1">
    <mxGraphModel dx="1100" dy="520" grid="1" gridSize="10" guides="1" tooltips="1" connect="1" arrows="1" fold="1" page="1" pageScale="1" pageWidth="1100" pageHeight="520" math="0" shadow="0" background="#FFFFFF">
      <root>
        <mxCell id="0" />
        <mxCell id="1" parent="0" />
        <!-- L0: Stage Containers (back-most) -->
        <!-- L1: Module Cards & Shapes -->
        <!-- L2: Inline Vector SVG Icons & Micro-Visuals -->
        <!-- L3: Edges, Edge Labels, Badges & Math Annotations (front-most) -->
      </root>
    </mxGraphModel>
  </diagram>
</mxfile>
```

**Z-Order Rule**: mxGraph renders cells in XML order (earlier = back, later = front). Always write **L0 containers first**, then **L1 cards**, then **L2 icons/micro-visuals**, then **L3 arrows & callouts**.

## 2. Critical Pitfalls (Verified Locally — NEVER Violate!)

### Pitfall A: Inline SVG Data URI Semicolon Trap
mxGraph parses `style="..."` by splitting on semicolons (`;`).
- **WRONG** (silently drops the icon!):
  `image=data:image/svg+xml;base64,PHN2Zy...;`
- **CORRECT** (omit `;base64` — Draw.io auto-decodes base64 after the comma!):
  `shape=image;verticalLabelPosition=bottom;verticalAlign=top;imageAspect=0;aspect=fixed;image=data:image/svg+xml,PHN2Zy...;`
- Always use `scripts/svg_icon_helper.py` to generate safe style strings.

### Pitfall B: Offline MathJax `$$...$$` Leak
Local Draw.io Desktop headless export renders raw `$$...$$` strings as literal text instead of typeset math.
- **PREFERRED**: Use **HTML + Unicode math** inside `html=1` labels (`math="0"`):
  - Italic variables: `<i>x</i><sub><i>t</i></sub>`, `<b>z</b><sup>(<i>l</i>)</sup>`
  - Operators & Greek: `∑`, `∏`, `∫`, `∂`, `∇`, `≈`, `≠`, `≤`, `≥`, `∈`, `∉`, `⊂`, `→`, `↦`, `↔`, `⊕`, `⊗`, `⊙`, `×`, `−` (true minus U+2212), `𝔼`, `ℝ`, `ℒ`, `𝒟`, `𝒩`, `α`, `β`, `γ`, `δ`, `ε`, `θ`, `λ`, `μ`, `σ`, `τ`, `φ`, `ψ`, `ω`, `Δ`, `Θ`, `Σ`, `Ω`
  - Example: `&lt;i&gt;ℒ&lt;/i&gt;&lt;sub&gt;total&lt;/sub&gt; = &lt;i&gt;ℒ&lt;/i&gt;&lt;sub&gt;task&lt;/sub&gt; + λ &lt;i&gt;ℒ&lt;/i&gt;&lt;sub&gt;reg&lt;/sub&gt;`
  - Bonus: Remains 100% natively editable text in Draw.io, Figma, Illustrator, and PowerPoint!
- **For complex multi-line fractions / matrices**: Render a tiny crisp SVG formula snippet and embed it via `svg_icon_helper.py --file formula.svg`.

### Pitfall C: XML Escaping Inside `value="..."`
HTML tags inside `value="..."` MUST be XML-escaped:
- `<` → `&lt;`, `>` → `&gt;`, `&` → `&amp;`, `"` → `&quot;`
- Example two-line card label:
  `value="&lt;b&gt;Semantic Planner&lt;/b&gt;&lt;br&gt;&lt;font style=&quot;font-size:11px;color:#475569&quot;&gt;Decompose stages &amp;amp; flow&lt;/font&gt;"`

## 3. Grouping & Editability Best Practices
- **Group logical cards with their icons/sub-parts** OR use clean parent containers (`parent="stage_1"`) with **relative coordinates** inside the parent container!
  - Note: When a child has `parent="stage_1"`, its `(x, y)` in `<mxGeometry>` is **relative to `stage_1`'s top-left corner**.
  - Advantage: When the user drags a Stage container in Draw.io, all its child modules move together cleanly without breaking layout!
- **Container Style Template** (`hybrid_default`: friendly `Comic Neue` stage header):
  ```
  rounded=1;whiteSpace=wrap;html=1;arcSize=8;fillColor=#F8FAFC;strokeColor=#CBD5E1;strokeWidth=1;dashed=1;dashPattern=6 4;verticalAlign=top;align=left;spacingLeft=12;spacingTop=8;fontFamily=Comic Neue;fontSize=14;fontStyle=1;fontColor=#334155;container=1;collapsible=0;
  ```
- **Module Card Style Template** (`Plus Jakarta Sans` crisp tech body; use inline `<font face="Maple Mono">` for tensor shapes/code and `<i>` muted gray for secondary descriptors):
  ```
  rounded=1;whiteSpace=wrap;html=1;arcSize=14;fillColor=#EFF6FF;strokeColor=#3B82F6;strokeWidth=1.5;fontFamily=Plus Jakarta Sans;fontSize=12.5;fontColor=#1E293B;spacing=6;
  ```
- **Icon + Text Card Pattern (Looks Like Figma/NeurIPS)**:
  Place the module card (`width=170, height=64`) with `align=left;spacingLeft=44;` (so text sits cleanly on the right), and place a `24×24` or `28×28` inline vector SVG icon cell at `(card.x + 10, card.y + 18)` (or relative `(10, 18)` if the card is a container). Zero overlap, ultra-crisp visual polish!
- **Pill / Badge Tag Style Template**:
  ```
  rounded=1;whiteSpace=wrap;html=1;arcSize=50;fillColor=#2563EB;strokeColor=none;fontFamily=Plus Jakarta Sans;fontSize=10.5;fontStyle=1;fontColor=#FFFFFF;spacingLeft=6;spacingRight=6;
  ```
- **Inline Mixed-Font Snippet** (e.g., bold `Plus Jakarta Sans` title + italic muted subtitle + `Maple Mono` tensor dimension):
  ```xml
  value="&lt;b&gt;Cross-Attention&lt;/b&gt;&lt;br&gt;&lt;i&gt;&lt;font style=&quot;font-size:10.5px;color:#475569&quot;&gt;Query &amp;amp; key fusion&lt;/font&gt;&lt;/i&gt; &lt;font face=&quot;Maple Mono&quot; style=&quot;font-size:10px;color:#2563EB&quot;&gt;[B,L,D]&lt;/font&gt;"
  ```

## 4. Clean Arrow & Edge Routing Rules
Never let arrows route diagonally across boxes or collide with text!
1. **Always specify explicit anchor ports** (`exitX`, `exitY`, `entryX`, `entryY`):
   - Right → Left: `exitX=1;exitY=0.5;exitDx=0;exitDy=0;entryX=0;entryY=0.5;entryDx=0;entryDy=0;`
   - Bottom → Top: `exitX=0.5;exitY=1;exitDx=0;exitDy=0;entryX=0.5;entryY=0;entryDx=0;entryDy=0;`
   - Multiple outgoing edges from the same side: spread anchor ratios (`exitY=0.3` and `exitY=0.7`) so lines never overlap.
2. **Standard Solid Flow Edge**:
   ```
   edgeStyle=orthogonalEdgeStyle;rounded=1;orthogonalLoop=1;jettySize=auto;html=1;strokeColor=#334155;strokeWidth=1.5;endArrow=block;endFill=1;endSize=6;fontFamily=Plus Jakarta Sans;fontSize=10.5;fontColor=#475569;labelBackgroundColor=#FFFFFF;
   ```
3. **Feedback / Residual / Skip Dashed Edge**:
   Use explicit `<Array as="points">` waypoints to route cleanly around the outside (above or below all cards):
   ```xml
   <mxCell id="e_loop" value="Critic feedback" style="edgeStyle=orthogonalEdgeStyle;rounded=1;html=1;exitX=0.5;exitY=1;entryX=0.5;entryY=1;strokeColor=#EA580C;strokeWidth=1.4;dashed=1;dashPattern=5 4;endArrow=block;endFill=1;endSize=6;fontFamily=Comic Neue;fontSize=11;fontStyle=1;fontColor=#EA580C;labelBackgroundColor=#FFFFFF;" edge="1" parent="1" source="card_critic" target="card_planner">
     <mxGeometry relative="1" as="geometry">
       <Array as="points">
         <mxPoint x="860" y="340" />
         <mxPoint x="240" y="340" />
       </Array>
     </mxGeometry>
   </mxCell>
   ```
4. **Parent & Coordinate System of Edges With Waypoints**:
   - **Matching Side Rule**: Anchor side MUST match waypoint routing side! Top loop → `exitY=0;entryY=0;`; Bottom loop → `exitY=1;entryY=1;` (never exit from top and route to bottom—that slices straight through boxes!).
   - **Same-Container Edges**: If both `source` and `target` live inside the same container (e.g., `zone_trace`), set `parent="zone_trace"` and express `<mxPoint>` waypoints in **container-relative coordinates** (so `--normalize` keeps waypoints aligned!).
   - **Cross-Container Edges**: Always set `parent="1"` and express `<mxPoint>` waypoints in canvas absolute coordinates.

## 5. How to Trace a PaperBanana Prototype Image ("描图" Methodology)
When reconstructing `prototype.png` (or any user-supplied raster figure) into `.drawio`:
1. **Measure the Grid First**: Inspect the image via `read_file`. Mentally divide the canvas into a normalized coordinate grid (e.g., `1040 × 440` for wide Overview/Teaser, `500 × 380` for single-column). Record the `(x, y, w, h)` bounding region of every major zone and card.
2. **Decompose Into 4 Editable Layers**:
   - **L0**: Major background zones / stages / panel frames (a), (b), (c).
   - **L1**: Every box, card, stack, cylinder, pill badge, and divider.
   - **L2**: All illustrative embellishments! **Do not drop visual richness during tracing**:
     - Recreate miniature charts, 3×3/4×4 heatmaps, token sequences (colored rounded micro-chips), stacked tensor blocks, attention arcs, and domain icons as clean inline vector SVGs (`svg_icon_helper.py --file ...`) or lightweight native mxGraph shapes.
     - Only if a Teaser contains an irreducibly photorealistic sample (e.g., a real photograph, 3D scene rendering, or medical scan), crop that single inset as a clean asset and embed it inside a vector frame—never paste the whole diagram as a bitmap!
   - **L3**: Every connector arrow, branch, loop-back arc, formula, and legend item.
3. **Upgrade Fidelity Beyond the Prototype**:
   - Fix any garbled text, misspelled terms, inconsistent symbols, or asymmetric spacing that existed in the raster prototype.
   - Snap every sibling box to exact identical heights/widths and aligned baselines (`y` or `x` alignment).
4. **Verify Side-by-Side**: Run `validate_drawio.py` → `render_drawio.py` → inspect `_preview.png` via `read_file` alongside `prototype.png`!
