#!/usr/bin/env python3
"""
MHS Girls' Volleyball Multi-Season Performance Scraper (MaxPreps)
Fetches varsity rosters and full Print stat tables (Attacking, Serving,
Blocking, Digging, Setting, Serve Receive) across seasons (2023-2026+)
and writes canonical data to volleyball_stats.json.
"""
import json
import os
import re
from datetime import datetime
from urllib.parse import parse_qs, urlparse

from update_data import (
    GIRLS_VOLLEYBALL_JERSEYS,
    extract_next_data,
    fetch_url,
)

SCHOOL_BASE = "https://www.maxpreps.com/ma/melrose/melrose-red-hawks/volleyball"
MELROSE_SCHOOL_ID = "59f88996-4098-48a1-84b5-eee8e5e833b9"

# Season keys map calendar fall year -> MaxPreps season slug (None = current live URL)
# MaxPreps Melrose Girls' Volleyball digital archive starts in Fall 2009 (09-10)
VOLLEYBALL_SEASONS = [
    ("2009", "09-10", "Fall 2009"),
    ("2010", "10-11", "Fall 2010"),
    ("2011", "11-12", "Fall 2011"),
    ("2012", "12-13", "Fall 2012"),
    ("2013", "13-14", "Fall 2013"),
    ("2014", "14-15", "Fall 2014"),
    ("2015", "15-16", "Fall 2015"),
    ("2016", "16-17", "Fall 2016"),
    ("2017", "17-18", "Fall 2017"),
    ("2018", "18-19", "Fall 2018"),
    ("2019", "19-20", "Fall 2019"),
    ("2020", "20-21", "Fall 2020"),
    ("2021", "21-22", "Fall 2021"),
    ("2022", "22-23", "Fall 2022"),
    ("2023", "23-24", "Fall 2023"),
    ("2024", "24-25", "Fall 2024"),
    ("2025", "25-26", "Fall 2025"),
    ("2026", None, "Fall 2026"),
]

ACTIVE_SEASON = "2026"

# Head coach tenures by calendar fall year (start_year, end_year_or_None, coach_name).
# When a coaching transition happens, close the prior tuple's end_year and append the new coach.
COACH_TENURES = [
    (2000, None, "Scott Celli"),
]


def get_head_coach(season_key):
    try:
        yr = int(season_key)
    except (TypeError, ValueError):
        return ""
    for start_yr, end_yr, name in COACH_TENURES:
        if yr >= start_yr and (end_yr is None or yr <= end_yr):
            return name
    return ""

# Normalize MaxPreps name variations across seasons so career arcs unify cleanly
PLAYER_NAME_ALIASES = {
    "danielladigiorgio": "danidigiorgio",
    "ggalbuja": "genevievealbuja",
}

YEAR_MAP = {
    9: "Fr.",
    10: "So.",
    11: "Jr.",
    12: "Sr.",
    "Fr": "Fr.",
    "So": "So.",
    "Jr": "Jr.",
    "Sr": "Sr.",
    "Fr.": "Fr.",
    "So.": "So.",
    "Jr.": "Jr.",
    "Sr.": "Sr.",
}


def parse_num(val, as_float=False):
    s = (val or "").strip().replace(",", "")
    if not s or s in ("-", "--", "N/A"):
        return None
    try:
        return round(float(s), 2) if as_float else int(round(float(s)))
    except ValueError:
        return None


def extract_career_key(profile_url, full_name):
    # MaxPreps sometimes creates duplicate careerids for the same athlete across seasons
    # (e.g., Anna Burns in 2024 vs 2023/2025/2026). Key by normalized canonical name.
    norm = re.sub(r"[^a-z]", "", (full_name or "").lower())
    norm = PLAYER_NAME_ALIASES.get(norm, norm)
    if norm:
        return f"name:{norm}"
    if profile_url:
        try:
            qs = parse_qs(urlparse(profile_url).query)
            cid = qs.get("careerid", [""])[0].strip().lower()
            if cid:
                return f"cid:{cid}"
        except Exception:
            pass
    return "name:unknown"


