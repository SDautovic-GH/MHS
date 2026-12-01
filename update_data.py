#!/usr/bin/env python3
"""
MHS Sports Data Updater
Fetches 2026 Middlesex League standings and live game scores from MaxPreps for Melrose High School.
Only attaches scores to official games in the 2026 Fall Varsity Schedule.
Generates scores.json and standings.json for the MHS web app.
"""

import json
import os
import re
import ssl
import sys
import urllib.request
from datetime import datetime

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
}
CTX = ssl.create_default_context()

SPORTS_CONFIG = {
    "Football": {
        "slug": "football",
        "name": "Football"
    },
    "Boys' Soccer": {
        "slug": "soccer",
        "name": "Boys' Soccer"
    },
    "Girls' Soccer": {
        "slug": "soccer/girls",
        "name": "Girls' Soccer"
    },
    "Girls' Volleyball": {
        "slug": "volleyball",
        "name": "Girls' Volleyball"
    },
    "Field Hockey": {
        "slug": "field-hockey",
        "name": "Field Hockey"
    }
}

# ArbiterLive Team IDs for Melrose High School (Entity ID: 14381)
# Official MIAA platform used by athletic directors for schedules and scores
ARBITER_TEAMS = {
    "Golf": "9009654",
    "Football": "856419",
    "Boys' Soccer": "5616965",
    "Girls' Soccer": "5616968",
    "Girls' Volleyball": "4044277",
    "Field Hockey": "4285421"
}

def fetch_url(url, timeout=12):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, context=CTX, timeout=timeout) as resp:
        return resp.read().decode("utf-8")

def extract_next_data(html):
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.DOTALL)
    if m:
        try:
            return json.loads(m.group(1))
        except Exception as e:
            print(f"Error parsing JSON: {e}")
    return None

def normalize_opponent(opp_str):
    if not opp_str or opp_str.strip().upper() == 'TBA':
        return 'TBA'
    clean = opp_str.strip()
    clean = re.sub(r'\s+(Regional\s+)?High\s+School.*$', '', clean, flags=re.IGNORECASE).strip()
    clean = re.sub(r'\s+High\s*$', '', clean, flags=re.IGNORECASE).strip()
    clean = re.sub(r'\s+Memorial\s+HS.*$', '', clean, flags=re.IGNORECASE).strip()
    if clean.lower() == 'reading memorial': return 'Reading'
    if clean.lower() == 'woburn memorial': return 'Woburn'
    if clean.lower() == 'wakefield memorial': return 'Wakefield'
    if clean.lower() == 'doherty memorial': return 'Doherty Memorial'
    return clean

def normalize_venue(venue_str, is_home, sport_label, opp_name):
    if is_home:
        if sport_label == "Girls' Volleyball": return "MVMMS"
        if sport_label == "Football": return "Fred Green Field"
        if sport_label == "Golf": return "Bellevue Golf Club"
        return "Pine Banks"
    if not venue_str or venue_str.strip().upper() == 'TBA':
        return opp_name
    clean = re.sub(r'\s+High\s+School.*$', '', venue_str, flags=re.IGNORECASE).strip()
    return clean if clean else opp_name

