# Shell visual differences

Run 2026-12-13. Tool: scripts/visual-diff.mjs.
Playwright chromium, deviceScaleFactor 1, viewport equals the board size.
A pixel counts as different when any channel differs by more than 8.
Chrome means the sidebar column plus the top bar. The Dashboard body is a placeholder until
phase 8; the Issues body is built. Entries with a crop compare only that region of the board.

| Board | Theme | Scenario | Viewport | Full px | Chrome px | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| 98545 Dashboard / Overview / Normal day | default | ready | 1440x1024 | 156795 | 7699 | Page content (stat cards, quick actions, issue rows) is phase 8; 3a shows a placeholder. |
| 253918 Dashboard / Overview / Normal day | high-contrast | ready | 1440x1024 | 299231 | 8309 | Page content (stat cards, quick actions, issue rows) is phase 8; 3a shows a placeholder. |
| 147141 Dashboard / Overview / Closed | default | closed | 1440x1024 | 161599 | 7940 | Page content (stat cards, quick actions, issue rows) is phase 8; 3a shows a placeholder. |
| 254886 Dashboard / Overview / Closed | high-contrast | closed | 1440x1024 | 305265 | 8587 | Page content (stat cards, quick actions, issue rows) is phase 8; 3a shows a placeholder. |
| 143611 Dashboard / Overview / Something’s wrong | default | fix-now | 1440x1024 | 171756 | 7791 | Page content (stat cards, quick actions, issue rows) is phase 8; 3a shows a placeholder. |
| 254422 Dashboard / Overview / Something’s wrong | high-contrast | fix-now | 1440x1024 | 515916 | 8445 | Page content (stat cards, quick actions, issue rows) is phase 8; 3a shows a placeholder. |
| 147372 Dashboard / Overview / Tablet | default | ready | 820x1180 | 205423 | 2795 | Page content (stat cards, quick actions, issue rows) is phase 8; 3a shows a placeholder. |
| 255115 Dashboard / Overview / Tablet | high-contrast | ready | 820x1180 | 347189 | 2896 | Page content (stat cards, quick actions, issue rows) is phase 8; 3a shows a placeholder. |
| 143452 Issues / Overview / All clear | default | ready | 1440x1024 | 12450 | 7701 | Live times differ from the board's 1:52 pm; no Reminder kind is raised until later phases, so the boards' visitor-card reminder row is absent. |
| 253759 Issues / Overview / All clear | high-contrast | ready | 1440x1024 | 13402 | 8151 | Live times differ from the board's 1:52 pm; no Reminder kind is raised until later phases, so the boards' visitor-card reminder row is absent. |
| 146938 Issues / Overview / Open issues | default | fix-now | 1440x1024 | 32218 | 7790 | Live times differ from the board's 1:52 pm; no Reminder kind is raised until later phases, so the boards' visitor-card reminder row is absent. |
| 254683 Issues / Overview / Open issues | high-contrast | fix-now | 1440x1024 | 187873 | 8285 | Live times differ from the board's 1:52 pm; no Reminder kind is raised until later phases, so the boards' visitor-card reminder row is absent. |
| 652950 Issues / Overview / Tablet | default | fix-now | 820x1180 | 47799 | 2776 | Live times differ from the board's 1:52 pm; no Reminder kind is raised until later phases, so the boards' visitor-card reminder row is absent. |
| 653871 Issues / Overview / Tablet | high-contrast | fix-now | 820x1180 | 177208 | 3157 | Live times differ from the board's 1:52 pm; no Reminder kind is raised until later phases, so the boards' visitor-card reminder row is absent. |
| 420107 Button / Button | default | ready | 1600x1346 | 8946 | — | The default board's sample box holds the state matrix only; the high-contrast sheet adds the Sizes row, its label and the caption. The demo page shows all of it in both themes; the default comparison covers the matrix, the high-contrast one the whole sample box. |
| 242105 01 Button | high-contrast | ready | 1440x1578 | 22016 | — | The default board's sample box holds the state matrix only; the high-contrast sheet adds the Sizes row, its label and the caption. The demo page shows all of it in both themes; the default comparison covers the matrix, the high-contrast one the whole sample box. |
| 420767 Form controls / Action card | default | ready | 1600x1102 | 8858 | — | The board's sample box holds the state matrix only; the high-contrast sheet is missing from the design file, so the high-contrast demo is not compared. Left over: how the two renderers draw label, icon and chevron glyphs, and the board's focus card draws border-colour bands inside the ring gap that a plain focus ring does not repeat. |
| 490137 Tables / Activity row | default | ready | 1600x1000 | 4447 | — | Sample box only; the rest of the sheet is documentation text. Left over: how the two renderers draw glyphs. |
| 490153 Tables / Activity table header | default | ready | 1600x1000 | 1636 | — | Sample box only; the rest of the sheet is documentation text. Left over: how the two renderers draw glyphs. |
| 490182 Tables / Column heading | default | ready | 1600x1000 | 2329 | — | Sample box only; the rest of the sheet is documentation text. Left over: how the two renderers draw glyphs. |
| 483750 Status / Language chip | default | ready | 1600x1000 | 755 | — | Sample box only; the rest of the sheet is documentation text. Left over: how the two renderers draw glyphs. |
| 483760 Status / Role tag | default | ready | 1600x1000 | 1041 | — | Sample box only; the rest of the sheet is documentation text. Left over: how the two renderers draw glyphs. |
| 483902 Status / Status tag | default | ready | 1600x1000 | 3230 | — | Sample box only; the rest of the sheet is documentation text. Left over: how the two renderers draw glyphs. |
| 456656 Navigation / Section tabs | default | ready | 1600x1040 | 3248 | — | Sample box only; the rest of the sheet is documentation text. Left over: how the two renderers draw glyphs. |
| 479015 Navigation / Tab | default | ready | 1600x1000 | 1529 | — | Sample box only; the hover state is forced with a class so the capture can show it. Left over: how the two renderers draw glyphs. |
| 490192 Tables / Filter chip | default | ready | 1600x1000 | 679 | — | Sample box only; the rest of the sheet is documentation text. Left over: how the two renderers draw glyphs. |
| 490205 Tables / Filter chip · Selected | default | ready | 1600x1000 | 1379 | — | Sample box only; the rest of the sheet is documentation text. Left over: how the two renderers draw glyphs. |
| 490218 Tables / Issue history row | default | ready | 1600x1000 | 6235 | — | Sample box only; the rest of the sheet is documentation text. Left over: how the two renderers draw glyphs. |
| 490513 Tables / Issue history table header | default | ready | 1600x1000 | 3522 | — | Sample box only; the rest of the sheet is documentation text. Left over: how the two renderers draw glyphs. |
| 490554 Tables / Journey table header | default | ready | 1600x1000 | 4581 | — | Sample box only; the rest of the sheet is documentation text. Left over: how the two renderers draw glyphs. |
| 490595 Tables / Language table header | default | ready | 1600x1000 | 2445 | — | Sample box only; the rest of the sheet is documentation text. Left over: how the two renderers draw glyphs. |
| 490625 Tables / Staff account row | default | ready | 1600x1000 | 4576 | — | Sample box only; the rest of the sheet is documentation text. Left over: how the two renderers draw glyphs. |
| 490654 Tables / Staff account table header | default | ready | 1600x1000 | 1703 | — | Sample box only; the rest of the sheet is documentation text. Left over: how the two renderers draw glyphs. |
| 490689 Tables / Token table header | default | ready | 1600x1000 | 2980 | — | Sample box only; the rest of the sheet is documentation text. Left over: how the two renderers draw glyphs. |
| 490736 Tables / Visitor card row | default | ready | 1600x1000 | 1779 | — | Sample box only; the rest of the sheet is documentation text. Left over: how the two renderers draw glyphs. |
| 490751 Tables / Visitor card table header | default | ready | 1600x1000 | 1499 | — | Sample box only; the rest of the sheet is documentation text. Left over: how the two renderers draw glyphs. |
| 423782 Form controls / Field | default | ready | 1600x1050 | 16221 | — | Sample box only; the rest of the sheet is documentation text. Left over: how the two renderers draw glyphs. |
| 420709 Feedback / Dialog | default | ready | 1600x1518 | 3655 | — | Sample box only; the board stacks three identical contexts and the first is compared. The high-contrast sheet is missing from the design file, so the high-contrast demo is not compared. Left over: how the two renderers draw glyphs and card shadows. |
| 420755 Feedback / Toast | default | ready | 1600x1026 | 8127 | — | Sample box only; the rest of the sheet is documentation text. The high-contrast sheet is missing from the design file, so the high-contrast demo is not compared. Left over: how the two renderers draw glyphs and card shadows. |
| 424207 Form controls / Select | default | ready | 1600x1000 | 838 | — | Sample box only; the board draws the closed state only, so the open menu is not compared. The high-contrast sheet is missing from the design file. Left over: how the two renderers draw glyphs. |