def fetch_season_rankings(slug):
    url = f"{SCHOOL_BASE}/{slug}/rankings/" if slug else f"{SCHOOL_BASE}/rankings/"
    out = {"stateRank": None, "divisionRank": None, "divisionName": ""}
    try:
        html = fetch_url(url, timeout=12)
        data = extract_next_data(html)
        if not data:
            return out
        rd = data.get("props", {}).get("pageProps", {}).get("rankingsData", {})
        for ctx in rd.get("contexts", []):
            cname = ctx.get("contextName", "")
            for entry in ctx.get("entries", []):
                if entry.get("schoolId") == MELROSE_SCHOOL_ID:
                    if cname == "Massachusetts":
                        out["stateRank"] = entry.get("rank")
                    elif "Division" in cname:
                        out["divisionRank"] = entry.get("rank")
                        m = re.search(r"(Division\s+\d+)", cname)
                        out["divisionName"] = m.group(1) if m else cname
    except Exception:
        pass
    return out


def derive_postseason_summary(season_key, bracket, games):
    if season_key == "2020":
        return {
            "label": "No State Tournament (COVID-19)",
            "shortLabel": "No Tournament",
            "tier": "none",
            "record": "",
            "bracket": bracket or "Division 2",
            "games": [],
        }
    if not games:
        return None

    wins = sum(1 for g in games if g["result"] == "W")
    losses = sum(1 for g in games if g["result"] == "L")
    div_short = re.sub(r"Division\s+", "Div. ", bracket or "Division 2")
    yr_num = int(season_key) if season_key.isdigit() else 2026

    if wins > 0 and losses == 0:
        label = f"MIAA {div_short} State Champions"
        short_label = "🏆 State Champs"
        tier = "champion"
    elif yr_num >= 2021:
        if wins >= 4:
            label, short_label, tier = f"MIAA {div_short} State Finalist", "🥈 State Finalist", "finalist"
        elif wins == 3:
            label, short_label, tier = f"MIAA {div_short} State Semifinalist", "Semifinalist", "deep"
        elif wins == 2:
            label, short_label, tier = f"MIAA {div_short} Quarterfinalist", "Quarterfinalist", "deep"
        elif wins == 1:
            label, short_label, tier = f"MIAA {div_short} Round of 16", "Round of 16", "playoff"
        else:
            label, short_label, tier = f"MIAA {div_short} Round of 32", "Round of 32", "playoff"
    else:
        if wins >= 5:
            label, short_label, tier = f"MIAA {div_short} State Finalist", "🥈 State Finalist", "finalist"
        elif wins >= 3:
            label, short_label, tier = f"MIAA {div_short} North Finalist", "Sectional Finalist", "deep"
        else:
            label, short_label, tier = f"MIAA {div_short} Playoffs", f"Playoffs ({wins}-{losses})", "playoff"

    return {
        "label": label,
        "shortLabel": short_label,
        "tier": tier,
        "record": f"{wins}-{losses}",
        "bracket": bracket or "Division 2",
        "games": games,
    }


