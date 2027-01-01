# Brief: MHS Sports

| Field | Value |
| :--- | :--- |
| **Document Type** | Project Brief & Architectural Summary |
| **App Name** | Melrose High School Fall Varsity Sports (`MHS`) |
| **Repository** | `SDautovic-GH/MHS` |
| **Live URL** | `https://mhs.dautovic.com/` |
| **Current Version** | 1.2026.12.31.3 |
| **Status** | Active & Deployed |
| **Last Updated** | 2026-12-31 |

---

## 1. Goal & Scope

- **One-Line Goal:** Fast, calm, offline-capable Progressive Web App for Melrose High School Fall Varsity athletics—consolidating ArbiterLive schedules and MaxPreps scores, Middlesex League standings, player rosters/stats, venue directions, optional Web Push alerts, and multi-season archives (`2025`, `2026`, and beyond).
- **Audience:** MHS families, student-athletes, coaches, and supporters on iOS Safari (standalone PWA) and desktop browsers.
- **Companion App:** Standalone Girls' Volleyball Performance Dashboard (`volleyball.html`, `2009–2026+`) linked from **Standings** (`mhs.dautovic.com/volleyball`).
- **Out of Scope:** External runtime JS/CSS frameworks, npm build toolchains, user accounts, or backend database servers.

---

## 2. Architecture & Stack

| Component | Path | Role |
| :--- | :--- | :--- |
| **Frontend PWA** | `index.html` | Zero-dependency single-file UI, light/dark tokens, embedded active-season `SEASONS_DATA`, `SEASON_MANIFEST`, and background sync. |
| **Volleyball Dashboard** | `volleyball.html` | Zero-dependency 18-season Girls' Volleyball analytics (`2009–2026+`). |
| **Service Worker** | `sw.js` | Offline-first caching (`mhs-sports-v4`: network-first JSON, stale-while-revalidate shell, redirected response stripping), `push`, and `notificationclick`. |
| **Data & Season Pipeline** | `update_data.py`, `volleyball_sync.py`, `build_index.py`, `extract_2025.py` | Dual-source ArbiterLive + MaxPreps scrapers, archive extraction, and season bundler (`seasons/<YEAR>.json` → `index.html` / `volleyball.html`). |
| **Web Push Worker** | `worker/push-worker.js`, `worker/wrangler.toml`, `send_push.py` | Zero-dependency Cloudflare Worker (`mhs-sports-push`) with KV (`SUBSCRIPTIONS`), Web Crypto ES256 VAPID signing, RFC 8291 (`aes128gcm`) encrypted payloads, `My Teams` filtering, and `404`/`410` pruning. |
| **Automation & Deploy** | `.github/workflows/update-scores.yml`, `SyncGit-macOS-MHS.ps1`, `SyncGit-MHS.ps1` | 6× daily scraper + `send_push.py` trigger; pushes to `main` auto-deploy to Cloudflare Pages (`mhs.dautovic.com`) and mirror to GitHub Pages. |

---

## 3. Locked Decisions

| Date | Decision | Rationale |
| :--- | :--- | :--- |
| 2026-10-16 | Single-file zero-dependency PWA | Instant cold start, 100% offline reliability, zero build overhead. |
| 2026-10-22 | `seasons/<YEAR>.json` + `build_index.py` | Separates historical archives from the active season and avoids hand-editing `SEASONS_DATA`. |
| 2026-11-12 | Omit `[skip ci]` from CI auto-commits | Cloudflare Pages skips builds with `[skip ci]`; `GITHUB_TOKEN` pushes do not recurse Actions. |
| 2026-11-14 | Value-based MaxPreps `athleteData` parsing | Prevents shifted trailing tuple indices from corrupting player names, years, or links. |
| 2026-11-25 | Mobile floating capsule nav (`<= 640px`) | Keeps header single-row on phones; un-boxes Scores cards for wider opponent labels. |
| 2026-12-01 | Standalone `volleyball.html` dashboard | Isolates 18-season analytics (`2009–2026+`) in a zero-dependency companion page. |
| 2026-12-31 | Offline SW + `SEASON_MANIFEST` lazy-loading | Embeds only active season (`2026`), shrinking `index.html` from ~417 KB to ~348 KB; lazy-loads archives on demand. |
| 2026-12-31 | Zero-dependency Web Push Worker | Encrypted RFC 8291 push notifications scoped to `My Teams` without external servers or npm deps. |
| 2026-12-31 | Design system, master-detail Settings & `1.YYYY.MM.DD.N` | Brief-style responsive Settings, `App Zoom` `100%–160%` slider + live readout, container-aligned header, flat borderless pills, monochrome inline SVGs, and `:focus-visible` rings. |

---

## 4. Known Dead Ends & Guardrails

- **MaxPreps `athleteData` schema:** `a[7]` is grade code (`9`–`12`), jersey is `a[8]`; match `profileUrl` and `year` by value. Duplicate `careerid`s are merged by normalized canonical name.
- **Cloudflare Pages pretty-URL redirects:** Returning redirected `Response` objects from `sw.js` causes `ERR_FAILED`; always strip redirected responses before responding/caching.
- **Cloudflare Error `1010` in `send_push.py`:** Default `urllib` `User-Agent` is blocked on `workers.dev`; always pass an explicit `User-Agent`.
- **Archive state isolation:** `loadDynamicScoresAndStandings()` may only mutate active UI state when `currentSeason === '2026'`.
- **TDZ safety:** Declare `SafeStorage` before `currentSeason` and any top-level state init in `index.html`.
- **Mobile header clearance (`<= 480px`):** Keep `#sport-picker-btn` at `width: auto; max-width: 125px; flex-shrink: 0;` so the search button never clips.

---

## 5. Related Docs & Links

| Resource | Path / URL |
| :--- | :--- |
| **Detailed PRD & Tech Spec** | [Documentation/MHS-PRD-v1.0.md](MHS-PRD-v1.0.md) |
| **Task Registry** | [Documentation/Tasks.md](Tasks.md) |
| **Agent Operating Rules** | [AGENTS.md](../AGENTS.md) |
| **Repository Overview** | [README.md](../README.md) |
| **Push Worker Docs** | [worker/README.md](../worker/README.md) |
| **Production Site** | `https://mhs.dautovic.com/` |
| **Push Worker Endpoint** | `https://mhs-sports-push.sdfyix.workers.dev` |

---

*MHS Sports • Brief • 2026-12-31*
