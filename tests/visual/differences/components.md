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
that is a whole pixel out, or the wrong colour, is not an edge. The design file fixes
each text box at a whole-pixel width measured by its own text engine, and the browser
measures the same words up to 1 px differently; when a component that wraps text is
within 1 px of the board's width, the size column says so and the strip from 3 px
inside its right edge outward is counted as edges.
Elsewhere: every other difference (backgrounds, borders, rings, shadows, spacing).
Moved: text or icons that match better when shifted, by x,y pixels. A match needs
the same size, nothing elsewhere and nothing moved.

| Board | Theme | Component | Size | Letters px | Icons px | Edges px | Elsewhere px | Moved | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 420107 Button / Button | default | primary-default | 0.77 px narrower: text measured differently | 408 | 0 | 77 | 0 | none |  |
| 420107 Button / Button | default | primary-hover | 0.77 px narrower: text measured differently | 412 | 0 | 79 | 0 | none |  |
| 420107 Button / Button | default | primary-focus | 0.77 px narrower: text measured differently | 408 | 0 | 284 | 0 | none |  |
| 420107 Button / Button | default | primary-disabled | 0.77 px narrower: text measured differently | 277 | 0 | 39 | 0 | none |  |
| 420107 Button / Button | default | primary-loading | 0.27 px narrower: text measured differently | 317 | 49 | 33 | 0 | none |  |
| 420107 Button / Button | default | secondary-default | 0.44 px narrower: text measured differently | 335 | 0 | 12 | 0 | none |  |
| 420107 Button / Button | default | secondary-hover | 0.44 px narrower: text measured differently | 333 | 0 | 42 | 1 | none |  |
| 420107 Button / Button | default | secondary-focus | 0.44 px narrower: text measured differently | 335 | 0 | 109 | 0 | none |  |
| 420107 Button / Button | default | secondary-disabled | 0.44 px narrower: text measured differently | 240 | 0 | 0 | 0 | none |  |
| 420107 Button / Button | default | secondary-loading | 0.27 px narrower: text measured differently | 242 | 33 | 12 | 0 | none |  |
| 420107 Button / Button | default | danger-default | 0.22 px narrower: text measured differently | 430 | 0 | 33 | 0 | none |  |
| 420107 Button / Button | default | danger-hover | 0.22 px narrower: text measured differently | 432 | 0 | 30 | 0 | none |  |
| 420107 Button / Button | default | danger-focus | 0.22 px narrower: text measured differently | 430 | 0 | 130 | 0 | none |  |
| 420107 Button / Button | default | danger-disabled | 0.22 px narrower: text measured differently | 299 | 0 | 0 | 0 | none |  |
| 420107 Button / Button | default | ghost-default | 0.45 px narrower: text measured differently | 213 | 0 | 0 | 0 | none |  |
| 420107 Button / Button | default | ghost-hover | 0.45 px narrower: text measured differently | 199 | 0 | 0 | 0 | none |  |
| 420107 Button / Button | default | ghost-focus | 0.45 px narrower: text measured differently | 213 | 0 | 97 | 0 | none |  |
| 420107 Button / Button | default | ghost-disabled | 0.45 px narrower: text measured differently | 162 | 0 | 0 | 0 | none |  |
| 420107 Button / Button | default | primary-small | 0.84 px narrower: text measured differently | 472 | 0 | 69 | 0 | none |  |
| 420107 Button / Button | default | primary-large | 0.59 px narrower: text measured differently | 610 | 0 | 85 | 0 | none |  |
| 420107 Button / Button | default | secondary-small | 0.63 px narrower: text measured differently | 390 | 0 | 84 | 0 | none |  |
| 420107 Button / Button | default | secondary-large | 0.08 px narrower: text measured differently | 515 | 0 | 12 | 0 | none |  |
| 483902 Status / Status tag | default | status-success | 0.23 px narrower: text measured differently | 223 | 47 | 0 | 0 | none |  |
| 483902 Status / Status tag | default | status-warning | 0.55 px narrower: text measured differently | 823 | 72 | 66 | 0 | none |  |
| 483902 Status / Status tag | default | status-danger | 0.89 px narrower: text measured differently | 503 | 96 | 23 | 0 | none |  |
| 483902 Status / Status tag | default | status-neutral | 0.22 px narrower: text measured differently | 757 | 0 | 33 | 0 | none |  |
| 483902 Status / Status tag | default | status-info | 0.73 px narrower: text measured differently | 397 | 66 | 23 | 0 | none |  |
| 483750 Status / Language chip | default | language-available | 0.59 px narrower: text measured differently | 120 | 0 | 28 | 0 | none |  |
| 483750 Status / Language chip | default | language-missing | 0.59 px narrower: text measured differently | 132 | 0 | 27 | 12 | none | The dashes follow the chip's outline length, which follows the code's width: the browser measures the code 0.59 px narrower than the design file's fixed text box, so the dashes on the bottom and right edges land a fraction of a pixel earlier. |
| 483750 Status / Language chip | default | language-draft | 0.59 px narrower: text measured differently | 115 | 0 | 21 | 13 | none | The dashes follow the chip's outline length, which follows the code's width: the browser measures the code 0.59 px narrower than the design file's fixed text box, so the dashes on the bottom and right edges land a fraction of a pixel earlier. |
| 483760 Status / Role tag | default | role-whisper | 0.67 px wider: text measured differently | 193 | 0 | 22 | 0 | none |  |
| 483760 Status / Role tag | default | role-mystery | 0.03 px narrower: text measured differently | 252 | 0 | 22 | 0 | none |  |
| 479015 Navigation / Tab | default | tab-default | 0.55 px narrower: text measured differently | 491 | 0 | 0 | 0 | none |  |
| 479015 Navigation / Tab | default | tab-hover | 0.55 px narrower: text measured differently | 518 | 0 | 0 | 0 | none |  |
| 479015 Navigation / Tab | default | tab-selected | 0.55 px narrower: text measured differently | 518 | 0 | 2 | 0 | none |  |
| 456656 Navigation / Section tabs | default | section-administrator | same | 1981 | 0 | 0 | 2 | none | The selected tab's underline is as wide as its label, which the browser measures a fraction of a pixel narrower than the design file's fixed text box, so the underline's last pixel column is lighter. |
| 456656 Navigation / Section tabs | default | section-staff | same | 1263 | 0 | 0 | 2 | none | The selected tab's underline is as wide as its label, which the browser measures a fraction of a pixel narrower than the design file's fixed text box, so the underline's last pixel column is lighter. |
| 424373 Navigation / Nav item | default | nav-default | same | 206 | 153 | 0 | 0 | none | Open question for the project lead: this board draws the resting and hover icon in the brand colour, while the Sidebar board and every screen draw it in the secondary colour; the build follows the screens. |
| 424373 Navigation / Nav item | default | nav-default-count | same | 251 | 154 | 44 | 0 | none | Open question for the project lead: this board draws the resting and hover icon in the brand colour, while the Sidebar board and every screen draw it in the secondary colour; the build follows the screens. |
| 424373 Navigation / Nav item | default | nav-hover | same | 203 | 151 | 0 | 0 | none | Open question for the project lead: this board draws the resting and hover icon in the brand colour, while the Sidebar board and every screen draw it in the secondary colour; the build follows the screens. |
| 424373 Navigation / Nav item | default | nav-hover-count | same | 248 | 150 | 51 | 0 | none | Open question for the project lead: this board draws the resting and hover icon in the brand colour, while the Sidebar board and every screen draw it in the secondary colour; the build follows the screens. |
| 424373 Navigation / Nav item | default | nav-active | same | 186 | 41 | 0 | 0 | none |  |
| 424373 Navigation / Nav item | default | nav-active-count | same | 231 | 44 | 51 | 0 | none |  |
| 456666 Navigation / Sidebar | default | sidebar | same | 3642 | 1841 | 54 | 0 | none | Open question for the project lead: the board's icons are drawn smaller than the icon files (about 15 of 20 px) and some strokes are in the primary colour, the rest secondary; the build draws each icon file in one colour. |
| 242105 01 Button | high-contrast | primary-default | 0.77 px narrower: text measured differently | 377 | 0 | 76 | 0 | none |  |
| 242105 01 Button | high-contrast | primary-hover | 0.77 px narrower: text measured differently | 377 | 0 | 76 | 0 | none |  |
| 242105 01 Button | high-contrast | primary-focus | 0.77 px narrower: text measured differently | 377 | 0 | 251 | 12 | none | The ring's rounded corners: the browser's outline traces the corner curve a fraction of a pixel differently from the design tool. |
| 242105 01 Button | high-contrast | primary-disabled | 0.77 px narrower: text measured differently | 288 | 0 | 43 | 0 | none |  |
| 242105 01 Button | high-contrast | primary-loading | 0.27 px narrower: text measured differently | 282 | 47 | 27 | 0 | none |  |
| 242105 01 Button | high-contrast | secondary-default | 0.44 px narrower: text measured differently | 339 | 0 | 43 | 0 | none |  |
| 242105 01 Button | high-contrast | secondary-hover | 0.44 px narrower: text measured differently | 341 | 0 | 38 | 0 | none |  |
| 242105 01 Button | high-contrast | secondary-focus | 0.44 px narrower: text measured differently | 339 | 0 | 129 | 9 | none | The ring's rounded corners: the browser's outline traces the corner curve a fraction of a pixel differently from the design tool. |
| 242105 01 Button | high-contrast | secondary-disabled | 0.44 px narrower: text measured differently | 251 | 0 | 0 | 0 | none |  |
| 242105 01 Button | high-contrast | secondary-loading | 0.27 px narrower: text measured differently | 312 | 36 | 43 | 0 | none |  |
| 242105 01 Button | high-contrast | danger-default | 0.22 px narrower: text measured differently | 403 | 0 | 27 | 0 | none |  |
| 242105 01 Button | high-contrast | danger-hover | 0.22 px narrower: text measured differently | 403 | 0 | 27 | 0 | none |  |
| 242105 01 Button | high-contrast | danger-focus | 0.22 px narrower: text measured differently | 403 | 0 | 111 | 10 | none | The ring's rounded corners: the browser's outline traces the corner curve a fraction of a pixel differently from the design tool. |
| 242105 01 Button | high-contrast | danger-disabled | 0.22 px narrower: text measured differently | 312 | 0 | 0 | 0 | none |  |
| 242105 01 Button | high-contrast | ghost-default | 0.45 px narrower: text measured differently | 204 | 0 | 0 | 0 | none |  |
| 242105 01 Button | high-contrast | ghost-hover | 0.45 px narrower: text measured differently | 202 | 0 | 0 | 0 | none |  |
| 242105 01 Button | high-contrast | ghost-focus | 0.45 px narrower: text measured differently | 204 | 0 | 95 | 0 | none |  |
| 242105 01 Button | high-contrast | ghost-disabled | 0.45 px narrower: text measured differently | 166 | 0 | 0 | 0 | none |  |
| 242105 01 Button | high-contrast | primary-small | 0.84 px narrower: text measured differently | 439 | 0 | 68 | 0 | none |  |
| 242105 01 Button | high-contrast | primary-large | 0.59 px narrower: text measured differently | 626 | 0 | 84 | 0 | none |  |
| 242105 01 Button | high-contrast | secondary-small | 0.63 px narrower: text measured differently | 390 | 0 | 119 | 0 | none |  |
| 242105 01 Button | high-contrast | secondary-large | 0.08 px narrower: text measured differently | 501 | 0 | 43 | 0 | none |  |
| 243116 03 Status | high-contrast | status-success | 0.23 px narrower: text measured differently | 217 | 42 | 0 | 0 | none |  |
| 243116 03 Status | high-contrast | status-warning | 0.55 px narrower: text measured differently | 813 | 70 | 66 | 0 | none |  |
| 243116 03 Status | high-contrast | status-danger | 0.89 px narrower: text measured differently | 497 | 93 | 34 | 0 | none |  |
| 243116 03 Status | high-contrast | status-neutral | 0.22 px narrower: text measured differently | 757 | 0 | 33 | 0 | none |  |
| 243116 03 Status | high-contrast | status-info | 0.73 px narrower: text measured differently | 383 | 65 | 60 | 0 | none |  |
| 243116 03 Status | high-contrast | language-available | 0.59 px narrower: text measured differently | 127 | 0 | 35 | 0 | none |  |
| 243116 03 Status | high-contrast | language-missing | 0.59 px narrower: text measured differently | 133 | 0 | 22 | 14 | none | The dashes follow the chip's outline length, which follows the code's width: the browser measures the code 0.59 px narrower than the design file's fixed text box, so the dashes on the bottom and right edges land a fraction of a pixel earlier. |
| 243116 03 Status | high-contrast | language-draft | 0.59 px narrower: text measured differently | 133 | 0 | 16 | 16 | none | The dashes follow the chip's outline length, which follows the code's width: the browser measures the code 0.59 px narrower than the design file's fixed text box, so the dashes on the bottom and right edges land a fraction of a pixel earlier. |
| 243116 03 Status | high-contrast | role-whisper | 0.67 px wider: text measured differently | 260 | 0 | 33 | 0 | none |  |
| 243116 03 Status | high-contrast | role-mystery | 0.03 px narrower: text measured differently | 203 | 0 | 22 | 0 | none |  |
| 243846 06 Navigation | high-contrast | tab-default | 0.55 px narrower: text measured differently | 552 | 0 | 0 | 0 | none |  |
| 243846 06 Navigation | high-contrast | tab-hover | 0.55 px narrower: text measured differently | 564 | 0 | 0 | 0 | none |  |
| 243846 06 Navigation | high-contrast | tab-selected | 0.55 px narrower: text measured differently | 564 | 0 | 2 | 0 | none |  |
| 243846 06 Navigation | high-contrast | section-administrator | same | 2001 | 0 | 1 | 1 | none | The selected tab's underline is as wide as its label, which the browser measures a fraction of a pixel narrower than the design file's fixed text box, so the underline's last pixel column is lighter. |
| 243846 06 Navigation | high-contrast | section-staff | same | 1301 | 0 | 1 | 1 | none | The selected tab's underline is as wide as its label, which the browser measures a fraction of a pixel narrower than the design file's fixed text box, so the underline's last pixel column is lighter. |
| 243846 06 Navigation | high-contrast | nav-default | same | 216 | 31 | 0 | 0 | none |  |
| 243846 06 Navigation | high-contrast | nav-default-count | same | 269 | 35 | 44 | 0 | none |  |
| 243846 06 Navigation | high-contrast | nav-hover | same | 216 | 142 | 0 | 0 | none |  |
| 243846 06 Navigation | high-contrast | nav-hover-count | same | 269 | 140 | 50 | 0 | none |  |
| 243846 06 Navigation | high-contrast | nav-active | same | 193 | 42 | 0 | 0 | none |  |
| 243846 06 Navigation | high-contrast | nav-active-count | same | 246 | 44 | 50 | 0 | none |  |
| 243846 06 Navigation | high-contrast | sidebar | same | 4003 | 2180 | 58 | 14 | none | Open question for the project lead: the board's icons are drawn smaller than the icon files (about 15 of 20 px) and some strokes are in the primary colour, the rest secondary; the build draws each icon file in one colour. |
