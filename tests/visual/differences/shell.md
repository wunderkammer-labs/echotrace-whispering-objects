# Shell visual differences

Run 2026-12-13. Tool: scripts/visual-diff.mjs.
Playwright chromium, deviceScaleFactor 1, viewport equals the board size.
A pixel counts as different when any channel differs by more than 8.
Chrome means the sidebar column plus the top bar. The Dashboard body is a placeholder until
phase 8; the Issues body is built. Entries with a crop compare only that region of the board.

| Board | Theme | Scenario | Viewport | Full px | Chrome px | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| 98545 Dashboard / Overview / Normal day | default | ready | 1440x1024 | 156754 | 7699 | Page content (stat cards, quick actions, issue rows) is phase 8; 3a shows a placeholder. |
| 253918 Dashboard / Overview / Normal day | high-contrast | ready | 1440x1024 | 299165 | 8309 | Page content (stat cards, quick actions, issue rows) is phase 8; 3a shows a placeholder. |
| 147141 Dashboard / Overview / Closed | default | closed | 1440x1024 | 162087 | 7940 | Page content (stat cards, quick actions, issue rows) is phase 8; 3a shows a placeholder. |
| 254886 Dashboard / Overview / Closed | high-contrast | closed | 1440x1024 | 305803 | 8587 | Page content (stat cards, quick actions, issue rows) is phase 8; 3a shows a placeholder. |
| 143611 Dashboard / Overview / Something’s wrong | default | fix-now | 1440x1024 | 171741 | 7791 | Page content (stat cards, quick actions, issue rows) is phase 8; 3a shows a placeholder. |
| 254422 Dashboard / Overview / Something’s wrong | high-contrast | fix-now | 1440x1024 | 515898 | 8445 | Page content (stat cards, quick actions, issue rows) is phase 8; 3a shows a placeholder. |
| 147372 Dashboard / Overview / Tablet | default | ready | 820x1180 | 205430 | 2795 | Page content (stat cards, quick actions, issue rows) is phase 8; 3a shows a placeholder. |
| 255115 Dashboard / Overview / Tablet | high-contrast | ready | 820x1180 | 347175 | 2896 | Page content (stat cards, quick actions, issue rows) is phase 8; 3a shows a placeholder. |
| 143452 Issues / Overview / All clear | default | ready | 1440x1024 | 12450 | 7701 | Live times differ from the board's 1:52 pm; no Reminder kind is raised until later phases, so the boards' visitor-card reminder row is absent. |
| 253759 Issues / Overview / All clear | high-contrast | ready | 1440x1024 | 13402 | 8151 | Live times differ from the board's 1:52 pm; no Reminder kind is raised until later phases, so the boards' visitor-card reminder row is absent. |
| 146938 Issues / Overview / Open issues | default | fix-now | 1440x1024 | 32247 | 7790 | Live times differ from the board's 1:52 pm; no Reminder kind is raised until later phases, so the boards' visitor-card reminder row is absent. |
| 254683 Issues / Overview / Open issues | high-contrast | fix-now | 1440x1024 | 187887 | 8285 | Live times differ from the board's 1:52 pm; no Reminder kind is raised until later phases, so the boards' visitor-card reminder row is absent. |
| 652950 Issues / Overview / Tablet | default | fix-now | 820x1180 | 47760 | 2776 | Live times differ from the board's 1:52 pm; no Reminder kind is raised until later phases, so the boards' visitor-card reminder row is absent. |
| 653871 Issues / Overview / Tablet | high-contrast | fix-now | 820x1180 | 177163 | 3157 | Live times differ from the board's 1:52 pm; no Reminder kind is raised until later phases, so the boards' visitor-card reminder row is absent. |
| 420107 Button / Button | default | ready | 1600x1346 | 8946 | — | The default board's sample box holds the state matrix only; the high-contrast sheet adds the Sizes row, its label and the caption. The demo page shows all of it in both themes; the default comparison covers the matrix, the high-contrast one the whole sample box. |
| 242105 01 Button | high-contrast | ready | 1440x1578 | 22016 | — | The default board's sample box holds the state matrix only; the high-contrast sheet adds the Sizes row, its label and the caption. The demo page shows all of it in both themes; the default comparison covers the matrix, the high-contrast one the whole sample box. |
| 420767 Form controls / Action card | default | ready | 1600x1102 | 8858 | — | The default board's sample box holds the state matrix only; the high-contrast sheet adds the Sizes row, its label and the caption. The demo page shows all of it in both themes; the default comparison covers the matrix, the high-contrast one the whole sample box. |
