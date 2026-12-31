"""Print what an extraction produced, short enough to read at a glance.

    python tools/report.py          reads data/*.json and cache/extract.log
"""
import json
import os
import re
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORLD = ("grace", "boss", "invader", "npc", "scarab", "elite", "poi", "region", "landmark", "fragment")
WARNING = re.compile(r"\*\*\*|MISMATCH|Traceback|Error\b|unreadable|warning:|not written|^\s+! ")


def load(name):
    try:
        with open(os.path.join(ROOT, "data", name), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def main():
    world, items, chars = load("markers.json"), load("items.json"), load("characters.json")
    fixes = chars.get("bosses", {})
    every = [dict(m, **fixes.get(m["id"], {})) for m in world.get("markers", [])]
    every += items.get("markers", []) + chars.get("markers", [])
    if not every:
        print("Nothing extracted.")
        return
    of = lambda cat: [m for m in every if m["cat"] == cat]
    name = lambda m: m["name"]
    line = lambda label, text: print(f"  {label:<18}{text}")
    foes = {cat: of(cat) for cat in ("boss", "invader", "scarab", "elite")}
    gains = lambda ms: f"{sum('reward' in m for m in ms)} with a reward, {sum('loot' in m for m in ms)} with possible loot"

    print("\nResult")
    line("graces", len(of("grace")))
    line("bosses", f"{len(foes['boss'])}: {gains(foes['boss'])}, "
                   f"{sum(name(m).startswith('Boss arena') for m in foes['boss'])} without a name")
    line("invaders", f"{len(foes['invader'])}: {gains(foes['invader'])}, "
                     f"{sum(not m.get('flag') for m in foes['invader'])} not tracked")
    line("characters", f"{len({name(m) for m in of('npc')})} in {len(of('npc'))} placements")
    line("scarabs", len(foes["scarab"]))
    line("one-time enemies", f"{len(foes['elite'])}, {sum(name(m) == 'Strong enemy' for m in foes['elite'])} without a name")
    line("places", f"{len(of('poi')) + len(of('region'))} named, {len(of('landmark'))} unnamed")
    pickups = [m for m in every if m["cat"] not in WORLD and not m.get("dup")]
    line("items", len(pickups))
    counts = [f"{k} {n}" for k, n in Counter(m["cat"] for m in pickups).most_common()]
    for i in range(0, len(counts), 3):
        print("    " + "".join(f"{c:<27}" for c in counts[i:i + 3]).rstrip())
    if items.get("leftOut"):
        line("no record in save", ", ".join(items["leftOut"][:8]))
    kinds = Counter(name(m) for m in foes["elite"]).most_common()
    if kinds:
        line("one-time kinds", ", ".join(f"{k} {n}" if n > 1 else k for k, n in kinds[:12]) + (" ..." if len(kinds) > 12 else ""))

    try:
        with open(os.path.join(ROOT, "cache", "extract.log"), encoding="utf-8", errors="replace") as f:
            odd = [ln.strip()[:110] for ln in f if WARNING.search(ln)]
    except OSError:
        odd = []
    line("warnings", len(odd) or "none")
    for ln in odd[:8]:
        print("    " + ln)


if __name__ == "__main__":
    main()
