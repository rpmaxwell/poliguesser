"""
Build SVG map assets from Natural Earth 50m Admin-0 shapefile.

Downloads the shapefile if not already cached, runs mapshaper to filter and
simplify each region, then post-processes the SVG to use data-territory-id
and removes hardcoded width/height so the SVGs scale via CSS.

Usage:
    uv run python scripts/build_maps.py

Prerequisites:
    mapshaper must be installed and on PATH:
        npm install -g mapshaper

SHA-256 of the expected zip (naciscdn.org, 2024-03-15 release):
    Rerun with --verify-hash to print the hash of a fresh download.
    Update NE_SHA256 below when Natural Earth releases a new version.
"""

import hashlib
import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

# ── Config ──────────────────────────────────────────────────────────────────

NE_URL = "https://naciscdn.org/naturalearth/50m/cultural/ne_50m_admin_0_countries.zip"
NE_SHA256 = None  # Set to expected hex digest to enable integrity check
CACHE_DIR = Path("/tmp/poliguesser_ne_cache")
SHP_PATH = CACHE_DIR / "ne_50m_admin_0_countries.shp"
OUT_DIR = Path(__file__).parent.parent / "static" / "maps"

REGIONS = [
    {
        "id": "world",
        "filter": 'CONTINENT != "Antarctica" && CONTINENT != "Seven seas (open ocean)"',
        "simplify": "5%",
        "width": 1200,
        "bbox": None,
    },
    {
        "id": "europe",
        "filter": 'CONTINENT == "Europe"',
        "simplify": "8%",
        "width": 800,
        # west=-25 sits between Iceland's westernmost tip (-24.5°W) and the
        # Azores' easternmost island (-25.1°W), clipping PRT's Atlantic
        # sub-polygons without removing Iceland.
        # east=60 trims Asian Russia to keep the map centred on Europe.
        "bbox": (-25, 27, 60, 72),
    },
    {
        "id": "asia",
        "filter": 'CONTINENT == "Asia"',
        "simplify": "8%",
        "width": 1000,
        "bbox": (25, -12, 180, 82),
    },
    {
        "id": "north_america",
        "filter": 'CONTINENT == "North America"',
        "simplify": "8%",
        "width": 800,
        "bbox": (-170, 7, -52, 84),
    },
]

# Mapshaper JS filter — keeps only sovereign states plus the explicit include
# list, minus the explicit exclude list.
SOVEREIGNTY_FILTER = (
    # Base: territory is its own sovereign (SOV_A3 == ADM0_A3)
    "(SOV_A3 == ADM0_A3"
    # NE uses group codes (FR1, GB1, etc.) for states with overseas territories;
    # those states fail the SOV_A3 check so we include them explicitly.
    " || ADM0_A3 == 'AUS' || ADM0_A3 == 'CHN' || ADM0_A3 == 'DNK'"
    " || ADM0_A3 == 'FIN' || ADM0_A3 == 'FRA' || ADM0_A3 == 'GBR'"
    " || ADM0_A3 == 'NLD' || ADM0_A3 == 'NZL' || ADM0_A3 == 'USA'"
    # Cuba and Kazakhstan have TYPE='Sovereignty' with group SOV_A3 codes.
    " || ADM0_A3 == 'CUB' || ADM0_A3 == 'KAZ'"
    # Israel is TYPE='Disputed' despite being a UN member.
    " || ADM0_A3 == 'ISR'"
    # Falkland Islands: UK-administered, commonly quizzed, TYPE='Disputed'.
    " || ADM0_A3 == 'FLK'"
    # Non-UN-member states included by editorial decision.
    " || ADM0_A3 == 'TWN' || ADM0_A3 == 'KOS' || ADM0_A3 == 'PSX'"
    " || ADM0_A3 == 'VAT' || ADM0_A3 == 'SAH')"
    # Explicit exclusions: listed as sovereign in NE but not real states.
    " && ADM0_A3 != 'SOL' && ADM0_A3 != 'CYN' && ADM0_A3 != 'KAS'"
)


# ── Microstate expansion ──────────────────────────────────────────────────────
# Territories whose bounding box is smaller than MIN_VIS SVG units in every
# dimension are replaced with a circle of radius MIN_R so they're clickable.

_MIN_VIS = 3.0   # SVG units — expand if max(bbox_w, bbox_h) < this
_MIN_R   = 4.0   # SVG units — radius of the replacement circle path


def _path_coords(d: str) -> list[tuple[float, float]]:
    return [(float(a), float(b)) for a, b in re.findall(r'([-\d.]+)\s+([-\d.]+)', d)]


def _circle_d(cx: float, cy: float, r: float) -> str:
    return (f"M {cx:.2f},{cy:.2f} "
            f"m -{r},0 "
            f"a {r},{r} 0 1,0 {2*r},0 "
            f"a {r},{r} 0 1,0 -{2*r},0")


