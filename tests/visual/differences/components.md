# Component visual differences

Run 2026-12-14. Tool: scripts/visual-components.mjs, plan: tests/visual/components.json.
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
| 420107 Button / Button | default | secondary-hover | 0.44 px narrower: text measured differently | 333 | 0 | 42 | 1 | none | A pixel or two on the rounded corners of the 1 px border: the browser smooths the corner curve a fraction of a pixel differently from the design tool. Accepted by the project lead on December 13, 2026. |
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
| 424373 Navigation / Nav item | default | nav-default | same | 206 | 169 | 0 | 0 | none | Design file mistake: this board draws the full 20 px icon from the icon set, in the brand colour when resting and hovered, while the Sidebar board and every screen draw the smaller two-colour nav icon in grey. The build follows the screens, as the project lead decided on December 13, 2026. |
| 424373 Navigation / Nav item | default | nav-default-count | same | 251 | 169 | 44 | 0 | none | Design file mistake: this board draws the full 20 px icon from the icon set, in the brand colour when resting and hovered, while the Sidebar board and every screen draw the smaller two-colour nav icon in grey. The build follows the screens, as the project lead decided on December 13, 2026. |
| 424373 Navigation / Nav item | default | nav-hover | same | 203 | 169 | 0 | 0 | none | Design file mistake: this board draws the full 20 px icon from the icon set, in the brand colour when resting and hovered, while the Sidebar board and every screen draw the smaller two-colour nav icon in grey. The build follows the screens, as the project lead decided on December 13, 2026. |
| 424373 Navigation / Nav item | default | nav-hover-count | same | 248 | 169 | 51 | 0 | none | Design file mistake: this board draws the full 20 px icon from the icon set, in the brand colour when resting and hovered, while the Sidebar board and every screen draw the smaller two-colour nav icon in grey. The build follows the screens, as the project lead decided on December 13, 2026. |
| 424373 Navigation / Nav item | default | nav-active | same | 186 | 160 | 0 | 0 | none | Design file mistake: this board draws the full 20 px icon from the icon set, while the Sidebar board and every screen draw the smaller two-colour nav icon. The build follows the screens. |
| 424373 Navigation / Nav item | default | nav-active-count | same | 231 | 160 | 51 | 0 | none | Design file mistake: this board draws the full 20 px icon from the icon set, while the Sidebar board and every screen draw the smaller two-colour nav icon. The build follows the screens. |
| 456666 Navigation / Sidebar | default | sidebar | same | 3642 | 1056 | 54 | 0 | none | The nav icons are the board's own two-colour drawings at the board's positions; the icon pixels left are the two renderers smoothing the strokes differently. |
| 420767 Form controls / Action card | default | action-default | same | 550 | 58 | 6 | 0 | none |  |
| 420767 Form controls / Action card | default | action-hover | same | 550 | 64 | 6 | 0 | none |  |
| 420767 Form controls / Action card | default | action-pressed | same | 549 | 62 | 12 | 0 | none |  |
| 420767 Form controls / Action card | default | action-focus | same | 550 | 64 | 137 | 1168 | none | The board draws the button's 2 px key edge under the focus ring as well, because the design file casts the button's shadow from every layer inside it; a browser focus ring casts no shadow. Design file mistake: the project lead decided on December 13, 2026 that the build keeps the ring without the edge under it. |
| 423782 Form controls / Field | default | field-default | same | 1942 | 0 | 0 | 0 | none |  |
| 423782 Form controls / Field | default | field-focus | same | 1976 | 0 | 67 | 0 | none |  |
| 423782 Form controls / Field | default | field-error | same | 2239 | 110 | 0 | 0 | none |  |
| 423782 Form controls / Field | default | field-disabled | same | 1130 | 0 | 0 | 0 | none |  |
| 423782 Form controls / Field | default | field-warning | same | 2637 | 103 | 19 | 48 | none | Design file mistake: the Warning variant sits partly outside its component set's frame, so the board cuts off the field's right border and the helper line's last word; the build shows the whole field. |
| 424207 Form controls / Select | default | select-closed | same | 743 | 40 | 53 | 2 | none | A pixel or two on the rounded corners of the 1 px border: the browser smooths the corner curve a fraction of a pixel differently from the design tool. Accepted by the project lead on December 13, 2026. |
| 612139 Dashboard / Test an object / Finding an object | default | select-finding | same | 2667 | 0 | 16 | 24 | none | The board draws the find field's text caret; the browser's caret blinks and is hidden in screenshots. The board shows the open menu over its dialog, so the comparison uses no margin around it and leaves out the menu's soft shadow. |
| 538098 Story / Add language / Dropdown open | default | select-groups | same | 4679 | 0 | 16 | 24 | none | The board draws the find field's text caret; the browser's caret blinks and is hidden in screenshots. The board shows the open menu over its dialog, so the comparison uses no margin around it and leaves out the menu's soft shadow. |
| 420709 Feedback / Dialog | default | dialog | same | 3622 | 0 | 33 | 0 | none |  |
| 420755 Feedback / Toast | default | toast-success | same | 1458 | 140 | 0 | 0 | none |  |
| 420755 Feedback / Toast | default | toast-info | same | 925 | 138 | 0 | 0 | none |  |
| 420755 Feedback / Toast | default | toast-error | same | 2093 | 137 | 0 | 0 | none |  |
| 490182 Tables / Column heading | default | heading-none | 0.56 px narrower: text measured differently | 222 | 0 | 0 | 0 | none |  |
| 490182 Tables / Column heading | default | heading-ascending | 0.56 px narrower: text measured differently | 217 | 39 | 0 | 0 | 1,0 | The arrow follows the label, which the browser measures 0.56 px narrower than the design file, so the arrow sits 1 px to the left. |
| 490182 Tables / Column heading | default | heading-descending | 0.56 px narrower: text measured differently | 217 | 39 | 0 | 0 | 1,0 | The arrow follows the label, which the browser measures 0.56 px narrower than the design file, so the arrow sits 1 px to the left. |
| 490192 Tables / Filter chip | default | chip-default | 0.56 px narrower: text measured differently | 187 | 0 | 104 | 0 | none |  |
| 490205 Tables / Filter chip · Selected | default | chip-selected | 1.08 px narrower (board 71x34) | 214 | 0 | 48 | 6 | none | The chip's two words are each measured about half a pixel narrower than the design file's whole-pixel text boxes, so the pill's right end sits 1.08 px further left. |
| 55007 16 Tables | default | table-plain | same | 1427 | 0 | 41 | 4 | none | A pixel or two on the rounded corners of the 1 px border: the browser smooths the corner curve a fraction of a pixel differently from the design tool. Accepted by the project lead on December 13, 2026. |
| 143872 Tokens / Overview / Default | default | toolbar | 4.52 px narrower (board 826x70) | 3242 | 0 | 518 | 576 | none | The browser measures each chip's words up to 1 px narrower than the design file, and the chips sit in a row, so each later chip starts a little further left (4.5 px by Lost). Every chip matches on its own; the find field is compared separately and matches. Accepted by the project lead on December 13, 2026. |
| 143872 Tokens / Overview / Default | default | find-field | same | 855 | 0 | 0 | 0 | none |  |
| 143872 Tokens / Overview / Default | default | page-footer | same | 968 | 0 | 33 | 0 | none |  |
| 652262 Tokens / Overview / Tablet | default | toolbar | 4.52 px narrower (board 522x120) | 3122 | 0 | 504 | 568 | none | The same chip drift as the desktop toolbar: each chip's words measure up to 1 px narrower than the design file, so each later chip starts a little further left (4.5 px by Lost). Accepted by the project lead on December 13, 2026, for the desktop row; the tablet row stacks the same chips under the find field. |
| 652262 Tokens / Overview / Tablet | default | find-field | same | 735 | 0 | 0 | 0 | none |  |
| 652262 Tokens / Overview / Tablet | default | chips | 4.52 px narrower (board 522x34) | 2387 | 0 | 504 | 568 | none | The same chip drift as the desktop toolbar: each chip's words measure up to 1 px narrower than the design file, so each later chip starts a little further left (4.5 px by Lost). Accepted by the project lead on December 13, 2026, for the desktop row; the tablet row stacks the same chips under the find field. |
| 652262 Tokens / Overview / Tablet | default | hint | 238.30x18.84 (board 239x19) | 1303 | 0 | 0 | 0 | none |  |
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
| 243846 06 Navigation | high-contrast | nav-default | same | 216 | 159 | 0 | 0 | none |  |
| 243846 06 Navigation | high-contrast | nav-default-count | same | 269 | 159 | 44 | 0 | none |  |
| 243846 06 Navigation | high-contrast | nav-hover | same | 216 | 167 | 0 | 0 | none |  |
| 243846 06 Navigation | high-contrast | nav-hover-count | same | 269 | 167 | 50 | 0 | none |  |
| 243846 06 Navigation | high-contrast | nav-active | same | 193 | 160 | 0 | 0 | none |  |
| 243846 06 Navigation | high-contrast | nav-active-count | same | 246 | 160 | 50 | 0 | none |  |
| 243846 06 Navigation | high-contrast | sidebar | same | 4003 | 1422 | 58 | 14 | none | The nav icons are the board's own two-colour drawings at the board's positions; the icon pixels left are the two renderers smoothing the strokes differently. |
| 245316 04 Cards and metrics | high-contrast | action-default | same | 548 | 53 | 45 | 0 | none |  |
| 245316 04 Cards and metrics | high-contrast | action-hover | same | 548 | 59 | 45 | 0 | none |  |
| 245316 04 Cards and metrics | high-contrast | action-pressed | same | 547 | 57 | 49 | 0 | none |  |
| 245316 04 Cards and metrics | high-contrast | action-focus | same | 548 | 59 | 160 | 895 | none | The board draws the button's 2 px key edge under the focus ring as well, because the design file casts the button's shadow from every layer inside it; a browser focus ring casts no shadow. Design file mistake: the project lead decided on December 13, 2026 that the build keeps the ring without the edge under it. |
| 243694 02 Form controls | high-contrast | field-default | same | 2725 | 0 | 0 | 0 | none |  |
| 243694 02 Form controls | high-contrast | field-focus | same | 2128 | 0 | 42 | 0 | none |  |
| 243694 02 Form controls | high-contrast | field-error | same | 2284 | 108 | 0 | 0 | none |  |
| 243694 02 Form controls | high-contrast | field-disabled | same | 1240 | 0 | 0 | 0 | none |  |
| 243694 02 Form controls | high-contrast | select-closed | same | 838 | 44 | 51 | 0 | none |  |
| 613729 Dashboard / Test an object / Finding an object | high-contrast | select-finding | same | 2837 | 0 | 45 | 13 | none | The board draws the find field's text caret; the browser's caret blinks and is hidden in screenshots. The board shows the open menu over its dialog, so the comparison uses no margin around it and leaves out the menu's soft shadow. |
| 543762 Story / Add language / Dropdown open | high-contrast | select-groups | same | 4954 | 0 | 36 | 2 | none | The board draws the find field's text caret; the browser's caret blinks and is hidden in screenshots. The board shows the open menu over its dialog, so the comparison uses no margin around it and leaves out the menu's soft shadow. |
| 242945 12 Feedback | high-contrast | dialog | 480.00x200.00 (board 480x196) | 7323 | 0 | 103 | 3535 | -2,-2 | Design file mistake: the sample's scrim applies the 60 percent scrim opacity twice (to its fill and to the layer), so it shows about 36 percent; the screens show 60 percent and the build follows them. |
| 242945 12 Feedback | high-contrast | toast-success | same | 1594 | 134 | 43 | 0 | none |  |
| 242945 12 Feedback | high-contrast | toast-info | same | 993 | 139 | 43 | 0 | none |  |
| 242945 12 Feedback | high-contrast | toast-error | same | 2331 | 139 | 42 | 0 | none |  |
| 246141 16 Tables | high-contrast | chip-default | 0.56 px narrower: text measured differently | 197 | 0 | 174 | 0 | none |  |
| 246141 16 Tables | high-contrast | chip-selected | 1.08 px narrower (board 71x34) | 231 | 0 | 35 | 4 | none | The chip's two words are each measured about half a pixel narrower than the design file's whole-pixel text boxes, so the pill's right end sits 1.08 px further left. |
| 246141 16 Tables | high-contrast | table-plain | same | 1614 | 0 | 80 | 0 | none |  |
| 246141 16 Tables | high-contrast | heading-none | 0.56 px narrower: text measured differently | 249 | 0 | 0 | 0 | none |  |
| 246141 16 Tables | high-contrast | heading-ascending | 0.56 px narrower: text measured differently | 252 | 38 | 0 | 0 | 1,0 | The arrow follows the label, which the browser measures 0.56 px narrower than the design file, so the arrow sits 1 px to the left. |
| 246141 16 Tables | high-contrast | heading-descending | 0.56 px narrower: text measured differently | 252 | 38 | 0 | 0 | 1,0 | The arrow follows the label, which the browser measures 0.56 px narrower than the design file, so the arrow sits 1 px to the left. |
| 299697 Tokens / Overview / Default | high-contrast | toolbar | 4.52 px narrower (board 826x70) | 3976 | 0 | 815 | 954 | none | The browser measures each chip's words up to 1 px narrower than the design file, and the chips sit in a row, so each later chip starts a little further left (4.5 px by Lost). Every chip matches on its own; the find field is compared separately and matches. Accepted by the project lead on December 13, 2026. |
| 299697 Tokens / Overview / Default | high-contrast | find-field | same | 1538 | 0 | 0 | 0 | none |  |
| 299697 Tokens / Overview / Default | high-contrast | page-footer | same | 1038 | 0 | 82 | 0 | none |  |
| 653183 Tokens / Overview / Tablet | high-contrast | toolbar | 4.52 px narrower (board 522x120) | 3877 | 0 | 770 | 993 | none | The same chip drift as the desktop toolbar: each chip's words measure up to 1 px narrower than the design file, so each later chip starts a little further left (4.5 px by Lost). Accepted by the project lead on December 13, 2026, for the desktop row; the tablet row stacks the same chips under the find field. |
| 653183 Tokens / Overview / Tablet | high-contrast | find-field | same | 1439 | 0 | 0 | 0 | none |  |
| 653183 Tokens / Overview / Tablet | high-contrast | chips | 4.52 px narrower (board 522x34) | 2438 | 0 | 725 | 1038 | none | The same chip drift as the desktop toolbar: each chip's words measure up to 1 px narrower than the design file, so each later chip starts a little further left (4.5 px by Lost). Accepted by the project lead on December 13, 2026, for the desktop row; the tablet row stacks the same chips under the find field. |
| 653183 Tokens / Overview / Tablet | high-contrast | hint | 238.30x18.84 (board 239x19) | 1331 | 0 | 0 | 0 | none |  |