def sync_and_load_scheduled_events():
    """
    Synchronizes scheduled events for 2026:
    1. Resolves any TBA opponents and venues from official ArbiterLive and MaxPreps schedules.
    2. Auto-discovers upcoming varsity playoff contests (MIAA Tournament) and adds them to seasons/2026.json.
    3. Returns a dictionary of all scheduled events keyed by sport|date.
    """
    season_2026_file = os.path.join("seasons", "2026.json")
    s2026 = {"season": "2026", "label": "Fall 2026", "events": []}
    if os.path.exists(season_2026_file):
        try:
            with open(season_2026_file, "r", encoding="utf-8") as f:
                s2026 = json.load(f)
        except Exception as e:
            print(f"[-] Error loading {season_2026_file}: {e}")

    events_list = s2026.get("events", [])
    events_map = {f"{e['sport']}|{e['date']}": e for e in events_list}
    updated_or_added = 0

    months = {
        'Jan':'01','Feb':'02','Mar':'03','Apr':'04','May':'05','Jun':'06',
        'Jul':'07','Aug':'08','Sep':'09','Oct':'10','Nov':'11','Dec':'12'
    }

    print("[*] Scanning ArbiterLive & MaxPreps for playoff matchups and TBA schedule resolution...")

    # 1. Scan ArbiterLive for all varsity sports (MIAA official schedule)
    for sport_label, team_id in ARBITER_TEAMS.items():
        url = f"https://www.arbiterlive.com/Teams/Schedule/{team_id}?activeEntityId=14381"
        try:
            html = fetch_url(url, timeout=10)
            rows = re.findall(r'<tr[^>]*>(.*?)</tr>', html, re.DOTALL)
            for r in rows:
                tds = re.findall(r'<td[^>]*>(.*?)</td>', r, re.DOTALL)
                if len(tds) < 4:
                    continue
                cleaned = [' '.join(re.sub(r'<[^>]+>', ' ', td).split()) for td in tds]
                d_m = re.search(r'\b(Aug|Sep|Oct|Nov|Dec)\s+(\d{1,2})\b', cleaned[0])
                if not d_m:
                    continue
                iso_date = f"2026-{months[d_m.group(1)]}-{d_m.group(2).zfill(2)}"
                s_key = "Cross Country" if "Cross Country" in sport_label else sport_label
                key = f"{s_key}|{iso_date}"
                is_home = (cleaned[1].strip() == 'vs')
                opp_raw = cleaned[2].strip()
                venue_raw = cleaned[3].strip() if len(cleaned) > 3 else ''
                time_m = re.search(r'\b\d{1,2}:\d{2}\s*(?:AM|PM)\b', cleaned[0], re.IGNORECASE)
                time_str = time_m.group(0) if time_m else 'TBD'

                norm_opp = normalize_opponent(opp_raw)
                norm_venue = normalize_venue(venue_raw, is_home, s_key, norm_opp)

                if key in events_map:
                    ev = events_map[key]
                    if ev.get("opp") in ["TBA", "", None] and norm_opp != "TBA":
                        ev["opp"] = norm_opp
                        updated_or_added += 1
                        print(f"  [✓] Updated opponent for {key}: {norm_opp}")
                    if ev.get("venue") in ["TBA", "", None] and norm_venue != "TBA":
                        ev["venue"] = norm_venue
                        updated_or_added += 1
                    if ev.get("time") in ["TBD", "TBA", "", None] and time_str != "TBD":
                        ev["time"] = time_str
                else:
                    # New playoff / scheduled game in Fall 2026 (Aug - Nov)
                    if "2026-08-01" <= iso_date <= "2026-11-30":
                        new_ev = {
                            "date": iso_date,
                            "time": time_str,
                            "sport": s_key,
                            "opp": norm_opp,
                            "isHome": is_home,
                            "venue": norm_venue
                        }
                        events_list.append(new_ev)
                        events_map[key] = new_ev
                        updated_or_added += 1
                        print(f"  [+] Discovered new playoff/scheduled contest: {s_key} on {iso_date} vs {norm_opp}")
        except Exception as e:
            print(f"  [x] Error scanning ArbiterLive schedule for {sport_label}: {e}")

    # 2. Scan MaxPreps contests
    for sport_label, cfg in SPORTS_CONFIG.items():
        slug = cfg["slug"]
        url = f"https://www.maxpreps.com/ma/melrose/melrose-red-hawks/{slug}/schedule/"
        try:
            html = fetch_url(url)
            data = extract_next_data(html)
            if not data:
                continue
            contests = data.get("props", {}).get("pageProps", {}).get("contests", [])
            for c in contests:
                teams = c[0]
                if len(teams) < 2:
                    continue
                mhs = next((t for t in teams if "melrose" in t[14].lower()), None)
                opp = next((t for t in teams if "melrose" not in t[14].lower()), None)
                if not mhs or not opp:
                    continue
                iso_date = c[11][:10] if len(c) > 11 and c[11] else ""
                if not iso_date or not ("2026-08-01" <= iso_date <= "2026-11-30"):
                    continue
                key = f"{sport_label}|{iso_date}"
                is_home = (mhs[4] == 1)
                norm_opp = normalize_opponent(opp[14])
                norm_venue = normalize_venue("", is_home, sport_label, norm_opp)

                if key in events_map:
                    ev = events_map[key]
                    if ev.get("opp") in ["TBA", "", None] and norm_opp != "TBA":
                        ev["opp"] = norm_opp
                        updated_or_added += 1
                        print(f"  [✓] Updated opponent from MaxPreps for {key}: {norm_opp}")
                else:
                    new_ev = {
                        "date": iso_date,
                        "time": "TBD",
                        "sport": sport_label,
                        "opp": norm_opp,
                        "isHome": is_home,
                        "venue": norm_venue
                    }
                    events_list.append(new_ev)
                    events_map[key] = new_ev
                    updated_or_added += 1
                    print(f"  [+] Discovered new MaxPreps playoff/contest: {sport_label} on {iso_date} vs {norm_opp}")
        except Exception:
            pass

    # Sort events chronologically
    events_list.sort(key=lambda x: (x["date"], x.get("time", "")))
    s2026["events"] = events_list

    # Save seasons/2026.json if updated
    if updated_or_added > 0:
        with open(season_2026_file, "w", encoding="utf-8") as f:
            json.dump(s2026, f, indent=2)
        print(f"[✓] Saved updated seasons/2026.json ({len(events_list)} total events, {updated_or_added} changes/additions)")

    scheduled_events = {}
    for ev in events_list:
        scheduled_events[f"{ev['sport']}|{ev['date']}"] = {
            "sport": ev["sport"],
            "date": ev["date"],
            "opponent": ev.get("opp", ""),
            "isHome": ev.get("isHome", True),
            "venue": ev.get("venue", "")
        }
    return scheduled_events

def load_scheduled_events():
    return sync_and_load_scheduled_events()

