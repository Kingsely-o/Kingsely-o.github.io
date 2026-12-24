"""Draw the maps and the schematic used on the home page (images/2026/fig-*.svg).

fig-singapore: slow roads in Singapore at 18:30 on 23 December 2026.
fig-structure: two parts of the same map at one scale. The length of slow road in each window is
    printed; the caption on the page quotes it.
fig-incident: a schematic. Vehicles follow Newell's rule behind a leader; one incident caps the
    speed at one place for a while. No measured data.

Speeds: LTA DataMall Traffic Speed Bands, see build_day_data.py. One digit per road piece,
0 = free speed, 9 = very slow; 2 and above is below about 70% of the road's own free speed.
"""
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA, OUT = ROOT / "_tools" / "singapore-day.json", ROOT / "images" / "2026"
FRAME, SLOW_DIGIT = 49, 2  # 18:30
GROUND = "#f3f4f6"
ROADS = (("3", 1.0, "#cdd2d9"), ("2", 1.5, "#b3bac4"), ("1", 3.0, "#79828f"))  # class, width, colour
SLOW = ((2, 4, "#e08a6d"), (4, 6, "#cb4a30"), (6, 10, "#a31f1a"))  # digits from, up to, colour
W, H, GAP = 960, 720, 10  # the two smaller figures, 4:3
HALF_W, BELT, DOWNTOWN = 215, (760, -290), (330, -690)  # window half width and centres, 10 m grid

Point = tuple[float, float]
Piece = tuple[str, int, list[Point]]


def load() -> list[Piece]:
    d = json.loads(DATA.read_text())
    pieces = []
    for cat, digit, g in zip(d["cat"], d["frames"][FRAME], d["geo"]):
        pts = [(g[0], g[1])]
        for dx, dy in zip(g[2::2], g[3::2]):
            pts.append((pts[-1][0] + dx, pts[-1][1] + dy))
        pieces.append((cat, int(digit), pts))
    return pieces


def km(pts: list[Point]) -> float:
    return sum(math.dist(a, b) for a, b in zip(pts, pts[1:])) / 100


def draw(pieces: list[Piece], place, scale: float) -> str:
    """Roads in grey, slow roads in red; place maps grid points to the drawing."""
    def path(pts):
        return "M" + "L".join("{:.1f},{:.1f}".format(*place(p)) for p in pts)
    out = []
    for cat, width, colour in ROADS:
        d = "".join(path(p) for c, _, p in pieces if c == cat)
        out.append(f'<path d="{d}" stroke="{colour}" stroke-width="{width * scale:.2f}"/>')
    for low, high, colour in SLOW:
        d = "".join(path(p) for _, v, p in pieces if low <= v < high)
        out.append(f'<path d="{d}" stroke="{colour}" stroke-width="{3.4 * scale:.2f}"/>')
    return "".join(out)


def save(name: str, w: int, h: int, body: str, ground: str | None = GROUND) -> None:
    back = f'<rect width="{w}" height="{h}" fill="{ground}"/>' if ground else ""
    (OUT / name).write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}">{back}'
                            f'<g fill="none" stroke-linecap="round" stroke-linejoin="round">{body}</g></svg>\n')


def singapore(pieces: list[Piece]) -> None:
    s = 0.33
    save("fig-singapore.svg", 1614, 790, draw(pieces, lambda p: ((p[0] + 2460) * s, (1150 - p[1]) * s), 1.0), None)


def structure(pieces: list[Piece]) -> None:
    mid = (W - GAP) / 2
    s, half_h, body = mid / (2 * HALF_W), HALF_W * H / mid, []
    for x0, name, (cx, cy) in ((0, "belt", BELT), (mid + GAP, "downtown", DOWNTOWN)):
        near = [p for p in pieces if any(abs(x - cx) < HALF_W + 60 and abs(y - cy) < half_h + 60 for x, y in p[2])]
        inside = [p for c, v, p in near if v >= SLOW_DIGIT and abs(p[len(p) // 2][0] - cx) <= HALF_W and abs(p[len(p) // 2][1] - cy) <= half_h]
        print(name, (cx, cy), "slow km", round(sum(map(km, inside)), 1), "window km", HALF_W / 50, "x", round(half_h / 50, 1))
        roads = draw(near, lambda p, x0=x0, cx=cx, cy=cy: (x0 + (p[0] - cx + HALF_W) * s, H / 2 - (p[1] - cy) * s), 1.5)
        body.append(f'<clipPath id="{name}"><rect x="{x0}" width="{mid}" height="{H}"/></clipPath><g clip-path="url(#{name})">{roads}</g>')
    body.append(f'<rect x="{mid}" width="{GAP}" height="{H}" fill="#fff"/>')
    save("fig-structure.svg", W, H, "".join(body))


def incident() -> None:
    """Newell car following: each vehicle repeats its leader's path, shifted by TAU and SPACE."""
    free, tau, space, dt = 30.0, 1.6, 9.0, 1.0  # m/s, s, m, s
    length, horizon, x_inc, t_on, t_off, crawl = 4600.0, 900, 3300.0, 230, 520, 4.0
    every, headway, start, hop = 9, 2.2, -240.0, 3
    lines, leader = {"free": [], "slow": []}, None
    for i in range(-90, 420):
        t0, xs, x = i * headway, [], None
        for step in range(int(horizon / dt) + 18):
            t = step * dt
            if t < t0:
                xs.append(None)
                continue
            x = start + (t - t0) * free if x is None else x
            nxt = x + (crawl if t_on <= t <= t_off and x_inc - 200 <= x <= x_inc else free) * dt
            j = t + dt - tau
            k = int(j / dt)
            if leader and 0 <= k < len(leader) - 1 and None not in leader[k:k + 2]:
                nxt = min(nxt, leader[k] + (leader[k + 1] - leader[k]) * (j / dt - k) - space)
            xs.append(x)
            x = max(x, nxt)
        leader = xs
        if i % every:
            continue
        run, kind = [], None
        for step in range(0, len(xs) - hop, hop):
            a, b = xs[step], xs[step + hop]
            if a is None or a > length or b < 0:
                continue
            now = "slow" if (b - a) / (hop * dt) < 0.7 * free else "free"
            p, q = [(k * dt / horizon * W, H - x / length * H) for k, x in ((step, a), (step + hop, b))]
            if now != kind:
                run, kind = [p], now
                lines[kind].append(run)
            run.append(q)
    body = ""
    for kind, colour, width in (("free", "#9aa2ae", 1.5), ("slow", "#cb4a30", 2.4)):
        d = "".join("M" + "L".join(f"{x:.1f},{y:.1f}" for x, y in r) for r in lines[kind])
        body += f'<path d="{d}" stroke="{colour}" stroke-width="{width}"/>'
    print("incident at", round(t_on / horizon * 100, 1), "% x,", round(100 - x_inc / length * 100, 1), "% y")
    save("fig-incident.svg", W, H, body)


if __name__ == "__main__":
    roads = load()
    singapore(roads)
    structure(roads)
    incident()
    for f in sorted(OUT.glob("fig-*.svg")):
        print(f.name, f.stat().st_size)
