# Shell visual differences

Run 2026-12-13. Tool: scripts/visual-diff.mjs.
Playwright chromium, deviceScaleFactor 1, viewport equals the board size.
A pixel counts as different when any channel differs by more than 8.
Chrome means the sidebar column plus the top bar. The Dashboard body is a placeholder until
phase 8; the Issues body is built.

| Board | Theme | Scenario | Viewport | Full px | Chrome px | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| 98545 Dashboard / Overview / Normal day | default | ready | 1440x1024 | 155760 | 6707 | Page content (stat cards, quick actions, issue rows) is phase 8; 3a shows a placeholder. |
| 253918 Dashboard / Overview / Normal day | high-contrast | ready | 1440x1024 | 298278 | 7405 | Page content (stat cards, quick actions, issue rows) is phase 8; 3a shows a placeholder. |
| 147141 Dashboard / Overview / Closed | default | closed | 1440x1024 | 161236 | 6948 | Page content (stat cards, quick actions, issue rows) is phase 8; 3a shows a placeholder. |
| 254886 Dashboard / Overview / Closed | high-contrast | closed | 1440x1024 | 305014 | 7683 | Page content (stat cards, quick actions, issue rows) is phase 8; 3a shows a placeholder. |
| 143611 Dashboard / Overview / Something’s wrong | default | fix-now | 1440x1024 | 170745 | 6799 | Page content (stat cards, quick actions, issue rows) is phase 8; 3a shows a placeholder. |
| 254422 Dashboard / Overview / Something’s wrong | high-contrast | fix-now | 1440x1024 | 514982 | 7541 | Page content (stat cards, quick actions, issue rows) is phase 8; 3a shows a placeholder. |
| 147372 Dashboard / Overview / Tablet | default | ready | 820x1180 | 205393 | 2795 | Page content (stat cards, quick actions, issue rows) is phase 8; 3a shows a placeholder. |
| 255115 Dashboard / Overview / Tablet | high-contrast | ready | 820x1180 | 347152 | 2896 | Page content (stat cards, quick actions, issue rows) is phase 8; 3a shows a placeholder. |
| 143452 Issues / Overview / All clear | default | ready | 1440x1024 | 11471 | 6722 | Live times differ from the board's 1:52 pm; no Reminder kind is raised until later phases, so the boards' visitor-card reminder row is absent. |
| 253759 Issues / Overview / All clear | high-contrast | ready | 1440x1024 | 12501 | 7250 | Live times differ from the board's 1:52 pm; no Reminder kind is raised until later phases, so the boards' visitor-card reminder row is absent. |
| 146938 Issues / Overview / Open issues | default | fix-now | 1440x1024 | 31180 | 6811 | Live times differ from the board's 1:52 pm; no Reminder kind is raised until later phases, so the boards' visitor-card reminder row is absent. |
| 254683 Issues / Overview / Open issues | high-contrast | fix-now | 1440x1024 | 186915 | 7384 | Live times differ from the board's 1:52 pm; no Reminder kind is raised until later phases, so the boards' visitor-card reminder row is absent. |
| 652950 Issues / Overview / Tablet | default | fix-now | 820x1180 | 47739 | 2776 | Live times differ from the board's 1:52 pm; no Reminder kind is raised until later phases, so the boards' visitor-card reminder row is absent. |
| 653871 Issues / Overview / Tablet | high-contrast | fix-now | 820x1180 | 177153 | 3157 | Live times differ from the board's 1:52 pm; no Reminder kind is raised until later phases, so the boards' visitor-card reminder row is absent. |
| 147676 Getting in / Log in / Default | default | ready | 1440x1024 | 5702 | 0 | The boards show the placeholder story name; the demo shows the real story name. |
| 255419 Getting in / Log in / Default | high-contrast | ready | 1440x1024 | 1474319 | 322560 | The pages before sign-in always show the light theme (decided December 13, 2026), so this high contrast board is compared against the light page and differs everywhere. |
| 147722 Getting in / Log in / First time | default | ready | 1440x1024 | 5684 | 0 | The boards show the placeholder story name; the demo shows the real story name. |
| 255464 Getting in / Log in / First time | high-contrast | ready | 1440x1024 | 1474313 | 322560 | The pages before sign-in always show the light theme (decided December 13, 2026), so this high contrast board is compared against the light page and differs everywhere. |
| 147768 Getting in / Log in / Wrong password | default | ready | 1440x1024 | 7713 | 0 | The boards show the placeholder story name; the demo shows the real story name. |
| 255509 Getting in / Log in / Wrong password | high-contrast | ready | 1440x1024 | 1474318 | 322560 | The pages before sign-in always show the light theme (decided December 13, 2026), so this high contrast board is compared against the light page and differs everywhere. |
| 606551 Getting in / Log in / Logged out after 30 minutes | default | ready | 1440x1024 | 18651 | 0 | The card's centre falls on a half pixel; the board rounds it up and the browser rounds it down, so the page card sits 1 px lower (accepted by the project lead, December 13, 2026). The board shows the placeholder story name. |
| 606610 Getting in / Log in / Logged out after 30 minutes | high-contrast | ready | 1440x1024 | 1474241 | 322560 | The pages before sign-in always show the light theme (decided December 13, 2026), so this high contrast board is compared against the light page and differs everywhere. |
| 650882 Getting in / Log in / Deactivated account | default | ready | 1440x1024 | 7448 | 0 | The boards show the placeholder story name; the demo shows the real story name. |
| 651953 Getting in / Log in / Deactivated account | high-contrast | ready | 1440x1024 | 1474317 | 322560 | The pages before sign-in always show the light theme (decided December 13, 2026), so this high contrast board is compared against the light page and differs everywhere. |
| 147822 Getting in / Choose your password / Default | default | first-login | 1440x1024 | 8285 | 0 | The boards show the placeholder story name; the demo shows the real story name. |
| 255562 Getting in / Choose your password / Default | high-contrast | first-login | 1440x1024 | 10367 | 0 | The boards show the placeholder story name; the demo shows the real story name. |
| 601392 Setup / First-time setup / Default | default | fresh | 1440x1024 | 21586 | 0 | The board places the card at y 118 for a centre of 118.5 (the log in board rounds 238.5 up), so the page card sits 1 px lower (accepted by the project lead, December 13, 2026). |
| 602201 Setup / First-time setup / Default | high-contrast | fresh | 1440x1024 | 1474086 | 322560 | The pages before sign-in always show the light theme (decided December 13, 2026), so this high contrast board is compared against the light page and differs everywhere. |
| 601725 Setup / First-time setup / Restore dialog | default | fresh | 1440x1024 | 47363 | 0 | The board shows software version 2.1.0, drawn when the hub was 2.1.0; this hub is 2.0.0, so the fixture backup reads 2.0.0. Choosing a file sends it at once, so the setup fields behind the dialog are empty where the board shows them typed. The board places the dialog 11 px below the window's centre; the page centres it, as every other dialog does (accepted by the project lead, December 13, 2026). |
| 602534 Setup / First-time setup / Restore dialog | high-contrast | fresh | 1440x1024 | 1472355 | 322560 | The pages before sign-in always show the light theme (decided December 13, 2026), so this high contrast board is compared against the light page and differs everywhere. |
| 601472 Setup / First-time setup / After Create administrator account | default | fresh | 1440x1024 | 280898 | 24518 | The Open Exhibit button, stats and quick actions are phase 8; the demo shows the placeholder there, so the Start with your story note sits 248 px higher than on the board. Cropped and lined up, the note differs from the board only in letter smoothing (4,123 pixels). |
| 602281 Setup / First-time setup / After Create administrator account | high-contrast | fresh | 1440x1024 | 319620 | 25457 | A new account starts in the light theme, so the capture switches to high contrast from the user menu first; that second page load has already shown the welcome toast once, so the toast is absent. Stats and quick actions are phase 8. |
| 120631 System / Staff accounts / Deactivated account | default | ready | 1440x2848 | 28535 | 6439 | Only the top of the page down to the Staff accounts table is compared (y 0-790). Museum settings, Hub settings and Logs are phase 11, so their tabs are not shown yet. The board's sidebar shows the placeholder story name. |
| 257944 System / Staff accounts / Deactivated account | high-contrast | ready | 1440x2848 | 30276 | 6934 | Only the top of the page down to the Staff accounts table is compared (y 0-790). Museum settings, Hub settings and Logs are phase 11, so their tabs are not shown yet. The board's sidebar shows the placeholder story name. |
| 101465 System / Add staff account / Default | default | ready | 1440x1024 | 26071 | 6878 | The board's sidebar shows the placeholder story name. |
| 286772 System / Add staff account / Default | high-contrast | ready | 1440x1024 | 35137 | 7357 | The board's sidebar shows the placeholder story name. |
| 99263 System / Edit staff account / Default | default | all-active | 1440x1024 | 28829 | 6878 | The board's sidebar shows the placeholder story name. |
| 284570 System / Edit staff account / Default | high-contrast | all-active | 1440x1024 | 37587 | 7357 | The board's sidebar shows the placeholder story name. |
| 100153 System / Edit staff account / Regenerate username | default | all-active | 1440x1024 | 31036 | 6878 | The board's sidebar shows the placeholder story name. |
| 285460 System / Edit staff account / Regenerate username | high-contrast | all-active | 1440x1024 | 39964 | 7357 | The board's sidebar shows the placeholder story name. |
| 100586 System / Edit staff account / Deactivated | default | ready | 1440x1024 | 32486 | 6878 | The board's sidebar shows the placeholder story name. |
| 285893 System / Edit staff account / Deactivated | high-contrast | ready | 1440x1024 | 41612 | 7357 | The board's sidebar shows the placeholder story name. |
| 627067 System / Edit staff account / Reset password | default | all-active | 1440x1024 | 28066 | 5631 | The board's sidebar shows the placeholder story name. |
| 627983 System / Edit staff account / Reset password | high-contrast | all-active | 1440x1024 | 44096 | 5574 | The high-contrast dialog is 4 px taller for its border, yet the board keeps it at the default board's position, 2 px below the window's centre; the page centres it, as every other dialog does. The board shows the placeholder story name. |
| 627298 System / Edit staff account / Password reset | default | all-active | 1440x1024 | 29849 | 6878 | The board's sidebar shows the placeholder story name. |
| 628214 System / Edit staff account / Password reset | high-contrast | all-active | 1440x1024 | 39709 | 7357 | The board's sidebar shows the placeholder story name. |
| 627521 System / Edit staff account / Deactivate | default | all-active | 1440x1024 | 32650 | 5631 | The board's sidebar shows the placeholder story name. |
| 628437 System / Edit staff account / Deactivate | high-contrast | all-active | 1440x1024 | 33590 | 5574 | The board's sidebar shows the placeholder story name. |
| 627740 System / Edit staff account / Account deactivated | default | all-active | 1440x1024 | 33612 | 6878 | The board's sidebar shows the placeholder story name. |
| 628656 System / Edit staff account / Account deactivated | high-contrast | all-active | 1440x1024 | 43873 | 7357 | The board's sidebar shows the placeholder story name. |
| 101246 System / Edit staff account / Leave without saving | default | all-active | 1440x1024 | 26793 | 5631 | The board's sidebar shows the placeholder story name. |
| 286553 System / Edit staff account / Leave without saving | high-contrast | all-active | 1440x1024 | 40036 | 5574 | The board's sidebar shows the placeholder story name. |
| 100363 System / Edit staff account / Account restored | default | ready | 1440x1024 | 29856 | 6878 | The board's sidebar shows the placeholder story name. |
| 285670 System / Edit staff account / Account restored | high-contrast | ready | 1440x1024 | 38735 | 7357 | The board's sidebar shows the placeholder story name. |
| 98780 Dashboard / User menu / Open | default | ready | 1440x1024 | 2907 | 661 | Only the menu strip (x 1168-1440, y 0-245, the button and the open panel) is compared; the body below is the phase 8 placeholder. The remaining pixels are letter edges and corner pixels, which the design renderer and Chromium draw differently. |
| 254153 Dashboard / User menu / Open | high-contrast | ready | 1440x1024 | 2715 | 674 | Only the menu strip (x 1168-1440, y 0-245, the button and the open panel) is compared; the body below is the phase 8 placeholder. The remaining pixels are letter edges and corner pixels, which the design renderer and Chromium draw differently. |
