# Shell visual differences

Run 2026-12-13. Tool: scripts/visual-diff.mjs.
Playwright chromium, deviceScaleFactor 1, viewport equals the board size.
A pixel counts as different when any channel differs by more than 8.
Chrome means the sidebar column plus the top bar. The Dashboard body is a placeholder until
phase 8; the Issues body is built.

| Board | Theme | Scenario | Viewport | Full px | Chrome px | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| 98545 Dashboard / Overview / Normal day | default | ready | 1440x1024 | 156433 | 7488 | Page content (stat cards, quick actions, issue rows) is phase 8; 3a shows a placeholder. |
| 253918 Dashboard / Overview / Normal day | high-contrast | ready | 1440x1024 | 298916 | 8154 | Page content (stat cards, quick actions, issue rows) is phase 8; 3a shows a placeholder. |
| 147141 Dashboard / Overview / Closed | default | closed | 1440x1024 | 161953 | 7729 | Page content (stat cards, quick actions, issue rows) is phase 8; 3a shows a placeholder. |
| 254886 Dashboard / Overview / Closed | high-contrast | closed | 1440x1024 | 305715 | 8432 | Page content (stat cards, quick actions, issue rows) is phase 8; 3a shows a placeholder. |
| 143611 Dashboard / Overview / Something’s wrong | default | fix-now | 1440x1024 | 171543 | 7580 | Page content (stat cards, quick actions, issue rows) is phase 8; 3a shows a placeholder. |
| 254422 Dashboard / Overview / Something’s wrong | high-contrast | fix-now | 1440x1024 | 515739 | 8290 | Page content (stat cards, quick actions, issue rows) is phase 8; 3a shows a placeholder. |
| 147372 Dashboard / Overview / Tablet | default | ready | 820x1180 | 205285 | 2795 | Page content (stat cards, quick actions, issue rows) is phase 8; 3a shows a placeholder. |
| 255115 Dashboard / Overview / Tablet | high-contrast | ready | 820x1180 | 347041 | 2896 | Page content (stat cards, quick actions, issue rows) is phase 8; 3a shows a placeholder. |
| 143452 Issues / Overview / All clear | default | ready | 1440x1024 | 12378 | 7629 | Live times differ from the board's 1:52 pm; no Reminder kind is raised until later phases, so the boards' visitor-card reminder row is absent. |
| 253759 Issues / Overview / All clear | high-contrast | ready | 1440x1024 | 13375 | 8124 | Live times differ from the board's 1:52 pm; no Reminder kind is raised until later phases, so the boards' visitor-card reminder row is absent. |
| 146938 Issues / Overview / Open issues | default | fix-now | 1440x1024 | 32006 | 7718 | Live times differ from the board's 1:52 pm; no Reminder kind is raised until later phases, so the boards' visitor-card reminder row is absent. |
| 254683 Issues / Overview / Open issues | high-contrast | fix-now | 1440x1024 | 187695 | 8258 | Live times differ from the board's 1:52 pm; no Reminder kind is raised until later phases, so the boards' visitor-card reminder row is absent. |
| 652950 Issues / Overview / Tablet | default | fix-now | 820x1180 | 47791 | 2776 | Live times differ from the board's 1:52 pm; no Reminder kind is raised until later phases, so the boards' visitor-card reminder row is absent. |
| 653871 Issues / Overview / Tablet | high-contrast | fix-now | 820x1180 | 177197 | 3157 | Live times differ from the board's 1:52 pm; no Reminder kind is raised until later phases, so the boards' visitor-card reminder row is absent. |
