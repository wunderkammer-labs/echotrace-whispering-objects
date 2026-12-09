# echotrace logo assets

> **V2 design sources of truth.** The approved FigCraft boards, inspected through FigCraft MCP, and [`docs/design_tokens.json`](../../docs/design_tokens.json) are the absolute sources of design truth. Follow both exactly. Pause the affected visual work if a reference or value is missing or conflicts, and obtain explicit project-lead approval for any departure. See the [design authority rule](../../docs/implementation/build-guide.md#design-sources-of-truth).

These SVGs retain the shapes, strokes, transforms and viewBox of the original root echotrace_logo.svg. Only paint colours change. They contain outlined vectors, with no font dependency, embedded raster image, script, external DTD or background plate.

| Use | Asset | Symbol | Wordmark |
|---|---|---|---|
| Standard/light, including the root project README | [Root logo](../../echotrace_logo.svg) | #C9401A | #1C1C1B |
| High contrast | [High-contrast logo](echotrace-logo-high-contrast.svg) | #FF8A5C | #FFFFFF |
| One colour / print | [One-colour logo](echotrace-logo-one-colour.svg) | #1C1C1B | #1C1C1B |
| Public visitor masthead | [Visitor logo](echotrace-logo-visitor.svg) | #FCF5EC | #FCF5EC |

Colour sources are the approved Echotrace.figcraft components on Foundations, Reference guidance / 12 Logo: Light (230226), High contrast (230246), One color (230272), and the visitor-page off-white rule in docs/experience_design.md. The one-colour asset uses the approved print ink #1C1C1B. Match the approved component bounds and sizing when placing an asset in the UI; the original SVG viewport is deliberately preserved here. All variants are transparent. Do not add a plate behind the visitor logo.

The original source before recolouring had SHA-256 08df00e73bc22f67961f75b621150c6fbbca7ad699b79d2ed1313e2face29cba. The outdated logo under hub/static/images belongs to v1 and is not a v2 source.