def _maybe_expand(tag: str) -> str:
    if 'data-territory-id=' not in tag:
        return tag
    d_m = re.search(r'\bd="([^"]+)"', tag)
    if not d_m:
        return tag
    coords = _path_coords(d_m.group(1))
    if len(coords) < 3:
        return tag
    xs = [c[0] for c in coords]
    ys = [c[1] for c in coords]
    if max(max(xs) - min(xs), max(ys) - min(ys)) >= _MIN_VIS:
        return tag
    cx = sum(xs) / len(xs)
    cy = sum(ys) / len(ys)
    return tag[:d_m.start(1)] + _circle_d(cx, cy, _MIN_R) + tag[d_m.end(1):]


def expand_microstates(svg: str) -> str:
    return re.sub(r'<path[^>]+>', _maybe_expand, svg)


# ── Helpers ──────────────────────────────────────────────────────────────────

def check_mapshaper():
    if not shutil.which("mapshaper"):
        print(
            "[error] mapshaper not found on PATH.\n"
            "Install it with:  npm install -g mapshaper",
            file=sys.stderr,
        )
        sys.exit(1)


def download_shapefile():
    if SHP_PATH.exists():
        print(f"[cache] Shapefile already at {SHP_PATH}")
        return
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    zip_path = CACHE_DIR / "ne.zip"
    print(f"[download] {NE_URL}")
    urllib.request.urlretrieve(NE_URL, zip_path)

    if NE_SHA256:
        digest = hashlib.sha256(zip_path.read_bytes()).hexdigest()
        if digest != NE_SHA256:
            print(
                f"[error] SHA-256 mismatch!\n  expected: {NE_SHA256}\n  got:      {digest}",
                file=sys.stderr,
            )
            zip_path.unlink()
            sys.exit(1)
        print(f"[ok] Integrity check passed")
    else:
        digest = hashlib.sha256(zip_path.read_bytes()).hexdigest()
        print(f"[info] NE_SHA256 not set — skipping integrity check")
        print(f"[info] Downloaded zip SHA-256: {digest}")
        print(f"[info] Set NE_SHA256 = '{digest}' in this script to enable future checks")

    print(f"[unzip] {zip_path}")
    with zipfile.ZipFile(zip_path) as zf:
        zf.extractall(CACHE_DIR)
    print(f"[ok] Shapefile ready at {SHP_PATH}")


def build_svg(region: dict):
    out_path = OUT_DIR / f"{region['id']}.svg"
    tmp_path = CACHE_DIR / f"{region['id']}_raw.svg"

    print(f"\n[mapshaper] Building {region['id']}...")

    cmd = ["mapshaper", str(SHP_PATH),
           "-filter", f"({region['filter']}) && {SOVEREIGNTY_FILTER}",
           "-filter-fields", "ADM0_A3,NAME",
           "-simplify", region["simplify"], "keep-shapes",
    ]
    if region["bbox"]:
        w, s, e, n = region["bbox"]
        cmd += ["-clip", f"bbox={w},{s},{e},{n}"]
    cmd += ["-o", "format=svg",
            f"svg-data=ADM0_A3",
            f"width={region['width']}",
            str(tmp_path),
    ]

    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"[error] mapshaper failed:\n{result.stderr}", file=sys.stderr)
        sys.exit(1)
    print(result.stdout.strip() or result.stderr.strip())

    svg = tmp_path.read_text()

    # Rename data-adm0_a3 → data-territory-id
    svg = svg.replace("data-adm0_a3=", "data-territory-id=")

    # Remove hardcoded width/height from the <svg> tag so CSS controls sizing.
    # The viewBox is preserved and is sufficient for correct scaling.
    svg = re.sub(r'\s+width="\d+(\.\d+)?"', "", svg, count=1)
    svg = re.sub(r'\s+height="\d+(\.\d+)?"', "", svg, count=1)

    svg = expand_microstates(svg)

    out_path.write_text(svg)

    path_count = svg.count("<path ")
    size_kb = out_path.stat().st_size // 1024
    print(f"[ok] {out_path.name}: {path_count} paths, {size_kb} KB")
    return path_count


def verify(region_id: str, path_count: int):
    svg = (OUT_DIR / f"{region_id}.svg").read_text()
    paths_with_id = svg.count("data-territory-id=")
    if paths_with_id != path_count:
        print(
            f"[warn] {region_id}: {paths_with_id} paths have data-territory-id "
            f"but total paths = {path_count}",
            file=sys.stderr,
        )
        return False
    print(f"[verify] {region_id}: all {paths_with_id} paths have data-territory-id ✓")
    return True


# ── Main ────────────────────────────────────────────────────────────────────

def main():
    check_mapshaper()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    download_shapefile()

    all_ok = True
    for region in REGIONS:
        path_count = build_svg(region)
        ok = verify(region["id"], path_count)
        all_ok = all_ok and ok

    print("\n── Size summary ────────────────────────────────")
    for region in REGIONS:
        p = OUT_DIR / f"{region['id']}.svg"
        print(f"  {p.name:<25} {p.stat().st_size // 1024:>6} KB")

    if not all_ok:
        print("\n[warn] Some verification checks failed — inspect SVGs manually.")
        sys.exit(1)
    else:
        print("\n[done] All maps built successfully.")


if __name__ == "__main__":
    main()