def fetch_season_schedule_meta(season_key, slug):
    url = f"{SCHOOL_BASE}/{slug}/schedule/" if slug else f"{SCHOOL_BASE}/schedule/"
    record = ""
    postseason = None
    try:
        html = fetch_url(url, timeout=12)
        data = extract_next_data(html)
        if not data:
            return record, postseason
        pp = data.get("props", {}).get("pageProps", {})

        t_by_cid = {}
        bracket = ""
        for t in pp.get("tournaments", []):
            if t.get("isTournamentPlayOff"):
                t_by_cid[t.get("contestId")] = t
                if not bracket and t.get("bracketName"):
                    bracket = t.get("bracketName")

        wins = losses = 0
        playoff_games = []
        for c in pp.get("contests", []):
            cid = c[1] if isinstance(c, list) and len(c) > 1 else ""
            teams = c[0] if isinstance(c, list) and len(c) > 0 and isinstance(c[0], list) else []
            mhs = next((t for t in teams if isinstance(t, list) and len(t) > 14 and "melrose" in str(t[14]).lower()), None)
            opp = next((t for t in teams if isinstance(t, list) and len(t) > 14 and "melrose" not in str(t[14]).lower()), None)
            if not mhs or not opp:
                continue
            res = mhs[5] if len(mhs) > 5 else None
            m_sc = mhs[6] if len(mhs) > 6 and mhs[6] is not None else (mhs[3] if len(mhs) > 3 else None)
            o_sc = opp[6] if len(opp) > 6 and opp[6] is not None else (opp[3] if len(opp) > 3 else None)
            if not res and m_sc is not None and o_sc is not None:
                res = "W" if m_sc > o_sc else ("L" if m_sc < o_sc else "T")
            if res == "W":
                wins += 1
            elif res == "L":
                losses += 1
            if cid in t_by_cid and res in ("W", "L"):
                playoff_games.append({
                    "result": res,
                    "opponent": opp[14],
                    "score": f"{m_sc}-{o_sc}" if m_sc is not None and o_sc is not None else "",
                })
        if wins + losses > 0:
            record = f"{wins}-{losses}"
        postseason = derive_postseason_summary(season_key, bracket, playoff_games)
    except Exception:
        pass
    return record, postseason


def fetch_season_roster(slug):
    url = f"{SCHOOL_BASE}/{slug}/roster/" if slug else f"{SCHOOL_BASE}/roster/"
    roster = []
    try:
        html = fetch_url(url, timeout=12)
        data = extract_next_data(html)
        if not data:
            return roster
        athletes = data.get("props", {}).get("pageProps", {}).get("athleteData", [])
        for a in athletes:
            aid = a[4] if len(a) > 4 and a[4] else ""
            fname = (a[5] if len(a) > 5 and a[5] else "").strip()
            lname = (a[6] if len(a) > 6 and a[6] else "").strip()
            fullname = f"{fname} {lname}".strip()
            if not fullname:
                continue

            # MaxPreps shifts trailing tuple indices; match jersey/year/profileUrl defensively.
            jersey = ""
            if len(a) > 8 and a[8] is not None and str(a[8]).strip().isdigit():
                jersey = str(a[8]).strip()
            if not jersey:
                jersey = GIRLS_VOLLEYBALL_JERSEYS.get(fullname, "")

            pos = (a[12] if len(a) > 12 and isinstance(a[12], str) else "").strip()
            yr = next((x for x in a[35:] if isinstance(x, str) and x in ("Fr.", "So.", "Jr.", "Sr.")), "")
            if not yr and len(a) > 7 and a[7] in YEAR_MAP:
                yr = YEAR_MAP[a[7]]
            purl = next((x for x in a[30:] if isinstance(x, str) and x.startswith("http")), "")

            roster.append({
                "id": aid,
                "careerKey": extract_career_key(purl, fullname),
                "firstName": fname,
                "lastName": lname,
                "fullName": fullname,
                "jersey": jersey,
                "position": pos,
                "year": yr,
                "profileUrl": purl,
                "stats": {},
            })
    except Exception as e:
        print(f"  [-] Roster fetch error ({slug or 'live'}): {e}")
    return roster


