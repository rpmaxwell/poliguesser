"""
Seed territory_dm from Natural Earth shapefile data + curated overrides.

One row per (territory, region) combination — e.g. France gets a row for
'europe' AND a row for 'world' because it appears in both SVGs.

Usage:
    uv run python db/seed_territories.py
"""

import asyncio
import json
import os
import re
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

import aiosqlite

# ── Paths ────────────────────────────────────────────────────────────────────

CACHE_DIR = Path("/tmp/poliguesser_ne_cache")
SHP = CACHE_DIR / "ne_50m_admin_0_countries.shp"
NE_URL = "https://naciscdn.org/naturalearth/50m/cultural/ne_50m_admin_0_countries.zip"

MAPS_DIR = Path(__file__).parent.parent / "static" / "maps"

_default_db = Path(__file__).parent / "poliguesser.db"
DB_PATH = Path(os.environ.get("DB_PATH", str(_default_db)))
SCHEMA_PATH = Path(__file__).parent / "schema.sql"

REGIONS = ["world", "europe", "asia", "north_america"]

# ── Name overrides ────────────────────────────────────────────────────────────
# Keys are ADM0_A3 codes. Values replace NAME_EN when NAME_EN is wrong/verbose.

NAME_OVERRIDES: dict[str, str] = {
    "USA": "United States",
    "COD": "Democratic Republic of the Congo",
    "COG": "Republic of the Congo",
    "SAH": "Western Sahara",
    "SDS": "South Sudan",
    "CYN": "Northern Cyprus",
    "KAS": "Siachen Glacier",
    "PSX": "Palestine",
    "SOL": "Somaliland",
    "GMB": "Gambia",
    "BHS": "Bahamas",
    "PRK": "North Korea",
    "KOR": "South Korea",
    "TLS": "Timor-Leste",
    "VAT": "Vatican City",
    "MKD": "North Macedonia",
    "SWZ": "Eswatini",
    "CZE": "Czechia",
    "CIV": "Ivory Coast",
    "GNQ": "Equatorial Guinea",
    "CAF": "Central African Republic",
    "BIH": "Bosnia and Herzegovina",
    "FLK": "Falkland Islands",
    "CPV": "Cape Verde",
    "STP": "São Tomé and Príncipe",
    "DOM": "Dominican Republic",
    "ATG": "Antigua and Barbuda",
    "VCT": "Saint Vincent and the Grenadines",
    "KNA": "Saint Kitts and Nevis",
    "FSM": "Micronesia",
    "MHL": "Marshall Islands",
    "SLB": "Solomon Islands",
    "COK": "Cook Islands",
    "TWN": "Taiwan",
    "CHN": "China",
}

# ── Alternate names ───────────────────────────────────────────────────────────
# Curated per-territory aliases accepted alongside the canonical name.
# Each entry is one name per line with a comment indicating its type:
#   endonym   — name in the country's own language
#   formal    — full official name
#   historical — former name
#   regional  — name used in a specific region/language
#   article   — same name with a definite article

