# Shell visual differences

Run 2026-12-13. Tool: scripts/visual-diff.mjs.
Playwright chromium, deviceScaleFactor 1, viewport equals the board size.
A pixel counts as different when any channel differs by more than 8.
Chrome means the sidebar column plus the top bar. The Dashboard body is a placeholder until
phase 8; the Issues body is built.

| Board | Theme | Scenario | Viewport | Full px | Chrome px | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| 98545 Dashboard / Overview / Normal day | default | ready | 1440x1024 | 155747 | 6707 | Page content (stat cards, quick actions, issue rows) is phase 8; 3a shows a placeholder. |
| 253918 Dashboard / Overview / Normal day | high-contrast | ready | 1440x1024 | 298218 | 7405 | Page content (stat cards, quick actions, issue rows) is phase 8; 3a shows a placeholder. |
| 147141 Dashboard / Overview / Closed | default | closed | 1440x1024 | 161320 | 6948 | Page content (stat cards, quick actions, issue rows) is phase 8; 3a shows a placeholder. |
| 254886 Dashboard / Overview / Closed | high-contrast | closed | 1440x1024 | 305119 | 7683 | Page content (stat cards, quick actions, issue rows) is phase 8; 3a shows a placeholder. |
| 143611 Dashboard / Overview / Something’s wrong | default | fix-now | 1440x1024 | 170768 | 6799 | Page content (stat cards, quick actions, issue rows) is phase 8; 3a shows a placeholder. |
| 254422 Dashboard / Overview / Something’s wrong | high-contrast | fix-now | 1440x1024 | 515001 | 7541 | Page content (stat cards, quick actions, issue rows) is phase 8; 3a shows a placeholder. |
| 147372 Dashboard / Overview / Tablet | default | ready | 820x1180 | 205380 | 2795 | Page content (stat cards, quick actions, issue rows) is phase 8; 3a shows a placeholder. |
| 255115 Dashboard / Overview / Tablet | high-contrast | ready | 820x1180 | 347092 | 2896 | Page content (stat cards, quick actions, issue rows) is phase 8; 3a shows a placeholder. |
| 143452 Issues / Overview / All clear | default | ready | 1440x1024 | 11471 | 6722 | Live times differ from the board's 1:52 pm; no Reminder kind is raised until later phases, so the boards' visitor-card reminder row is absent. |
| 253759 Issues / Overview / All clear | high-contrast | ready | 1440x1024 | 12501 | 7250 | Live times differ from the board's 1:52 pm; no Reminder kind is raised until later phases, so the boards' visitor-card reminder row is absent. |
| 146938 Issues / Overview / Open issues | default | fix-now | 1440x1024 | 30970 | 6811 | Live times differ from the board's 1:52 pm; no Reminder kind is raised until later phases, so the boards' visitor-card reminder row is absent. |
| 254683 Issues / Overview / Open issues | high-contrast | fix-now | 1440x1024 | 186705 | 7384 | Live times differ from the board's 1:52 pm; no Reminder kind is raised until later phases, so the boards' visitor-card reminder row is absent. |
| 652950 Issues / Overview / Tablet | default | fix-now | 820x1180 | 47779 | 2776 | Live times differ from the board's 1:52 pm; no Reminder kind is raised until later phases, so the boards' visitor-card reminder row is absent. |
| 653871 Issues / Overview / Tablet | high-contrast | fix-now | 820x1180 | 177191 | 3157 | Live times differ from the board's 1:52 pm; no Reminder kind is raised until later phases, so the boards' visitor-card reminder row is absent. |
| 147676 Getting in / Log in / Default | default | ready | 1440x1024 | 5750 | 0 | The boards show the placeholder story name and example typed text (a username and password dots); the demo shows the real story name and empty fields. |
| 255419 Getting in / Log in / Default | high-contrast | ready | 1440x1024 | 1474258 | 322560 | The pages before sign-in always show the light theme (decided December 13, 2026), so this high contrast board is compared against the light page and differs everywhere. |
| 147822 Getting in / Choose your password / Default | default | first-login | 1440x1024 | 8227 | 0 | The boards show the placeholder story name and example typed text (a username and password dots); the demo shows the real story name and empty fields. |
| 255562 Getting in / Choose your password / Default | high-contrast | first-login | 1440x1024 | 10329 | 0 | The boards show the placeholder story name and example typed text (a username and password dots); the demo shows the real story name and empty fields. |
| 601392 Setup / First-time setup / Default | default | fresh | 1440x1024 | 21137 | 0 | The board places the card at y 118 for a centre of 118.5 (the log in board rounds 238.5 up), so the page card sits 1 px lower. The boards also show example typed text; the demo shows empty fields. |
| 602201 Setup / First-time setup / Default | high-contrast | fresh | 1440x1024 | 1474069 | 322560 | The pages before sign-in always show the light theme (decided December 13, 2026), so this high contrast board is compared against the light page and differs everywhere. |
| 98780 Dashboard / User menu / Open | default | ready | 1440x1024 | 2907 | 661 | Only the menu strip (x 1168-1440, y 0-245, the button and the open panel) is compared; the body below is the phase 8 placeholder. The remaining pixels are letter edges and corner pixels, which the design renderer and Chromium draw differently. |
| 254153 Dashboard / User menu / Open | high-contrast | ready | 1440x1024 | 2715 | 674 | Only the menu strip (x 1168-1440, y 0-245, the button and the open panel) is compared; the body below is the phase 8 placeholder. The remaining pixels are letter edges and corner pixels, which the design renderer and Chromium draw differently. |
