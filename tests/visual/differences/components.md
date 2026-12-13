# Component visual differences

Run 2026-12-13. Tool: scripts/visual-components.mjs, plan: tests/visual/components.json.
Each component is captured on its demo page and compared with the same component on its
Components board, cut out at the component's exact place on the board plus a small margin.
Playwright chromium, deviceScaleFactor 1.
A pixel counts as different when any channel differs by more than 8.
Letters: differences inside the box of a line of text. Icons: inside an icon's box.
Edges: outside letters and icons, where one picture has a smoothed blend colour and each
picture's colour is found right beside the same spot in the other: the two renderers
smoothing a curve, or an edge that lands between two pixels. A border, ring or fill
that is a whole pixel out, or the wrong colour, is not an edge. The design tool rounds
each text box up to a whole pixel; when a component is narrower by exactly that
rounding, the strip from 3 px inside its right edge outward is counted as edges too.
Elsewhere: every other difference (backgrounds, borders, rings, shadows, spacing).
Moved: text or icons that match better when shifted, by x,y pixels. A match needs
the same size, nothing elsewhere and nothing moved.

| Board | Theme | Component | Size | Letters px | Icons px | Edges px | Elsewhere px | Moved | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 420107 Button / Button | default | primary-default | same, 0.77 px narrower from text rounding | 408 | 0 | 77 | 0 | none |  |
| 420107 Button / Button | default | primary-hover | same, 0.77 px narrower from text rounding | 412 | 0 | 79 | 0 | none |  |
| 420107 Button / Button | default | primary-focus | same, 0.77 px narrower from text rounding | 408 | 0 | 284 | 0 | none |  |
| 420107 Button / Button | default | primary-disabled | same, 0.77 px narrower from text rounding | 277 | 0 | 39 | 0 | none |  |
| 420107 Button / Button | default | primary-loading | same, 0.27 px narrower from text rounding | 317 | 49 | 33 | 0 | none |  |
| 420107 Button / Button | default | secondary-default | same, 0.44 px narrower from text rounding | 335 | 0 | 12 | 0 | none |  |
| 420107 Button / Button | default | secondary-hover | same, 0.44 px narrower from text rounding | 333 | 0 | 42 | 1 | none |  |
| 420107 Button / Button | default | secondary-focus | same, 0.44 px narrower from text rounding | 335 | 0 | 109 | 0 | none |  |
| 420107 Button / Button | default | secondary-disabled | same, 0.44 px narrower from text rounding | 240 | 0 | 0 | 0 | none |  |
| 420107 Button / Button | default | secondary-loading | same, 0.27 px narrower from text rounding | 242 | 33 | 12 | 0 | none |  |
| 420107 Button / Button | default | danger-default | same, 0.22 px narrower from text rounding | 430 | 0 | 33 | 0 | none |  |
| 420107 Button / Button | default | danger-hover | same, 0.22 px narrower from text rounding | 432 | 0 | 30 | 0 | none |  |
| 420107 Button / Button | default | danger-focus | same, 0.22 px narrower from text rounding | 430 | 0 | 130 | 0 | none |  |
| 420107 Button / Button | default | danger-disabled | same, 0.22 px narrower from text rounding | 299 | 0 | 0 | 0 | none |  |
| 420107 Button / Button | default | ghost-default | same, 0.45 px narrower from text rounding | 213 | 0 | 0 | 0 | none |  |
| 420107 Button / Button | default | ghost-hover | same, 0.45 px narrower from text rounding | 199 | 0 | 0 | 0 | none |  |
| 420107 Button / Button | default | ghost-focus | same, 0.45 px narrower from text rounding | 213 | 0 | 97 | 0 | none |  |
| 420107 Button / Button | default | ghost-disabled | same, 0.45 px narrower from text rounding | 162 | 0 | 0 | 0 | none |  |
| 420107 Button / Button | default | primary-small | same, 0.84 px narrower from text rounding | 472 | 0 | 69 | 0 | none |  |
| 420107 Button / Button | default | primary-large | same, 0.59 px narrower from text rounding | 610 | 0 | 85 | 0 | none |  |
| 420107 Button / Button | default | secondary-small | same, 0.63 px narrower from text rounding | 390 | 0 | 84 | 0 | none |  |
| 420107 Button / Button | default | secondary-large | same, 0.08 px narrower from text rounding | 515 | 0 | 12 | 0 | none |  |
| 242105 01 Button | high-contrast | primary-default | same, 0.77 px narrower from text rounding | 377 | 0 | 76 | 0 | none |  |
| 242105 01 Button | high-contrast | primary-hover | same, 0.77 px narrower from text rounding | 377 | 0 | 76 | 0 | none |  |
| 242105 01 Button | high-contrast | primary-focus | same, 0.77 px narrower from text rounding | 377 | 0 | 251 | 12 | none | The ring's rounded corners: the browser's outline traces the corner curve a fraction of a pixel differently from the design tool. |
| 242105 01 Button | high-contrast | primary-disabled | same, 0.77 px narrower from text rounding | 288 | 0 | 43 | 0 | none |  |
| 242105 01 Button | high-contrast | primary-loading | same, 0.27 px narrower from text rounding | 282 | 47 | 27 | 0 | none |  |
| 242105 01 Button | high-contrast | secondary-default | same, 0.44 px narrower from text rounding | 339 | 0 | 43 | 0 | none |  |
| 242105 01 Button | high-contrast | secondary-hover | same, 0.44 px narrower from text rounding | 341 | 0 | 38 | 0 | none |  |
| 242105 01 Button | high-contrast | secondary-focus | same, 0.44 px narrower from text rounding | 339 | 0 | 129 | 9 | none | The ring's rounded corners: the browser's outline traces the corner curve a fraction of a pixel differently from the design tool. |
| 242105 01 Button | high-contrast | secondary-disabled | same, 0.44 px narrower from text rounding | 251 | 0 | 0 | 0 | none |  |
| 242105 01 Button | high-contrast | secondary-loading | same, 0.27 px narrower from text rounding | 312 | 36 | 43 | 0 | none |  |
| 242105 01 Button | high-contrast | danger-default | same, 0.22 px narrower from text rounding | 403 | 0 | 27 | 0 | none |  |
| 242105 01 Button | high-contrast | danger-hover | same, 0.22 px narrower from text rounding | 403 | 0 | 27 | 0 | none |  |
| 242105 01 Button | high-contrast | danger-focus | same, 0.22 px narrower from text rounding | 403 | 0 | 111 | 10 | none | The ring's rounded corners: the browser's outline traces the corner curve a fraction of a pixel differently from the design tool. |
| 242105 01 Button | high-contrast | danger-disabled | same, 0.22 px narrower from text rounding | 312 | 0 | 0 | 0 | none |  |
| 242105 01 Button | high-contrast | ghost-default | same, 0.45 px narrower from text rounding | 204 | 0 | 0 | 0 | none |  |
| 242105 01 Button | high-contrast | ghost-hover | same, 0.45 px narrower from text rounding | 202 | 0 | 0 | 0 | none |  |
| 242105 01 Button | high-contrast | ghost-focus | same, 0.45 px narrower from text rounding | 204 | 0 | 95 | 0 | none |  |
| 242105 01 Button | high-contrast | ghost-disabled | same, 0.45 px narrower from text rounding | 166 | 0 | 0 | 0 | none |  |
| 242105 01 Button | high-contrast | primary-small | same, 0.84 px narrower from text rounding | 439 | 0 | 68 | 0 | none |  |
| 242105 01 Button | high-contrast | primary-large | same, 0.59 px narrower from text rounding | 626 | 0 | 84 | 0 | none |  |
| 242105 01 Button | high-contrast | secondary-small | same, 0.63 px narrower from text rounding | 390 | 0 | 119 | 0 | none |  |
| 242105 01 Button | high-contrast | secondary-large | same, 0.08 px narrower from text rounding | 501 | 0 | 43 | 0 | none |  |