ALTERNATE_NAMES: dict[str, list[str]] = {

    # ── Americas ──────────────────────────────────────────────────────────────
    "USA": [
        "United States of America",
        "America",
        "Murica"
    ],
    "MEX": [
        "México",                  
    ],
    "BRA": [
        "Brasil",                    
    ],
    "GMB": [
        "The Gambia",                
    ],
    "BHS": [
        "The Bahamas",               
    ],
    "DOM": [
        "The DR"
    ],
    "ATG": [
        # no common alternates yet
    ],
    "VCT": [
        # no common alternates yet
    ],
    "KNA": [
        "St Kitts and Nevis",
        "St. Kitts and Nevis",
        "St. Kitts & Nevis",
        "St Kitts & Nevis"
    ],

    # ── Europe ────────────────────────────────────────────────────────────────
    "GBR": [
        "Great Britain",
        "Britain"
    ],
    "DEU": [
        "Deutschland",
    ],
    "FRA": [
        "République française",
    ],
    "ESP": [
        "España",
    ],
    "ITA": [
        "Italia",
        "The soft, white underbelly of Europe"
    ],
    "NLD": [
        "Nederland",                 # endonym
        "Holland",                   # regional (historical province, common misnomer)
    ],
    "POL": [
        "Polska",                    # endonym
    ],
    "SWE": [
        "Sverige",                   # endonym
    ],
    "DNK": [
        "Danmark",                   # endonym
    ],
    "NOR": [
        "Norge",                     # endonym
    ],
    "FIN": [
        "Suomi",                     # endonym
    ],
    "ISL": [
        "Ísland",                    # endonym
    ],
    "IRL": [
        "Éire",                      # endonym
    ],
    "AUT": [
        "Österreich",                # endonym
    ],
    "CHE": [
        "Schweiz",                   # endonym (German)
        "Suisse",                    # endonym (French)
        "Svizzera",                  # endonym (Italian)
        "Helvetia",                  # endonym (Latin, on coins/stamps)
    ],
    "BEL": [
        "Belgique",                  # endonym (French)
        "België",                    # endonym (Dutch)
    ],
    "PRT": [
        "Portugal",                  # endonym (same spelling)
    ],
    "HUN": [
        "Magyarország",              # endonym
    ],
    "CZE": [
        "Czech Republic",            # historical formal
        "Česko",                     # endonym (short form)
    ],
    "SVK": [
        "Slovensko",                 # endonym
    ],
    "HRV": [
        "Hrvatska",                  # endonym
    ],
    "SRB": [
        "Srbija",                    # endonym
    ],
    "BGR": [
        "България",                  # endonym (Cyrillic)
        "Balgariya",                 # endonym (romanized)
    ],
    "ROU": [
        "România",                   # endonym
    ],
    "GRC": [
        "Hellas",                    # endonym (romanized)
        "Ellada",                    # endonym (colloquial romanization)
    ],
    "TUR": [
        "Türkiye",                   # endonym (official since 2022)
    ],
    "SWZ": [
        "Swaziland",                 # historical
    ],
    "MKD": [
        "Macedonia",                 # historical/informal
    ],
    "BIH": [
        "Bosnia",                    # informal short form
    ],
    "FRO": [
        "Faeroes",                   # alternate romanization
    ],

    # ── Eastern Europe / Former USSR ──────────────────────────────────────────
    "RUS": [
        "Russian Federation",        # formal
        "Rossiya",                   # endonym (romanized)
    ],
    "UKR": [
        "Ukraina",                   # endonym (romanized)
    ],
    "BLR": [
        "Belarus",                   # endonym (romanized, same spelling)
        "Byelorussia",               # historical
        "White Russia",              # historical translation
    ],
    "MDA": [
        "Moldova",                   # endonym (same spelling)
        "Moldavia",                  # historical/Romanian
    ],
    "GEO": [
        "Sakartvelo",                # endonym (romanized)
    ],
    "ARM": [
        "Hayastan",                  # endonym (romanized)
    ],
    "AZE": [
        "Azərbaycan",                # endonym
    ],
    "KGZ": [
        "Kyrgyz Republic",           # formal
        "Kyrgyzstan",                # common alternate spelling
    ],

    # ── Middle East & North Africa ────────────────────────────────────────────
    "IRN": [
        "Islamic Republic of Iran",  # formal
    ],
    "IRQ": [
        "Al-Iraq",                   # endonym (romanized)
    ],
    "SYR": [
        "Syrian Arab Republic",      # formal
    ],
    "EGY": [
        "Misr",                      # endonym (romanized)
        "Masr",                      # endonym (Egyptian Arabic romanized)
    ],
    "MAR": [
        "Al-Maghrib",                # endonym (romanized)
        "Maroc",                     # endonym (French)
    ],
    "SAU": [
        "Saudi Arabia",              # common (same as canonical; no alt needed but kept for parity)
    ],

    # ── Sub-Saharan Africa ────────────────────────────────────────────────────
    "COD": [
        "DR Congo",                  # informal short form
        "Congo-Kinshasa",            # disambiguation
        "DRC"
    ],
    "COG": [
        "Republic of Congo",         # informal (drops "the")
        "Congo-Brazzaville",         # disambiguation
    ],
    "CIV": [
        "Côte d'Ivoire",             # endonym (official French name)
    ],

    # ── South & East Asia ────────────────────────────────────────────────────
    "CHN": [
        "People's Republic of China",  # formal
        "Zhongguo",                    # endonym (romanized)
    ],
    "TWN": [
        "Republic of China",           # formal
        "Formosa",                     # historical (Portuguese)
    ],
    "JPN": [
        "Nihon",                       # endonym (romanized, common reading)
        "Nippon",                      # endonym (romanized, formal reading)
    ],
    "KOR": [
        "Republic of Korea",           # formal
        "Hanguk",                      # endonym (romanized, South Korean term)
    ],
    "PRK": [
        "Democratic People's Republic of Korea",  # formal
        "Joseon",                                 # endonym (romanized)
    ],
    "IND": [
        "Bharat",                      # endonym (Hindi/constitutional)
        "Hindustan",                   # historical/informal
    ],
    "THA": [
        "Prathet Thai",                # endonym (romanized)
    ],
    "VNM": [
        "Vietnam",                     # alternate spelling (no diacritic)
        "Nam"
    ],
    "MMR": [
        "Burma",                       # historical / widely used
    ],
    "TLS": [
        "East Timor",                  # common English name
    ],
    "MNG": [
        "Outer Mongolia",              # historical (distinguishes from Inner Mongolia)
    ],

    # ── Oceania ───────────────────────────────────────────────────────────────
    "FSM": [
        "Federated States of Micronesia",  # formal
    ],
    "MHL": [
        # no common alternates yet
    ],
    "SLB": [
        # no common alternates yet
    ],
    "COK": [
        # no common alternates yet
    ],

    # ── Special territories ───────────────────────────────────────────────────
    "FLK": [
        "Islas Malvinas",            # Spanish name (Argentina's claim)
        "Malvinas",                  # informal Spanish short form
    ],
    "VAT": [
        "Vatican",                   # informal short form
        "Holy See",                  # formal diplomatic name
    ],
    "CPV": [
        "Cabo Verde",                # endonym (Portuguese)
    ],
}

