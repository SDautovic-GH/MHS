# Tasks: MHS Sports

| Field | Value |
| :--- | :--- |
| **Document Type** | Task Registry & Operational Roadmap |
| **App Name** | Melrose High School Fall Varsity Sports (`mhs.dautovic.com`) |
| **Current Version** | 1.0.0 |
| **Status** | Active & Deployed |
| **Last Updated** | 2026-12-31 |

---

## 1. Immediate Next Steps / Active Sprint

- [ ] **Web Push Notifications (preferred over `.ics` reminders):** Offline service worker (`sw.js`) is now live; next add Web Push subscription UI in **Settings** and lightweight push backend (e.g., Cloudflare Worker + VAPID keys + KV) triggered by `update_data.py` / GitHub Actions for game-day alerts and final scores (supporting `My Teams` filtering and iOS Home Screen PWA install).

---

## 2. Blocked / Open Questions

- *(None currently blocking)*

---

## 3. Completed Milestones

- [x] **Design System Alignment, Offline SW & A11y Pass (`sw.js`, `index.html`, `volleyball.html`):** Added offline-first `sw.js` (network-first JSON, stale-while-revalidate shell) registered in both apps; aligned flat borderless pill buttons (`--btn-primary-bg: #2f71e3`, `--btn-secondary-*`), unified calm `--accent-blue` (`#4d7cc7` dark / `#3d6bb0` light), removed all hover jump transforms, softened stacked filter pills, un-boxed desktop Scores container, deepened dark surface separation (`#141416` / `#1c1c1e` on `#0a0a0a`), replaced search/calendar/share emojis with crisp monochrome inline SVGs, and added `:focus-visible` rings + phone touch-target sizing. *(Completed: 2026-12-31)*
- [x] **Personal Design System Adaptation & Settings Sheet (`index.html` & `volleyball.html`):** Unified both apps on neutral dark (`#0a0a0a` desktop / `#000000` OLED mobile) and light (`#f5f5f7`) surfaces with borderless pills/badges/chips, density-aware font rendering, `16px` inputs, modern `<select>` styling, zero `!important`, zero underlines, and a shared `Aa` **Settings** `<dialog>` with **Appearance** (`Auto` / `Light` / `Dark`), **App Zoom** (`100%–150%`), **Text Size** (`Default` / `Large`), **Default Start Tab**, and **My Teams** favorite sports pinning. *(Completed: 2026-12-29)*
- [x] **Girls' Volleyball Multi-Season Dashboard & MaxPreps Scraper (`2009–2026+`):** Added standalone `volleyball.html` dashboard and `volleyball_sync.py` multi-season career/roster scraper bundled via `build_index.py`, plus mobile Liquid Glass bottom nav and un-boxed scores layout. *(Completed: 2026-11-27)*
- [x] **v1.0 Self-Contained Multi-Season Sports PWA:** Deployed zero-dependency offline PWA (`mhs.dautovic.com` on Cloudflare Pages) with automated 6x/day GitHub Actions score/standing scraper (`update_data.py`), MIAA postseason tracking, and `2025`/`2026` season archives. *(Completed: 2026-11-27)*

---

*MHS Sports • Tasks • 2026-12-31*