def match_roster_player(name_str, roster):
    m = re.search(r"([A-Z])\.\s+([A-Za-z'\-\s]+?)(?:\s*\((Fr|So|Jr|Sr)\.?\))?$", name_str.strip())
    if m:
        init = m.group(1).lower()
        last = m.group(2).strip().lower()
        yr_tag = YEAR_MAP.get(m.group(3), "") if m.group(3) else ""
        candidates = [
            p for p in roster
            if p.get("lastName", "").lower() == last and p.get("firstName", "").lower().startswith(init)
        ]
        if len(candidates) == 1:
            return candidates[0]
        if len(candidates) > 1 and yr_tag:
            for c in candidates:
                if c.get("year") == yr_tag:
                    return c
            return candidates[0]

    clean_name = re.sub(r"\s*\([^)]*\)", "", name_str).strip().lower()
    for p in roster:
        if p.get("fullName", "").lower() == clean_name:
            return p
    return None


def fetch_season_print_stats(slug, roster):
    stats_url = f"{SCHOOL_BASE}/{slug}/stats/" if slug else f"{SCHOOL_BASE}/stats/"
    try:
        html = fetch_url(stats_url, timeout=12)
        data = extract_next_data(html)
        if not data:
            return 0
        pp = data.get("props", {}).get("pageProps", {})
        shared = pp.get("sharedStatsLinks", [])
        print_url = next((s.get("canonicalUrl") for s in shared if s.get("displayText") == "Print"), None)
        if not print_url:
            return 0

        p_html = fetch_url(print_url, timeout=12)
        tables = re.findall(r"<table[^>]*>(.*?)</table>", p_html, re.DOTALL)

        col_specs = {
            "SP": ("sp", False),
            "K": ("kills", False),
            "K/S": ("kPerS", True),
            "A": ("aces", False),
            "SA": ("sa", False),
            "SE": ("se", False),
            "Serv %": ("servPct", True),
            "PTS": ("pts", False),
            "Tot Blks": ("blocks", False),
            "D": ("digs", False),
            "D/S": ("dPerS", True),
            "D/M": ("dPerM", True),
            "Ast": ("assists", False),
            "Ast/S": ("astPerS", True),
            "R": ("receptions", False),
            "R/S": ("rPerS", True),
            "R/M": ("rPerM", True),
        }

        updated = 0
        for t in tables:
            ths = [
                re.sub(r"<[^>]+>", "", th).strip()
                for th in re.findall(r"<th[^>]*>(.*?)</th>", t[:2000], re.DOTALL)
                if "sort-column" in th
            ]
            tbody = re.search(r"<tbody>(.*?)</tbody>", t, re.DOTALL)
            if not tbody or len(ths) < 2:
                continue
            rows = re.findall(r"<tr[^>]*>(.*?)</tr>", tbody.group(1), re.DOTALL)
            for r in rows:
                nm = re.search(r"<th[^>]*>(.*?)</th>", r, re.DOTALL)
                if not nm:
                    continue
                raw_name = re.sub(r"<[^>]+>", "", nm.group(1)).strip()
                if not raw_name or raw_name.lower().startswith("team total"):
                    continue
                player = match_roster_player(raw_name, roster)
                if not player:
                    # Preserve stat-only players if absent from roster page
                    clean = re.sub(r"\s*\([^)]*\)", "", raw_name).strip()
                    yr_m = re.search(r"\((Fr|So|Jr|Sr)\.?\)", raw_name)
                    parts = clean.split()
                    player = {
                        "id": "",
                        "careerKey": extract_career_key("", clean),
                        "firstName": parts[0] if parts else clean,
                        "lastName": " ".join(parts[1:]) if len(parts) > 1 else "",
                        "fullName": clean,
                        "jersey": "",
                        "position": "",
                        "year": YEAR_MAP.get(yr_m.group(1), "") if yr_m else "",
                        "profileUrl": "",
                        "stats": {},
                    }
                    roster.append(player)

                tds = [
                    re.sub(r"<[^>]+>", "", td).strip()
                    for td in re.findall(r"<td[^>]*>(.*?)</td>", r, re.DOTALL)
                ]
                for col_header, td_val in zip(ths[1:], tds):
                    spec = col_specs.get(col_header)
                    if not spec:
                        continue
                    key, is_float = spec
                    num = parse_num(td_val, as_float=is_float)
                    if num is not None:
                        player["stats"][key] = num
                        updated += 1
        return updated
    except Exception as e:
        print(f"  [-] Print stats fetch error ({slug or 'live'}): {e}")
        return 0