# ── Sovereignty filter ────────────────────────────────────────────────────────
SOVEREIGN_INCLUDE: set[str] = {
    # NE uses group codes (FR1, GB1, etc.) for states with overseas territories;
    # those states fail SOV_A3 == ADM0_A3 so we include them explicitly.
    "AUS", "CHN", "DNK", "FIN", "FRA", "GBR", "NLD", "NZL", "USA",
    # Cuba and Kazakhstan have TYPE='Sovereignty' with group SOV_A3 codes.
    "CUB", "KAZ",
    # Israel is TYPE='Disputed' despite being a UN member.
    "ISR",
    # Non-UN-member states included by editorial decision.
    "TWN",  # Taiwan — de facto independent, commonly quizzed
    "KOS",  # Kosovo — ~100 UN members recognise it
    "PSX",  # Palestine — UN observer state
    "VAT",  # Vatican City — UN observer state
    "SAH",  # Western Sahara — administered separately, commonly quizzed
    "FLK",  # Falkland Islands — UK-administered, commonly quizzed
}

SOVEREIGN_EXCLUDE: set[str] = {
    "SOL",  # Somaliland — unrecognised breakaway
    "CYN",  # Northern Cyprus — recognised only by Turkey
    "KAS",  # Siachen Glacier — glacier dispute zone, not a territory
}


# ── Extract shapefile data ────────────────────────────────────────────────────

def ensure_shapefile():
    if SHP.exists():
        return
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    zip_path = CACHE_DIR / "ne.zip"
    print(f"[download] Shapefile not cached — downloading from {NE_URL}")
    urllib.request.urlretrieve(NE_URL, zip_path)
    with zipfile.ZipFile(zip_path) as zf:
        zf.extractall(CACHE_DIR)
    print(f"[ok] Shapefile ready at {SHP}")


def extract_country_data() -> dict[str, dict]:
    """Run mapshaper to get NAME_EN, CONTINENT, and area_km2 for all countries."""
    ensure_shapefile()

    out = Path("/tmp/poliguesser_ne_cache/countries_seed.json")
    subprocess.run([
        "mapshaper", str(SHP),
        "-filter", 'CONTINENT != "Antarctica" && CONTINENT != "Seven seas (open ocean)"',
        "-each", "area_km2 = Math.round(this.area / 1e6)",
        "-filter-fields", "ADM0_A3,NAME,NAME_EN,CONTINENT,SOV_A3,area_km2",
        "-o", "format=json", str(out),
    ], check=True, capture_output=True)

    records = json.loads(out.read_text())
    return {r["ADM0_A3"]: r for r in records}