def fetch_arbiter_scores(scheduled_events):
    print("[*] Checking for completed game scores on ArbiterLive (MIAA)...")
    months = {
        'Jan':'01','Feb':'02','Mar':'03','Apr':'04','May':'05','Jun':'06',
        'Jul':'07','Aug':'08','Sep':'09','Oct':'10','Nov':'11','Dec':'12'
    }
    arbiter_scores = {}
    total_found = 0

    for sport_label, team_id in ARBITER_TEAMS.items():
        url = f"https://www.arbiterlive.com/Teams/Schedule/{team_id}?activeEntityId=14381"
        try:
            html = fetch_url(url, timeout=10)
            rows = re.findall(r'<tr[^>]*>(.*?)</tr>', html, re.DOTALL)
            sport_found = 0
            for r in rows:
                tds = re.findall(r'<td[^>]*>(.*?)</td>', r, re.DOTALL)
                if len(tds) < 5:
                    continue
                cleaned = [' '.join(re.sub(r'<[^>]+>', ' ', td).split()) for td in tds]
                date_col = cleaned[0]
                date_match = re.search(r'\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+(\d{1,2})\b', date_col)
                if not date_match:
                    continue
                m_str, d_str = date_match.group(1), date_match.group(2).zfill(2)
                iso_date = f"2026-{months[m_str]}-{d_str}"
                key = f"{sport_label}|{iso_date}"

                if key not in scheduled_events:
                    continue

                res_col = ''
                for col in cleaned[3:]:
                    if re.search(r'\b[WLT]\s*[\d\.]+\s*-\s*[\d\.]+', col):
                        res_col = col
                        break

                if res_col:
                    m = re.search(r'\b([WLT])\s*([\d\.]+)\s*-\s*([\d\.]+)', res_col)
                    if m:
                        res_letter = m.group(1)
                        mhs_score = float(m.group(2)) if '.' in m.group(2) else int(m.group(2))
                        opp_score = float(m.group(3)) if '.' in m.group(3) else int(m.group(3))
                        res_word = 'WIN' if res_letter == 'W' else ('LOSS' if res_letter == 'L' else 'TIE')
                        ev = scheduled_events[key]
                        arbiter_scores[key] = {
                            "sport": sport_label,
                            "date": iso_date,
                            "opponent": ev["opponent"],
                            "mhsScore": mhs_score,
                            "oppScore": opp_score,
                            "result": res_word,
                            "status": "Final",
                            "isHome": ev["isHome"],
                            "source": "ArbiterLive"
                        }
                        sport_found += 1
                        total_found += 1

            if sport_found > 0:
                print(f"  [+] {sport_label:18}: {sport_found} completed score(s)")
        except Exception as e:
            print(f"  [x] {sport_label:18}: ArbiterLive error ({e})")

    print(f"[*] Total ArbiterLive scores retrieved: {total_found}")
    return arbiter_scores

def fetch_volleyball_set_scores(match_url):
    if not match_url:
        return None
    try:
        html = fetch_url(match_url, timeout=8)
        tables = re.findall(r'<table[^>]*>(.*?)</table>', html, re.DOTALL)
        for t in tables:
            headers = [re.sub(r'<[^>]+>', '', th).strip() for th in re.findall(r'<th[^>]*>(.*?)</th>', t[:1000], re.DOTALL)]
            set_headers = [h for h in headers if re.match(r'^S\d+$', h)]
            if not set_headers:
                continue
            tbody = re.search(r'<tbody>(.*?)</tbody>', t, re.DOTALL)
            if not tbody:
                continue
            rows = re.findall(r'<tr[^>]*>(.*?)</tr>', tbody.group(1), re.DOTALL)
            mhs_scores = []
            opp_scores = []
            for r in rows:
                is_mhs = 'melrose' in r.lower()
                tds = [re.sub(r'<[^>]+>', '', td).strip() for td in re.findall(r'<td[^>]*>(.*?)</td>', r, re.DOTALL)]
                if len(tds) >= len(set_headers):
                    if is_mhs:
                        mhs_scores = [int(x) if x.isdigit() else 0 for x in tds[:len(set_headers)]]
                    else:
                        opp_scores = [int(x) if x.isdigit() else 0 for x in tds[:len(set_headers)]]
            if mhs_scores and opp_scores and len(mhs_scores) == len(opp_scores):
                sets = []
                for idx, (m_s, o_s) in enumerate(zip(mhs_scores, opp_scores)):
                    sets.append({
                        "label": f"Set {idx + 1}",
                        "score": f"{m_s}-{o_s}",
                        "win": m_s > o_s
                    })
                return sets
    except Exception as e:
        print(f"    [-] Error fetching set scores: {e}")
    return None

