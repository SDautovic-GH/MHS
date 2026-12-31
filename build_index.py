#!/usr/bin/env python3
"""
MHS Index Standings & Multi-Season Synchronizer
Synchronizes all seasons (seasons/*.json) into index.html
while keeping individual season JSON files and 2026 live scores fresh.
"""
import json
import re
import os

def main():
    script_dir = os.path.dirname(os.path.abspath(__file__))
    os.chdir(script_dir)

    if not os.path.exists("index.html"):
        print("[-] Missing index.html")
        return

    os.makedirs("seasons", exist_ok=True)

    # 1. Synchronize 2026 season file if scores.json, standings.json, players.json exist
    season_2026_file = os.path.join("seasons", "2026.json")
    if os.path.exists(season_2026_file):
        with open(season_2026_file, "r", encoding="utf-8") as f:
            s2026 = json.load(f)
    else:
        s2026 = {"season": "2026", "label": "Fall 2026", "events": [], "scores": {}, "standings": {}, "players": {}}

    if os.path.exists("scores.json"):
        with open("scores.json", "r", encoding="utf-8") as f:
            s2026["scores"] = json.load(f).get("scores", {})

    if os.path.exists("standings.json"):
        with open("standings.json", "r", encoding="utf-8") as f:
            s2026["standings"] = json.load(f).get("standings", {})

    if os.path.exists("players.json"):
        with open("players.json", "r", encoding="utf-8") as f:
            s2026["players"] = json.load(f).get("sports", {})

    if os.path.exists("schedule.json"):
        with open("schedule.json", "r", encoding="utf-8") as f:
            sched_data = json.load(f).get("schedule", {})
        for ev in s2026.get("events", []):
            key = f"{ev['sport']}|{ev['date']}"
            if key in sched_data:
                ev["isHome"] = sched_data[key]["isHome"]
                ev["venue"] = sched_data[key]["venue"]
                if sched_data[key].get("opponent") and ev.get("opp") in ["TBA", "", None]:
                    ev["opp"] = sched_data[key]["opponent"]
            if key in s2026.get("scores", {}):
                sc = s2026["scores"][key]
                if sc.get("opponent") and ev.get("opp") in ["TBA", "", None]:
                    opp = sc["opponent"]
                    if opp == "Reading Memorial": opp = "Reading"
                    elif opp == "Woburn Memorial": opp = "Woburn"
                    elif opp == "Wakefield Memorial": opp = "Wakefield"
                    ev["opp"] = opp

    with open(season_2026_file, "w", encoding="utf-8") as f:
        json.dump(s2026, f, indent=2)

    # 2. Gather all seasons from seasons/*.json
    seasons_data = {}
    for fn in sorted(os.listdir("seasons")):
        if fn.endswith(".json"):
            s_key = fn.replace(".json", "")
            with open(os.path.join("seasons", fn), "r", encoding="utf-8") as f:
                seasons_data[s_key] = json.load(f)

    print(f"[*] Loaded {len(seasons_data)} season(s): {', '.join(seasons_data.keys())}")

    # 3. Read index.html and embed only the active/latest season for fast initial load.
    # Historical archives stay in seasons/<YEAR>.json and lazy-load on demand (cached by sw.js).
    with open("index.html", "r", encoding="utf-8") as f:
        html = f.read()

    sorted_keys = sorted(seasons_data.keys())
    active_key = sorted_keys[-1] if sorted_keys else "2026"
    embedded_seasons = {active_key: seasons_data[active_key]} if active_key in seasons_data else {}
    season_manifest = {
        k: {
            "label": v.get("label") or f"Fall {k}",
            "eventCount": len(v.get("events", [])),
            "scoreCount": len(v.get("scores", {})),
            "embedded": (k == active_key),
        }
        for k, v in sorted(seasons_data.items())
    }

    seasons_json_str = json.dumps(embedded_seasons)
    manifest_json_str = json.dumps(season_manifest)

    count = 0
    if "const SEASONS_DATA =" in html:
        updated_html, count = re.subn(
            r"const SEASONS_DATA = \{.*?\};\n",
            lambda m: f"const SEASONS_DATA = {seasons_json_str};\n",
            html
        )
        if "const SEASON_MANIFEST =" in updated_html:
            updated_html, m_count = re.subn(
                r"const SEASON_MANIFEST = \{.*?\};\n",
                lambda m: f"const SEASON_MANIFEST = {manifest_json_str};\n",
                updated_html
            )
        else:
            updated_html, m_count = re.subn(
                r"(const SEASONS_DATA = \{.*?\};\n)",
                lambda m: m.group(1) + f"const SEASON_MANIFEST = {manifest_json_str};\n",
                updated_html
            )
        if m_count > 0:
            print(f"[✓] Synchronized SEASON_MANIFEST ({len(season_manifest)} season(s), active embedded: {active_key})")
    else:
        target_pattern = r"const events = \[[\s\S]*?let currentPlayersData = INITIAL_PLAYERS;\n"
        replacement = (
            f"const SEASONS_DATA = {seasons_json_str};\n"
            f"const SEASON_MANIFEST = {manifest_json_str};\n\n"
            "const SafeStorage = {\n"
            "  getItem: function(key) {\n"
            "    try { return localStorage.getItem(key); } catch (e) { return null; }\n"
            "  },\n"
            "  setItem: function(key, val) {\n"
            "    try { localStorage.setItem(key, val); } catch (e) {}\n"
            "  },\n"
            "  removeItem: function(key) {\n"
            "    try { localStorage.removeItem(key); } catch (e) {}\n"
            "  }\n"
            "};\n\n"
            "let currentSeason = SafeStorage.getItem('mhs_selected_season') || '2026';\n"
            "if (!SEASONS_DATA[currentSeason]) {\n"
            "  const available = Object.keys(SEASONS_DATA).sort();\n"
            "  currentSeason = available.length > 0 ? available[available.length - 1] : '2026';\n"
            "}\n\n"
            "let events = (SEASONS_DATA[currentSeason] && SEASONS_DATA[currentSeason].events) || [];\n"
            "let INITIAL_STANDINGS = (SEASONS_DATA[currentSeason] && SEASONS_DATA[currentSeason].standings) || {};\n"
            "let currentStandingsData = INITIAL_STANDINGS;\n"
            "let INITIAL_SCORES = (SEASONS_DATA[currentSeason] && SEASONS_DATA[currentSeason].scores) || {};\n"
            "let INITIAL_PLAYERS = (SEASONS_DATA[currentSeason] && SEASONS_DATA[currentSeason].players) || {};\n"
            "let currentPlayersData = INITIAL_PLAYERS;\n"
        )
        updated_html, count = re.subn(target_pattern, lambda m: replacement, html)

    if count > 0:
        with open("index.html", "w", encoding="utf-8") as f:
            f.write(updated_html)
        print(f"[✓] Successfully synchronized SEASONS_DATA in index.html ({count} replacement, embedded: {active_key})")
    else:
        print("[-] Warning: Could not match SEASONS_DATA or flat variables in index.html")

    # 4. Synchronize VOLLEYBALL_STATS into volleyball.html for offline-ready performance dashboard
    if os.path.exists("volleyball_stats.json") and os.path.exists("volleyball.html"):
        with open("volleyball_stats.json", "r", encoding="utf-8") as f:
            vb_data = json.load(f)
        with open("volleyball.html", "r", encoding="utf-8") as f:
            vb_html = f.read()
        vb_json_str = json.dumps(vb_data)
        updated_vb, vb_count = re.subn(
            r"const VOLLEYBALL_STATS = \{.*?\};\n",
            lambda m: f"const VOLLEYBALL_STATS = {vb_json_str};\n",
            vb_html
        )
        if vb_count > 0:
            with open("volleyball.html", "w", encoding="utf-8") as f:
                f.write(updated_vb)
            print(f"[✓] Successfully synchronized VOLLEYBALL_STATS in volleyball.html ({vb_count} replacement)")
        else:
            print("[-] Warning: Could not match VOLLEYBALL_STATS in volleyball.html")

if __name__ == "__main__":
    main()