def compute_team_totals(roster):
    sp_max = max((p["stats"].get("sp", 0) for p in roster), default=0)
    kills = sum(p["stats"].get("kills", 0) for p in roster)
    sa = sum(p["stats"].get("sa", 0) for p in roster)
    se = sum(p["stats"].get("se", 0) for p in roster)
    pts = sum(p["stats"].get("pts", 0) for p in roster)
    digs = sum(p["stats"].get("digs", 0) for p in roster)
    assists = sum(p["stats"].get("assists", 0) for p in roster)
    receptions = sum(p["stats"].get("receptions", 0) for p in roster)
    serv_pct = round(((sa - se) / sa) * 100, 1) if sa > 0 else 0.0
    return {
        "setsPlayed": sp_max,
        "kills": kills,
        "kPerS": round(kills / sp_max, 2) if sp_max > 0 else 0.0,
        "sa": sa,
        "se": se,
        "servPct": serv_pct,
        "pts": pts,
        "digs": digs,
        "dPerS": round(digs / sp_max, 2) if sp_max > 0 else 0.0,
        "assists": assists,
        "astPerS": round(assists / sp_max, 2) if sp_max > 0 else 0.0,
        "receptions": receptions,
        "rPerS": round(receptions / sp_max, 2) if sp_max > 0 else 0.0,
        "rosterCount": len(roster),
    }


def build_careers(seasons_dict, seasons_order):
    careers = {}
    for skey in seasons_order:
        sdata = seasons_dict.get(skey, {})
        for p in sdata.get("players", []):
            ck = p.get("careerKey") or extract_career_key(p.get("profileUrl", ""), p.get("fullName", ""))
            if ck not in careers:
                careers[ck] = {
                    "careerKey": ck,
                    "fullName": p.get("fullName", ""),
                    "firstName": p.get("firstName", ""),
                    "lastName": p.get("lastName", ""),
                    "jersey": p.get("jersey", ""),
                    "position": p.get("position", ""),
                    "profileUrl": p.get("profileUrl", ""),
                    "latestSeason": skey,
                    "latestYear": p.get("year", ""),
                    "seasonsPlayed": [],
                    "bySeason": {},
                }
            c = careers[ck]
            # Always keep latest season metadata
            if p.get("fullName") and len(p["fullName"]) >= len(c["fullName"]):
                c["fullName"] = p["fullName"]
                c["firstName"] = p.get("firstName", c["firstName"])
                c["lastName"] = p.get("lastName", c["lastName"])
            if p.get("jersey"):
                c["jersey"] = p["jersey"]
            if p.get("position"):
                c["position"] = p["position"]
            if p.get("profileUrl"):
                c["profileUrl"] = p["profileUrl"]
            c["latestSeason"] = skey
            if p.get("year"):
                c["latestYear"] = p["year"]
            if skey not in c["seasonsPlayed"]:
                c["seasonsPlayed"].append(skey)

            st = dict(p.get("stats", {}))
            st["year"] = p.get("year", "")
            st["jersey"] = p.get("jersey", "")
            st["position"] = p.get("position", "")
            c["bySeason"][skey] = st

    # Aggregate career totals & status
    for c in careers.values():
        sp = sum(s.get("sp", 0) for s in c["bySeason"].values())
        kills = sum(s.get("kills", 0) for s in c["bySeason"].values())
        sa = sum(s.get("sa", 0) for s in c["bySeason"].values())
        se = sum(s.get("se", 0) for s in c["bySeason"].values())
        pts = sum(s.get("pts", 0) for s in c["bySeason"].values())
        digs = sum(s.get("digs", 0) for s in c["bySeason"].values())
        assists = sum(s.get("assists", 0) for s in c["bySeason"].values())
        receptions = sum(s.get("receptions", 0) for s in c["bySeason"].values())

        c["totals"] = {
            "sp": sp,
            "kills": kills,
            "kPerS": round(kills / sp, 2) if sp > 0 else 0.0,
            "sa": sa,
            "se": se,
            "servPct": round(((sa - se) / sa) * 100, 1) if sa > 0 else None,
            "pts": pts,
            "digs": digs,
            "dPerS": round(digs / sp, 2) if sp > 0 else 0.0,
            "assists": assists,
            "astPerS": round(assists / sp, 2) if sp > 0 else 0.0,
            "receptions": receptions,
            "rPerS": round(receptions / sp, 2) if sp > 0 else 0.0,
        }
        if c["latestSeason"] == ACTIVE_SEASON and c["latestYear"] != "Sr.":
            c["status"] = "returning"
        else:
            c["status"] = "graduated"

    return careers