def fetch_scores(scheduled_keys):
    print("[*] Checking for completed 2026 game scores on MaxPreps...")
    scores_by_key = {}
    total_found = 0

    for sport_label, cfg in SPORTS_CONFIG.items():
        slug = cfg["slug"]
        url = f"https://www.maxpreps.com/ma/melrose/melrose-red-hawks/{slug}/schedule/"
        try:
            html = fetch_url(url)
            data = extract_next_data(html)
            if not data:
                continue

            contests = data.get("props", {}).get("pageProps", {}).get("contests", [])
            sport_scores = 0

            for c in contests:
                teams = c[0]
                if len(teams) < 2:
                    continue

                mhs = next((t for t in teams if "melrose" in t[14].lower()), None)
                opp = next((t for t in teams if "melrose" not in t[14].lower()), None)
                if not mhs or not opp:
                    continue

                iso_date = c[11][:10] if len(c) > 11 and c[11] else ""
                key = f"{sport_label}|{iso_date}"

                # Only include scores for games present in the 2026 Varsity Schedule
                if key not in scheduled_keys:
                    continue

                mhs_res = mhs[5]
                mhs_score = mhs[6] if mhs[6] is not None else mhs[3]
                opp_score = opp[6] if opp[6] is not None else opp[3]

                if mhs_res is not None or mhs_score is not None:
                    if not mhs_res and mhs_score is not None and opp_score is not None:
                        if mhs_score > opp_score:
                            mhs_res = "W"
                        elif mhs_score < opp_score:
                            mhs_res = "L"
                        else:
                            mhs_res = "T"

                    score_entry = {
                        "sport": sport_label,
                        "date": iso_date,
                        "opponent": opp[14],
                        "mhsScore": mhs_score,
                        "oppScore": opp_score,
                        "result": mhs_res,
                        "status": "Final",
                        "isHome": mhs[4] == 1,
                        "source": "MaxPreps"
                    }
                    if sport_label == "Girls' Volleyball" and len(c) > 18 and c[18]:
                        sets = fetch_volleyball_set_scores(c[18])
                        if sets:
                            score_entry["setScores"] = sets

                    scores_by_key[key] = score_entry
                    sport_scores += 1
                    total_found += 1

            if sport_scores > 0:
                print(f"  [+] {sport_label:18}: {sport_scores} completed score(s)")
        except Exception as e:
            print(f"  [x] {sport_label}: Error fetching scores ({e})")

    print(f"[*] Total completed 2026 varsity games: {total_found}")
    return scores_by_key

def fetch_schedule_locations(scheduled_events):
    """
    Fetches game locations (isHome and venue) from MaxPreps and ArbiterLive
    for all scheduled contests to ensure game locations stay synchronized
    with official athletic schedules.
    """
    print("[*] Synchronizing game locations from MaxPreps & ArbiterLive...")
    locations = {}

    def get_home_venue(sport, current_venue=None):
        if sport == "Girls' Volleyball": return "MVMMS"
        if sport == "Football": return "Fred Green Field"
        if sport == "Golf": return "Bellevue Golf Club"
        if current_venue in ["Knoll", "Fred Green Field", "MVMMS", "Bellevue Golf Club", "Pine Banks"]:
            return current_venue
        return "Pine Banks"

    def get_away_venue(opp_str):
        name = re.sub(r'\s+(High School|Memorial|Veterans Memorial|HS|Academy).*$', '', opp_str, flags=re.IGNORECASE).strip()
        return name if name else opp_str

    # 1. Fetch from MaxPreps
    for sport_label, cfg in SPORTS_CONFIG.items():
        slug = cfg["slug"]
        url = f"https://www.maxpreps.com/ma/melrose/melrose-red-hawks/{slug}/schedule/"
        try:
            html = fetch_url(url)
            data = extract_next_data(html)
            if not data:
                continue
            contests = data.get("props", {}).get("pageProps", {}).get("contests", [])
            for c in contests:
                teams = c[0]
                if len(teams) < 2:
                    continue
                mhs = next((t for t in teams if "melrose" in t[14].lower()), None)
                opp = next((t for t in teams if "melrose" not in t[14].lower()), None)
                if not mhs or not opp:
                    continue
                iso_date = c[11][:10] if len(c) > 11 and c[11] else ""
                key = f"{sport_label}|{iso_date}"
                if key not in scheduled_events:
                    continue

                is_home = (mhs[4] == 1)
                ev = scheduled_events[key]
                opp_name = ev.get("opponent") or normalize_opponent(opp[14])
                venue = get_home_venue(sport_label, ev.get("venue")) if is_home else (ev.get("venue") if ev.get("venue") not in ["TBA", "", None] else get_away_venue(opp[14]))
                locations[key] = {
                    "sport": sport_label,
                    "date": iso_date,
                    "opponent": opp_name,
                    "isHome": is_home,
                    "venue": venue,
                    "source": "MaxPreps"
                }
        except Exception as e:
            print(f"  [x] {sport_label}: Error syncing locations from MaxPreps ({e})")

    # 2. Complement / verify with ArbiterLive
    months = {
        'Jan':'01','Feb':'02','Mar':'03','Apr':'04','May':'05','Jun':'06',
        'Jul':'07','Aug':'08','Sep':'09','Oct':'10','Nov':'11','Dec':'12'
    }
    for sport_label, team_id in ARBITER_TEAMS.items():
        url = f"https://www.arbiterlive.com/Teams/Schedule/{team_id}?activeEntityId=14381"
        try:
            html = fetch_url(url, timeout=10)
            rows = re.findall(r'<tr[^>]*>(.*?)</tr>', html, re.DOTALL)
            for r in rows:
                tds = re.findall(r'<td[^>]*>(.*?)</td>', r, re.DOTALL)
                if len(tds) < 4:
                    continue
                cleaned = [' '.join(re.sub(r'<[^>]+>', ' ', td).split()) for td in tds]
                d_match = re.search(r'\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+(\d{1,2})\b', cleaned[0])
                if not d_match:
                    continue
                iso_date = f"2026-{months[d_match.group(1)]}-{d_match.group(2).zfill(2)}"
                s_key = "Cross Country" if "Cross Country" in sport_label else sport_label
                key = f"{s_key}|{iso_date}"
                if key not in scheduled_events:
                    continue

                home_away = cleaned[1] # 'vs' or '@'
                is_home = (home_away == 'vs')
                ev = scheduled_events[key]
                opp_name = ev.get("opponent") or normalize_opponent(cleaned[2])
                venue = get_home_venue(s_key, ev.get("venue")) if is_home else (ev.get("venue") if ev.get("venue") not in ["TBA", "", None] else get_away_venue(cleaned[2]))
                locations[key] = {
                    "sport": s_key,
                    "date": iso_date,
                    "opponent": opp_name,
                    "isHome": is_home,
                    "venue": venue,
                    "source": "ArbiterLive"
                }
        except Exception:
            pass

    print(f"[*] Verified schedule locations for {len(locations)} games")
    return locations

