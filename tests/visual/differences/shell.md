# Shell visual differences

Run 2026-12-12. Tool: scripts/visual-diff.mjs.
Playwright chromium, deviceScaleFactor 1, viewport equals the board size.
A pixel counts as different when any channel differs by more than 8.
Chrome means the sidebar column plus the top bar; the page body is still placeholder.

| Board | Theme | Scenario | Viewport | Full px | Chrome px | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| 98545 Dashboard / Overview / Normal day | default | ready | 1440x1024 | 158296 | 8268 | Page content (stat cards, quick actions, issue rows) is phase 8; 3a shows a placeholder. |
| 253918 Dashboard / Overview / Normal day | high-contrast | ready | 1440x1024 | 301116 | 9259 | Page content (stat cards, quick actions, issue rows) is phase 8; 3a shows a placeholder. |
| 147141 Dashboard / Overview / Closed | default | closed | 1440x1024 | 162491 | 8066 | Page content (stat cards, quick actions, issue rows) is phase 8; 3a shows a placeholder. |
| 254886 Dashboard / Overview / Closed | high-contrast | closed | 1440x1024 | 306663 | 9222 | Page content (stat cards, quick actions, issue rows) is phase 8; 3a shows a placeholder. |
| 143611 Dashboard / Overview / Something’s wrong | default | fix-now | 1440x1024 | 175939 | 11019 | Page content (stat cards, quick actions, issue rows) is phase 8; 3a shows a placeholder. |
| 254422 Dashboard / Overview / Something’s wrong | high-contrast | fix-now | 1440x1024 | 520624 | 12179 | Page content (stat cards, quick actions, issue rows) is phase 8; 3a shows a placeholder. |
| 147372 Dashboard / Overview / Tablet | default | ready | 820x1180 | 208174 | 4625 | Page content (stat cards, quick actions, issue rows) is phase 8; 3a shows a placeholder. |
| 255115 Dashboard / Overview / Tablet | high-contrast | ready | 820x1180 | 350785 | 5569 | Page content (stat cards, quick actions, issue rows) is phase 8; 3a shows a placeholder. |
| 143452 Issues / Overview / All clear | default | ready | 1440x1024 | 18210 | 8270 | Issue rows are full-width phase 8 rows; 3a shows the simple list. |
| 253759 Issues / Overview / All clear | high-contrast | ready | 1440x1024 | 98329 | 9101 | Issue rows are full-width phase 8 rows; 3a shows the simple list. |
| 652950 Issues / Overview / Tablet | default | ready | 820x1180 | 39374 | 7630 | Issue rows are full-width phase 8 rows; 3a shows the simple list. |
| 653871 Issues / Overview / Tablet | high-contrast | ready | 820x1180 | 329016 | 8571 | Issue rows are full-width phase 8 rows; 3a shows the simple list. |
