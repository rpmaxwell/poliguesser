"""
Verify SVG map assets contain exactly the expected sovereign territory IDs
and no non-sovereign dependencies.
"""

import re
from pathlib import Path

MAPS_DIR = Path(__file__).parent.parent / "static" / "maps"


def territory_ids(region: str) -> set[str]:
    svg = (MAPS_DIR / f"{region}.svg").read_text()
    return set(re.findall(r'data-territory-id="([^"]+)"', svg))


# ── Territories that must NOT appear in any SVG ───────────────────────────────

# Crown dependencies / UK overseas territories
UK_DEPENDENCIES = {"GGY", "IMN", "JEY", "VGB", "AIA", "BMU", "MSR", "TCA", "PCN"}

# Dutch constituent countries
NL_DEPENDENCIES = {"ABW", "CUW", "SXM"}

# French overseas collectivities / territories
FR_DEPENDENCIES = {"BLM", "MAF", "SPM", "PYF", "NCL", "WLF"}

# US territories
US_TERRITORIES = {"PRI", "VIR", "GUM", "ASM", "MNP"}

# Danish autonomous territories
DK_TERRITORIES = {"GRL", "FRO"}

# Finnish autonomous region
FI_TERRITORIES = {"ALD"}

# Chinese special administrative regions
CN_SAR = {"HKG", "MAC"}

# New Zealand associated states
NZ_TERRITORIES = {"NIU", "COK"}

# Australian territories
AU_TERRITORIES = {"NFK"}

# Explicitly excluded non-states
NON_STATES = {"SOL", "CYN", "KAS"}

ALL_EXCLUDED = (
    UK_DEPENDENCIES | NL_DEPENDENCIES | FR_DEPENDENCIES | US_TERRITORIES
    | DK_TERRITORIES | FI_TERRITORIES | CN_SAR | NZ_TERRITORIES
    | AU_TERRITORIES | NON_STATES
)

# ── Territories that MUST appear (spot-check sovereign countries) ─────────────

MUST_HAVE_WORLD = {
    "FRA", "GBR", "DEU", "USA", "CHN", "RUS", "IND", "BRA", "AUS",
    "JPN", "ZAF", "NGA", "MEX", "ARG", "CAN", "EGY", "TUR",
    # Editorial includes
    "TWN", "KOS", "PSX", "VAT", "SAH", "ISR",
}
MUST_HAVE_EUROPE = {
    "FRA", "DEU", "ITA", "ESP", "GBR", "NLD", "POL", "SWE", "NOR",
    "CHE", "AUT", "BEL", "DNK", "FIN", "PRT", "GRC", "ISL",
    "KOS", "VAT",
}
MUST_HAVE_ASIA = {
    "CHN", "IND", "JPN", "KOR", "PRK", "TWN", "THA", "VNM", "IDN",
    "PAK", "BGD", "IRN", "IRQ", "SAU", "ISR", "PSX",
}
MUST_HAVE_NA = {
    "USA", "CAN", "MEX", "CUB", "HTI", "DOM", "JAM", "GTM", "BLZ",
    "HND", "SLV", "NIC", "CRI", "PAN",
}


# ── Tests ─────────────────────────────────────────────────────────────────────

def test_world_excludes_dependencies():
    ids = territory_ids("world")
    found = ids & ALL_EXCLUDED
    assert not found, f"Non-sovereign territories in world.svg: {sorted(found)}"


def test_europe_excludes_dependencies():
    ids = territory_ids("europe")
    found = ids & ALL_EXCLUDED
    assert not found, f"Non-sovereign territories in europe.svg: {sorted(found)}"


def test_asia_excludes_dependencies():
    ids = territory_ids("asia")
    found = ids & ALL_EXCLUDED
    assert not found, f"Non-sovereign territories in asia.svg: {sorted(found)}"


def test_north_america_excludes_dependencies():
    ids = territory_ids("north_america")
    found = ids & ALL_EXCLUDED
    assert not found, f"Non-sovereign territories in north_america.svg: {sorted(found)}"


def test_world_contains_sovereign_countries():
    ids = territory_ids("world")
    missing = MUST_HAVE_WORLD - ids
    assert not missing, f"Expected sovereign countries missing from world.svg: {sorted(missing)}"


def test_europe_contains_sovereign_countries():
    ids = territory_ids("europe")
    missing = MUST_HAVE_EUROPE - ids
    assert not missing, f"Expected sovereign countries missing from europe.svg: {sorted(missing)}"


def test_asia_contains_sovereign_countries():
    ids = territory_ids("asia")
    missing = MUST_HAVE_ASIA - ids
    assert not missing, f"Expected sovereign countries missing from asia.svg: {sorted(missing)}"


def test_north_america_contains_sovereign_countries():
    ids = territory_ids("north_america")
    missing = MUST_HAVE_NA - ids
    assert not missing, f"Expected sovereign countries missing from north_america.svg: {sorted(missing)}"