def fetch_standings():
    print("[*] Fetching 2026 Middlesex League standings from MaxPreps...")
    standings_data = {}

    for sport_label, cfg in SPORTS_CONFIG.items():
        slug = cfg["slug"]
        team_standings_url = f"https://www.maxpreps.com/ma/melrose/melrose-red-hawks/{slug}/standings/"
        try:
            html = fetch_url(team_standings_url)
            data = extract_next_data(html)
            if not data:
                continue

            sections = data.get("props", {}).get("pageProps", {}).get("standingsData", {}).get("standingSections", [])
            if not sections:
                continue

            league_sec = sections[0]
            league_name = league_sec.get("headerName") or "Middlesex League"
            league_url = league_sec.get("fullStandingsLink")

            teams = []
            if league_url:
                l_html = fetch_url(league_url)
                tables = re.findall(r"<table[^>]*>(.*?)</table>", l_html, re.DOTALL)
                if tables:
                    rows = re.findall(r"<tr[^>]*>(.*?)</tr>", tables[0], re.DOTALL)
                    for r in rows[2:]:
                        cells = re.findall(r"<td[^>]*>(.*?)</td>", r, re.DOTALL)
                        if len(cells) >= 11:
                            rank = re.sub(r"<[^>]+>", "", cells[0]).strip()
                            name_m = re.search(r'<span class="school-name">([^<]+)</span>', cells[1])
                            sname = name_m.group(1).strip() if name_m else re.sub(r"<[^>]+>", "", cells[1]).strip()
                            conf_wl = re.sub(r"<[^>]+>", "", cells[2]).strip()
                            conf_pct = re.sub(r"<[^>]+>", "", cells[3]).strip()
                            overall_wl = re.sub(r"<[^>]+>", "", cells[6]).strip()
                            overall_pct = re.sub(r"<[^>]+>", "", cells[7]).strip()
                            streak = re.sub(r"<[^>]+>", "", cells[10]).strip()
                            mascot_m = re.search(r'<img[^>]+src="([^"]+)"', cells[1])
                            mascot = mascot_m.group(1).replace("&amp;", "&") if mascot_m else ""

                            teams.append({
                                "rank": rank,
                                "school": sname,
                                "confRecord": conf_wl,
                                "confPct": conf_pct,
                                "overallRecord": overall_wl,
                                "overallPct": overall_pct,
                                "streak": streak,
                                "mascot": mascot,
                                "isMHS": "melrose" in sname.lower()
                            })

            standings_data[sport_label] = {
                "leagueName": league_name,
                "leagueUrl": league_url,
                "lastUpdated": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "teams": teams
            }
            print(f"  [+] {sport_label:18}: {league_name} ({len(teams)} teams)")
        except Exception as e:
            print(f"  [x] {sport_label}: Error fetching standings ({e})")

    return standings_data

GIRLS_VOLLEYBALL_JERSEYS = {
    "Gen Overlan": "1",
    "Anna Burns": "2",
    "Kayla Ton": "3",
    "Leila Kiggundu": "4",
    "Sadie Smith": "6",
    "Dani DiGiorgio": "7",
    "Daniella DiGiorgio": "7",
    "Amelie Johnson": "8",
    "Adriana Santoriello": "9",
    "Alisa Dautovic": "10",
    "Maggie Shoemaker": "11",
    "Mia Sasso": "12",
    "Sabrina McArt": "13",
    "Ella Friedlaender": "14",
    "Elise Marchais": "15",
    "Lorena Contin": "16",
}

