# ADR-SDDC-16 — The browser tests in the image run in Playwright's bundled Chromium

- **Status:** Accepted, 8 Dec 2026, by Prabha Periasamy, product owner: "I sign ADR-SDDC-16" (typed in the sdd-cloud review session and relayed to this session). The signature covers this record as it stood at commit `127d935d`. The owner chose option A for spec Q14 on 8 Dec 2026 ("accept Chromium for the browser", relayed by the sdd-cloud review session).
- **Plan decision:** D16
- **Requirements driving it:** FR-01, FR-09, FR-57; NFR-14
- **Context:** `browserChannel()` in `tests/e2e/playwright.config.ts` uses `SRIH_BROWSER_CHANNEL` if set, else installed Google Chrome on macOS, else Playwright's bundled browser. The performance test configurations use the same fallback. On the owner's Mac the tests therefore run in installed Chrome; in the Linux image there is no Chrome (spec R17). The setup must give the same result every time it is built (FR-09).
- **Options considered:**
  - **A. Playwright's bundled Chromium, pinned with Playwright 1.65.1 from `package-lock.json`.** Pros: pinned, so every image build and every run uses the same browser. Cons: not the exact browser the laptop uses.
  - **B. Google Chrome stable installed in the image, with `SRIH_BROWSER_CHANNEL=chrome`.** Pros: closer to the laptop. Cons: Chrome stable is not pinned, so two builds of the same image can test with different browsers, and runs would not be reproducible.
- **Decision:** A. B is rejected because Chrome stable is not pinned.
- **Consequences:** The image installs no Google Chrome, and the job removes `SRIH_BROWSER_CHANNEL` from the stage's environment. Every review pack from a cloud run states `browser: Playwright Chromium` next to the tests it lists, through `SDD_RUN_ENVIRONMENT` and a small driver adapter in `build_pack()` (plan section 9, A6); the outcome records the same. The image's self-test checks this (T004), and the phase 1 probe records which browser actually ran (T020). A difference between laptop and cloud results may come from the browser; plan risk K13 covers it.
- **Reversal:** Install a pinned Chrome build, if one becomes available, and set `SRIH_BROWSER_CHANNEL` in the job; change the T004 check.
- **Sources:** spec Q14, R17, FR-57; plan sections 9 and 11; `tests/e2e/playwright.config.ts` (7203d19, `64004bce9349`); `package-lock.json` (Playwright 1.65.1).