def load_local_record_fallback(season_key):
    path = os.path.join("seasons", f"{season_key}.json")
    if not os.path.exists(path):
        return ""
    try:
        with open(path, "r", encoding="utf-8") as f:
            d = json.load(f)
        standings = d.get("standings", {}).get("Girls' Volleyball", {})
        for row in standings.get("standings", []):
            if "melrose" in row.get("team", "").lower():
                return row.get("overall", "")
    except Exception:
        pass
    return ""


def sync_volleyball_stats(active_only=False):
    out_file = "volleyball_stats.json"
    existing = {}
    if os.path.exists(out_file):
        try:
            with open(out_file, "r", encoding="utf-8") as f:
                existing = json.load(f)
        except Exception:
            existing = {}

    seasons_dict = existing.get("seasons", {})
    seasons_order = [s[0] for s in VOLLEYBALL_SEASONS]

    for season_key, slug, label in VOLLEYBALL_SEASONS:
        if active_only and season_key != ACTIVE_SEASON and season_key in seasons_dict:
            continue

        print(f"[*] Syncing Girls' Volleyball {label} ({slug or 'live'}) from MaxPreps...")
        roster = fetch_season_roster(slug)
        if not roster and season_key in seasons_dict:
            print(f"  [-] Preserving existing {label} snapshot")
            continue

        updated = fetch_season_print_stats(slug, roster)
        record, postseason = fetch_season_schedule_meta(season_key, slug)
        record = record or load_local_record_fallback(season_key)
        rankings = fetch_season_rankings(slug)

        roster.sort(
            key=lambda p: (
                int(p["jersey"]) if p.get("jersey") and str(p["jersey"]).isdigit() else 999,
                p.get("lastName", ""),
            )
        )

        # Compute per-season stat totals
        totals = compute_team_totals(roster)
        seasons_dict[season_key] = {
            "season": season_key,
            "slug": slug or "26-27",
            "label": label,
            "headCoach": get_head_coach(season_key),
            "record": record,
            "rankings": rankings,
            "postseason": postseason,
            "teamTotals": totals,
            "players": roster,
        }
        rk_str = f"MA#{rankings['stateRank']}" if rankings.get("stateRank") else "N/A"
        po_str = postseason["label"] if postseason else "—"
        print(f"  [✓] {label}: {len(roster)} players, {updated} stats, record={record or 'N/A'}, {rk_str}, {po_str}")

    careers = build_careers(seasons_dict, seasons_order)

    payload = {
        "lastUpdated": datetime.now().isoformat(),
        "activeSeason": ACTIVE_SEASON,
        "seasonsOrder": seasons_order,
        "seasons": seasons_dict,
        "careers": careers,
    }

    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
    print(f"[✓] Saved {out_file} ({len(seasons_dict)} seasons, {len(careers)} unique athletes)")
    return payload


if __name__ == "__main__":
    import sys
    active_only = "--active-only" in sys.argv
    sync_volleyball_stats(active_only=active_only)