DEFAULT_CATEGORIES = {
    "Girls' Volleyball": {
        "icon": "🏐",
        "categories": [
            {"key": "gamesPlayed", "label": "Games Played", "short": "GP"},
            {"key": "setsPlayed", "label": "Sets Played", "short": "SP"},
            {"key": "kills", "label": "Kills", "short": "K"},
            {"key": "aces", "label": "Aces", "short": "ACE"},
            {"key": "digs", "label": "Digs", "short": "DIG"},
            {"key": "assists", "label": "Assists", "short": "AST"},
            {"key": "blocks", "label": "Blocks", "short": "BLK"}
        ]
    },
    "Boys' Soccer": {
        "icon": "⚽",
        "categories": [
            {"key": "gamesPlayed", "label": "Games Played", "short": "GP"},
            {"key": "goals", "label": "Goals", "short": "G"},
            {"key": "assists", "label": "Assists", "short": "A"},
            {"key": "points", "label": "Points", "short": "PTS"},
            {"key": "shots", "label": "Shots", "short": "SH"},
            {"key": "saves", "label": "Saves", "short": "SV"}
        ]
    },
    "Girls' Soccer": {
        "icon": "⚽",
        "categories": [
            {"key": "gamesPlayed", "label": "Games Played", "short": "GP"},
            {"key": "goals", "label": "Goals", "short": "G"},
            {"key": "assists", "label": "Assists", "short": "A"},
            {"key": "points", "label": "Points", "short": "PTS"},
            {"key": "shots", "label": "Shots", "short": "SH"},
            {"key": "saves", "label": "Saves", "short": "SV"}
        ]
    },
    "Football": {
        "icon": "🏈",
        "categories": [
            {"key": "gamesPlayed", "label": "Games Played", "short": "GP"},
            {"key": "passYds", "label": "Pass Yds", "short": "PASS"},
            {"key": "rushYds", "label": "Rush Yds", "short": "RUSH"},
            {"key": "recYds", "label": "Rec Yds", "short": "REC"},
            {"key": "totalTD", "label": "Total TDs", "short": "TD"},
            {"key": "tackles", "label": "Tackles", "short": "TCK"}
        ]
    },
    "Field Hockey": {
        "icon": "🏑",
        "categories": [
            {"key": "gamesPlayed", "label": "Games Played", "short": "GP"},
            {"key": "goals", "label": "Goals", "short": "G"},
            {"key": "assists", "label": "Assists", "short": "A"},
            {"key": "points", "label": "Points", "short": "PTS"},
            {"key": "shots", "label": "Shots", "short": "SH"},
            {"key": "saves", "label": "Saves", "short": "SV"}
        ]
    }
}

