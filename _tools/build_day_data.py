"""Build _tools/singapore-day.json, the input of plates.py, from one day of LTA speed bands.

Input: the state folder of infra/lab-screen/feed/lab_screen_day.py (network.json + *.bands).
Links that continue one another are merged into pieces of about PIECE_M metres; each piece gets
one severity digit (0 free .. 9 very slow) per time step.
"""
import json
import math
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path.home() / "Desktop/infra/lab-screen/feed"))
import lab_screen_day as L

STATE, OUT = Path(sys.argv[1]), Path(sys.argv[2])
END = datetime(2026, 12, 24, 6, 15, tzinfo=L.TZ)
PIECE_M, SIMPLIFY_M = 280.0, 14.0
FREE_PCT, WORST_PCT = 80, 20  # severity 0 at 80% of free speed and above, 9 at 20% and below


def simplify(pts, tol):
    if len(pts) < 3:
        return pts
    (x0, y0), (x1, y1) = pts[0], pts[-1]
    span = math.hypot(x1 - x0, y1 - y0)
    def off(p):
        if span == 0:
            return math.hypot(p[0] - x0, p[1] - y0)
        return abs((x1 - x0) * (y0 - p[1]) - (x0 - p[0]) * (y1 - y0)) / span
    k = max(range(1, len(pts) - 1), key=lambda i: off(pts[i]))
    if off(pts[k]) <= tol:
        return [pts[0], pts[-1]]
    return simplify(pts[: k + 1], tol)[:-1] + simplify(pts[k:], tol)


net = L.load_network(STATE)
files = [f for f in sorted(STATE.glob("2*.bands")) if L.stamp_of(f.name) <= END]
stamps, snaps = [L.stamp_of(f.name) for f in files], [f.read_bytes() for f in files]
road = L.road_windows(net)
cols = [L.smooth(c, road) for c in L.build_columns(stamps, snaps, END)]
free = L.free_speeds(cols)
pct = [L.percent_of_free(c, free) for c in cols]
start = END - timedelta(hours=24)
curve = [L.curve_row(stamps[i], snaps[i], bytes(net["cat"]), road, free) for i in L.thin(stamps, start)]
gaps = [(a.strftime("%H:%M"), b.strftime("%H:%M")) for a, b in zip(stamps, stamps[1:]) if b - a > timedelta(minutes=25)]

n = len(net["ids"])
pieces = []  # (category, link indices)
cur, run = [], 0.0
for i in range(n + 1):
    if cur and (i == n or net["head"][i] or run >= PIECE_M or net["cat"][i] != net["cat"][cur[0]]):
        pieces.append((net["cat"][cur[0]], cur))
        cur, run = [], 0.0
    if i < n:
        cur.append(i)
        run += road.length[i]
geo, cat, joined, reach = [], [], [], []
heads = [i for i, h in enumerate(net["head"]) if h] + [n]
chain_m = {}
for first, stop in zip(heads, heads[1:]):
    total = sum(road.length[first:stop])
    chain_m.update((i, total) for i in range(first, stop))
for c, idx in pieces:
    # joined: this piece continues the one before it; reach: short isolated roads stay low
    joined.append("0" if net["head"][idx[0]] else "1")
    reach.append(str(min(9, round(9 * min(1.0, 0.15 + chain_m[idx[0]] / 900)))))
    pts = [tuple(net["start"][idx[0]])] + [tuple(net["end"][i]) for i in idx]
    pts = [p for k, p in enumerate(pts) if k == 0 or p != pts[k - 1]]
    pts = simplify(pts, SIMPLIFY_M / L.QUANT_M)
    q = [(round(x / 5), round(y / 5)) for x, y in pts]  # 10 m grid
    flat = [q[0][0], q[0][1]]
    for a, b in zip(q, q[1:]):
        flat += [b[0] - a[0], b[1] - a[1]]
    geo.append(flat)
    cat.append(c)


def digit(col, idx):
    known = [(col[i], road.length[i]) for i in idx if col[i]]
    w = sum(m for _, m in known)
    if w <= 0:
        return "0"
    p = sum(v * m for v, m in known) / w
    return str(max(0, min(9, round(9 * (FREE_PCT - p) / (FREE_PCT - WORST_PCT)))))


frames = ["".join(digit(c, idx) for _, idx in pieces) for c in pct]
payload = {
    "source": "LTA DataMall, Traffic Speed Bands",
    "start": start.isoformat(timespec="minutes"),
    "step_min": L.STEP_MIN,
    "grid_m": 10,
    "gaps": gaps,
    "curve": [[r[0][11:16], r[1], round(r[2])] for r in curve],
    "cat": "".join(map(str, cat)),
    "joined": "".join(joined),
    "reach": "".join(reach),
    "geo": geo,
    "frames": frames,
}
OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(json.dumps(payload, separators=(",", ":")))
print("links", n, "pieces", len(pieces), "frames", len(frames), "bytes", OUT.stat().st_size)
print("snapshots", len(stamps), stamps[0], stamps[-1], "gaps", gaps)
print([(r[0][11:16], r[1], round(r[2])) for r in curve][::4])