# ── Read SVG territory IDs ────────────────────────────────────────────────────

def territories_in_svg(region: str) -> list[str]:
    svg = (MAPS_DIR / f"{region}.svg").read_text()
    return re.findall(r'data-territory-id="([^"]+)"', svg)


def is_sovereign(iso_a3: str, data: dict) -> bool:
    if iso_a3 in SOVEREIGN_EXCLUDE:
        return False
    if iso_a3 in SOVEREIGN_INCLUDE:
        return True
    return data.get("SOV_A3", "") == iso_a3


# ── DB helpers ────────────────────────────────────────────────────────────────

async def init_schema(db: aiosqlite.Connection):
    await db.executescript(SCHEMA_PATH.read_text())
    await db.commit()


async def clear_territories(db: aiosqlite.Connection):
    await db.execute("DELETE FROM territory_dm")
    await db.commit()


async def insert_territory(db: aiosqlite.Connection, row: dict):
    await db.execute(
        """
        INSERT INTO territory_dm
            (territory_name, alternate_names, region, svg_path_id, area_km2)
        VALUES (?, ?, ?, ?, ?)
        """,
        (
            row["territory_name"],
            json.dumps(row["alternate_names"]),
            row["region"],
            row["svg_path_id"],
            row["area_km2"],
        ),
    )


# ── Main ─────────────────────────────────────────────────────────────────────

async def main():
    print("[extract] Reading shapefile data...")
    country_data = extract_country_data()
    print(f"[extract] Got {len(country_data)} countries from shapefile")

    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    async with aiosqlite.connect(DB_PATH) as db:
        print("[db] Initializing schema...")
        await init_schema(db)

        print("[db] Clearing existing territory_dm rows...")
        await clear_territories(db)

        total = 0
        for region in REGIONS:
            svg_path = MAPS_DIR / f"{region}.svg"
            if not svg_path.exists():
                print(f"[warn] SVG not found for region '{region}' — skipping", file=sys.stderr)
                continue

            ids = territories_in_svg(region)
            inserted = 0
            missing = []

            for iso_a3 in ids:
                data = country_data.get(iso_a3)
                if data is None:
                    missing.append(iso_a3)
                    # Insert a placeholder so the SVG path still has a DB entry
                    await insert_territory(db, {
                        "territory_name": iso_a3,
                        "alternate_names": [],
                        "region": region,
                        "svg_path_id": iso_a3,
                        "area_km2": None,
                    })
                    inserted += 1
                    continue

                if not is_sovereign(iso_a3, data):
                    continue

                canonical = NAME_OVERRIDES.get(iso_a3) or data["NAME_EN"] or data["NAME"]
                alternates = ALTERNATE_NAMES.get(iso_a3, [])

                await insert_territory(db, {
                    "territory_name": canonical,
                    "alternate_names": alternates,
                    "region": region,
                    "svg_path_id": iso_a3,
                    "area_km2": data["area_km2"],
                })
                inserted += 1

            await db.commit()

            if missing:
                print(f"[warn] {region}: {len(missing)} IDs not in shapefile: {missing}")
            print(f"[seed] {region}: {inserted} territories inserted")
            total += inserted

        print(f"\n[done] Total rows inserted: {total}")

        # Verification
        print("\n── Row counts by region ─────────────────────────")
        async with db.execute(
            "SELECT region, COUNT(*) as n FROM territory_dm GROUP BY region ORDER BY region"
        ) as cur:
            async for row in cur:
                print(f"  {row[0]:<20} {row[1]:>4} territories")

        print("\n── Sample rows ──────────────────────────────────")
        async with db.execute(
            """SELECT territory_name, alternate_names, region, svg_path_id
               FROM territory_dm
               WHERE svg_path_id IN ('FRA','TWN','COD','USA','CZE','TLS')
               ORDER BY svg_path_id, region"""
        ) as cur:
            async for row in cur:
                alts = json.loads(row[1])
                alt_str = f" [{', '.join(alts)}]" if alts else ""
                print(f"  {row[3]:<6} {row[2]:<15} {row[0]}{alt_str}")


if __name__ == "__main__":
    asyncio.run(main())