def fetch_sport_stats(sport_label, slug, roster):
    url = f"https://www.maxpreps.com/ma/melrose/melrose-red-hawks/{slug}/stats/"
    stats_updated = 0
    try:
        html = fetch_url(url, timeout=10)
        data = extract_next_data(html)
        if not data:
            return stats_updated

        pp = data.get("props", {}).get("pageProps", {})
        leaders = pp.get("playerStatLeadersData", {}).get("leaders", [])

        # 1. Update from Leaders if available
        leader_stat_map = {
            'K': 'kills', 'Kills': 'kills',
            'A': 'aces', 'Aces': 'aces',
            'D': 'digs', 'Digs': 'digs',
            'AST': 'assists', 'Ast': 'assists', 'Assists': 'assists',
            'Tot Blks': 'blocks', 'Blocks': 'blocks',
            'G': 'goals', 'Goals': 'goals',
            'PTS': 'points', 'Points': 'points',
            'SH': 'shots', 'Shots': 'shots',
            'SV': 'saves', 'Saves': 'saves',
            'PASS': 'passYds', 'Passing': 'passYds',
            'RUSH': 'rushYds', 'Rushing': 'rushYds',
            'REC': 'recYds', 'Receiving': 'recYds',
            'TD': 'totalTD',
            'TCK': 'tackles', 'Tackles': 'tackles'
        }

        for l in leaders:
            aid = l.get("athleteId")
            st = l.get("stat", {})
            header = st.get("header", "")
            dname = st.get("displayName", "")
            val = st.get("value", "0")
            cat_key = leader_stat_map.get(header) or leader_stat_map.get(dname)
            if cat_key and val and val.replace('.', '', 1).isdigit():
                num_val = int(float(val))
                p = next((x for x in roster if x.get("id") == aid), None)
                if p:
                    if "stats" not in p or not isinstance(p["stats"], dict):
                        p["stats"] = {}
                    p["stats"][cat_key] = num_val
                    stats_updated += 1

        # 2. Fetch full season team stats tables from Print URL
        shared_links = pp.get("sharedStatsLinks", [])
        print_url = next((s.get("canonicalUrl") for s in shared_links if s.get("displayText") == "Print"), None)
        if print_url:
            p_html = fetch_url(print_url, timeout=10)
            tables = re.findall(r'<table[^>]*>(.*?)</table>', p_html, re.DOTALL)

            def find_player(name_str):
                m = re.search(r'([A-Z])\.\s+([A-Za-z\'-]+)', name_str)
                if m:
                    init, last = m.group(1).lower(), m.group(2).lower()
                    return next((p for p in roster if p.get('lastName', '').lower() == last and p.get('firstName', '').lower().startswith(init)), None)
                clean_name = re.sub(r'\s*\([^)]*\)', '', name_str).strip().lower()
                return next((p for p in roster if p.get('fullName', '').lower() == clean_name), None)

            # Map column headers to categories
            col_map = {
                'SP': 'setsPlayed',
                'GP': 'gamesPlayed',
                'Games': 'gamesPlayed',
                'K': 'kills',
                'A': 'aces',
                'D': 'digs',
                'Ast': 'assists',
                'Tot Blks': 'blocks', 'BS': 'blocks',
                'G': 'goals', 'Goals': 'goals',
                'Pts': 'points', 'PTS': 'points',
                'Sh': 'shots', 'Shots': 'shots',
                'Svs': 'saves', 'Saves': 'saves',
                'Pass Yds': 'passYds',
                'Rush Yds': 'rushYds',
                'Rec Yds': 'recYds',
                'TD': 'totalTD',
                'Tckl': 'tackles'
            }

            for t in tables:
                ths = [re.sub(r'<[^>]+>', '', th).strip() for th in re.findall(r'<th[^>]*>(.*?)</th>', t[:1500], re.DOTALL) if 'sort-column' in th]
                tbody = re.search(r'<tbody>(.*?)</tbody>', t, re.DOTALL)
                if not tbody:
                    continue
                rows = re.findall(r'<tr[^>]*>(.*?)</tr>', tbody.group(1), re.DOTALL)
                for r in rows:
                    name_m = re.search(r'<th[^>]*>(.*?)</th>', r, re.DOTALL)
                    if not name_m:
                        continue
                    name = re.sub(r'<[^>]+>', '', name_m.group(1)).strip()
                    p = find_player(name)
                    if not p:
                        continue
                    if "stats" not in p or not isinstance(p["stats"], dict):
                        p["stats"] = {}
                    tds = [re.sub(r'<[^>]+>', '', td).strip() for td in re.findall(r'<td[^>]*>(.*?)</td>', r, re.DOTALL)]
                    for col_header, td_val in zip(ths[1:], tds):
                        if col_header in col_map and td_val.isdigit():
                            p["stats"][col_map[col_header]] = int(td_val)
                            stats_updated += 1
    except Exception as e:
        print(f"    [-] Error fetching stats for {sport_label}: {e}")

    return stats_updated

def fetch_maxpreps_rosters():
    print("[*] Checking for official team rosters & player stats on MaxPreps...")
    existing_players = {}
    if os.path.exists("players.json"):
        try:
            with open("players.json", "r", encoding="utf-8") as f:
                existing_players = json.load(f).get("sports", {})
        except Exception:
            pass

    for sport_label, cfg in SPORTS_CONFIG.items():
        slug = cfg["slug"]
        defaults = DEFAULT_CATEGORIES.get(sport_label, {"icon": "🏅", "categories": []})

        if sport_label not in existing_players:
            existing_players[sport_label] = {
                "sport": sport_label,
                "icon": defaults["icon"],
                "categories": defaults["categories"],
                "roster": []
            }
        else:
            if "categories" not in existing_players[sport_label] or not existing_players[sport_label]["categories"]:
                existing_players[sport_label]["icon"] = defaults["icon"]
                existing_players[sport_label]["categories"] = defaults["categories"]

        url = f"https://www.maxpreps.com/ma/melrose/melrose-red-hawks/{slug}/roster/"
        updated_roster = []
        try:
            html = fetch_url(url, timeout=10)
            data = extract_next_data(html)
            if data:
                athletes = data.get("props", {}).get("pageProps", {}).get("athleteData", [])
                current_sport_data = existing_players.get(sport_label, {})
                current_roster_map = {p["id"]: p for p in current_sport_data.get("roster", []) if p.get("id")}

                for a in athletes:
                    aid = a[4] if len(a) > 4 else ""
                    fname = (a[5] if len(a) > 5 and a[5] else "").strip()
                    lname = (a[6] if len(a) > 6 and a[6] else "").strip()
                    # MaxPreps shifts trailing tuple indices (e.g. a[31..37]); derive fullName from a[5]/a[6]
                    # and match profileUrl/year by value shape rather than fixed trailing offsets.
                    fullname = f"{fname} {lname}".strip()

                    jersey = ""
                    if sport_label == "Girls' Volleyball":
                        jersey = GIRLS_VOLLEYBALL_JERSEYS.get(fullname, "")
                    if not jersey:
                        existing_p = current_roster_map.get(aid, {})
                        jersey = existing_p.get("jersey", "")

                    pos = a[12] if len(a) > 12 and a[12] else ""
                    yr = next((x for x in a[35:] if isinstance(x, str) and x in ("Fr.", "So.", "Jr.", "Sr.")), "")
                    if not yr and len(a) > 7 and a[7] in (9, 10, 11, 12):
                        yr = {9: "Fr.", 10: "So.", 11: "Jr.", 12: "Sr."}[a[7]]
                    purl = next((x for x in a[30:] if isinstance(x, str) and x.startswith("http")), "")

                    existing_p = current_roster_map.get(aid, {})
                    stats = existing_p.get("stats", {})

                    updated_roster.append({
                        "id": aid,
                        "firstName": fname,
                        "lastName": lname,
                        "fullName": fullname,
                        "jersey": str(jersey) if jersey else "",
                        "position": pos,
                        "year": yr,
                        "profileUrl": purl,
                        "stats": stats
                    })
        except Exception as e:
            print(f"  [-] {sport_label:18}: Roster error ({e})")

        if len(updated_roster) > 0:
            try:
                updated_roster.sort(key=lambda x: int(x["jersey"]) if x.get("jersey") and str(x["jersey"]).isdigit() else 999)
            except Exception:
                pass
            existing_players[sport_label]["roster"] = updated_roster
            print(f"  [+] {sport_label:18}: {len(updated_roster)} athletes synced from MaxPreps")
        else:
            current_count = len(existing_players[sport_label].get("roster", []))
            if current_count > 0:
                print(f"  [+] {sport_label:18}: {current_count} athletes preserved from existing roster")

        # Now fetch and sync player stats for this sport
        target_roster = existing_players[sport_label].get("roster", [])
        if target_roster:
            stats_count = fetch_sport_stats(sport_label, slug, target_roster)
            if stats_count > 0:
                print(f"      [✓] {stats_count} individual stats updated for {sport_label}")

    return existing_players

