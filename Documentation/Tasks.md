# Tasks: MHS Sports

| Field | Value |
| :--- | :--- |
| **Document Type** | Task Registry & Operational Roadmap |
| **App Name** | Melrose High School Fall Varsity Sports (`mhs.dautovic.com`) |
| **Current Version** | 1.2026.12.31.3 |
| **Status** | Active & Deployed |
| **Last Updated** | 2026-12-31 |

---

## 1. Immediate Next Steps / Active Sprint

- *(No open tasks right now)*

---

## 2. Blocked / Open Questions

- *(None currently blocking)*

---

## 3. Completed Milestones

- [x] **Web Push Deployment, Encrypted Payloads, CI Trigger & Cloudflare `1010` Fix (`worker/`, `send_push.py`, `index.html`, `update-scores.yml`):** Created Cloudflare KV namespace `SUBSCRIPTIONS`, generated/uploaded VAPID secrets & `PUSH_ADMIN_TOKEN`, deployed `mhs-sports-push` (`https://mhs-sports-push.sdfyix.workers.dev`), upgraded Worker with RFC 8291 (`aes128gcm`) encrypted payloads + KV cursor pagination, wired `PUSH_CONFIG` & `syncPushSubscriptionSports()` in `index.html`, connected `send_push.py` in `update-scores.yml`, configured GitHub Actions secrets (`PUSH_WORKER_URL`, `PUSH_ADMIN_TOKEN`), and added an explicit `User-Agent` header in `send_push.py` to resolve Cloudflare Error `1010` blocks. *(Completed: 2026-12-31)*
- [x] **Responsive Master-Detail Settings, Versioning & App Zoom Slider (`index.html`, `volleyball.html`, `sw.js`):** Ported the Brief-style responsive master-detail Settings layout to `index.html`; aligned header logo and action buttons with body container width across desktop and mobile; adopted `version.year.month.day.number` versioning (`1.2026.12.31.1` → `1.2026.12.31.3`); raised **App Zoom** range from `100%–150%` to `100%–160%` with an inline range slider between `+/-` buttons and live readout; and bumped `sw.js` cache to `mhs-sports-v4`. *(Completed: 2026-12-31)*
- [x] **Service Worker Pretty-URL Redirect Fix (`sw.js`):** Fixed `ERR_FAILED` on Cloudflare Pages pretty URLs by stripping redirected responses in `sw.js` (`mhs-sports-v3`). *(Completed: 2026-12-31)*
- [x] **Web Push Worker & Trigger Scaffolding (`worker/`, `send_push.py`):** Added zero-dependency Cloudflare Worker (`worker/push-worker.js` using KV + Web Crypto ES256 VAPID signing, `My Teams` sport filtering, and automatic `404`/`410` endpoint pruning), `worker/wrangler.toml`, `worker/README.md`, and zero-dependency `send_push.py` CI trigger helper. *(Completed: 2026-12-31)*
- [x] **Lazy-Loaded Season Archives & Web Push Client Scaffolding (`build_index.py`, `sw.js`, `index.html`):** Updated `build_index.py` to embed only the active season (`2026`) in `SEASONS_DATA` and emit `SEASON_MANIFEST`, shrinking `index.html` from ~417 KB to ~348 KB while lazy-loading archived seasons (`seasons/<YEAR>.json`) on demand (cached by `sw.js`). Upgraded `sw.js` to `mhs-sports-v2` with `push` and `notificationclick` handlers and added the Settings **Alerts / Game-Day Notifications** row wired to `PUSH_CONFIG`. *(Completed: 2026-12-31)*
- [x] **Design System Alignment, Offline SW & A11y Pass (`sw.js`, `index.html`, `volleyball.html`):** Added offline-first `sw.js` (network-first JSON, stale-while-revalidate shell) registered in both apps; aligned flat borderless pill buttons (`--btn-primary-bg: #2f71e3`, `--btn-secondary-*`), unified calm `--accent-blue` (`#4d7cc7` dark / `#3d6bb0` light), removed all hover jump transforms, softened stacked filter pills, un-boxed desktop Scores container, deepened dark surface separation (`#141416` / `#1c1c1e` on `#0a0a0a`), replaced search/calendar/share emojis with crisp monochrome inline SVGs, and added `:focus-visible` rings + phone touch-target sizing. *(Completed: 2026-12-31)*
- [x] **Personal Design System Adaptation & Settings Sheet (`index.html` & `volleyball.html`):** Unified both apps on neutral dark (`#0a0a0a` desktop / `#000000` OLED mobile) and light (`#f5f5f7`) surfaces with borderless pills/badges/chips, density-aware font rendering, `16px` inputs, modern `<select>` styling, zero `!important`, zero underlines, and a shared `Aa` **Settings** `<dialog>` with **Appearance** (`Auto` / `Light` / `Dark`), **App Zoom** (`100%–150%`), **Text Size** (`Default` / `Large`), **Default Start Tab**, and **My Teams** favorite sports pinning. *(Completed: 2026-12-29)*
- [x] **Girls' Volleyball Multi-Season Dashboard & MaxPreps Scraper (`2009–2026+`):** Added standalone `volleyball.html` dashboard and `volleyball_sync.py` multi-season career/roster scraper bundled via `build_index.py`, plus mobile Liquid Glass bottom nav and un-boxed scores layout. *(Completed: 2026-11-27)*
- [x] **v1.0 Self-Contained Multi-Season Sports PWA:** Deployed zero-dependency offline PWA (`mhs.dautovic.com` on Cloudflare Pages) with automated 6x/day GitHub Actions score/standing scraper (`update_data.py`), MIAA postseason tracking, and `2025`/`2026` season archives. *(Completed: 2026-11-27)*

---

*MHS Sports • Tasks • 2026-12-31*