def main():
    script_dir = os.path.dirname(os.path.abspath(__file__))
    os.chdir(script_dir)

    print("=" * 60)
    print(f"MHS 2026 Sports Data Sync - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 60)

    scheduled_events = load_scheduled_events()
    scheduled_keys = set(scheduled_events.keys())
    print(f"[*] Loaded {len(scheduled_keys)} official 2026 varsity games")

    # Fetch from ArbiterLive (MIAA official hub - covers Golf, Cross Country, Swimming, and all varsity sports)
    arbiter_scores = fetch_arbiter_scores(scheduled_events)

    # Fetch from MaxPreps (Football, Volleyball, Soccer, Field Hockey)
    maxpreps_scores = fetch_scores(scheduled_keys)

    existing_scores = {}
    if os.path.exists("scores.json"):
        try:
            with open("scores.json", "r", encoding="utf-8") as f:
                existing_data = json.load(f)
                existing_scores = existing_data.get("scores", {})
        except Exception:
            pass

    # Merge: existing manual scores, updated by ArbiterLive and MaxPreps
    existing_scores.update(arbiter_scores)
    existing_scores.update(maxpreps_scores)
    scores_payload = {
        "lastUpdated": datetime.now().isoformat(),
        "scores": existing_scores
    }
    with open("scores.json", "w", encoding="utf-8") as f:
        json.dump(scores_payload, f, indent=2)
    print(f"[✓] Saved scores.json ({len(existing_scores)} completed varsity scores)")

    standings = fetch_standings()
    standings_payload = {
        "lastUpdated": datetime.now().isoformat(),
        "standings": standings
    }
    with open("standings.json", "w", encoding="utf-8") as f:
        json.dump(standings_payload, f, indent=2)
    print(f"[✓] Saved standings.json ({len(standings)} sports standings)")

    players_data = fetch_maxpreps_rosters()
    players_payload = {
        "lastUpdated": datetime.now().isoformat(),
        "sports": players_data
    }
    with open("players.json", "w", encoding="utf-8") as f:
        json.dump(players_payload, f, indent=2)
    print(f"[✓] Saved players.json ({len(players_data)} sports rosters synced)")

    schedule_locations = fetch_schedule_locations(scheduled_events)
    schedule_payload = {
        "lastUpdated": datetime.now().isoformat(),
        "schedule": schedule_locations
    }
    with open("schedule.json", "w", encoding="utf-8") as f:
        json.dump(schedule_payload, f, indent=2)
    print(f"[✓] Saved schedule.json ({len(schedule_locations)} verified game locations)")

    # Refresh active-season Girls' Volleyball performance stats (2023-2026+)
    vb_script = os.path.join(script_dir, "volleyball_sync.py")
    if os.path.exists(vb_script):
        try:
            import subprocess
            subprocess.run([sys.executable, vb_script, "--active-only"], check=True)
        except Exception as e:
            print(f"[-] Warning: volleyball_sync.py failed: {e}")

    build_script = os.path.join(script_dir, "build_index.py")
    if os.path.exists(build_script):
        try:
            import subprocess
            subprocess.run([sys.executable, build_script], check=True)
            print("[✓] Synchronized index.html")
        except Exception as e:
            print(f"[-] Warning: build_index.py sync failed: {e}")

    print("=" * 60)
    print("Sync complete!")

if __name__ == "__main__":
    main()
