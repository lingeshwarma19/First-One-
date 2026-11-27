#!/usr/bin/env python3
"""
Random snake game on your GitHub contribution heat map.

* Reads your real contribution graph (needs GITHUB_TOKEN + GITHUB_USER).
  Without them it falls back to demo data, handy for a local preview.
* The snake enters the map once and never leaves it.
* Food spawns on a random commit square, the snake wanders towards it along a
  random (non-patterned) route, eats it, grows, and new food spawns elsewhere.
* After FOODS meals the game is over, the map resets and the loop restarts.
* Output: one self-contained animated SVG (red theme, black background).

Usage:  python3 generate_snake.py [output.svg]
"""
import os, sys, json, random, urllib.request
from collections import deque

# ---------------- settings ----------------
FOODS = 16          # meals per loop
START_LEN = 4       # snake length when it enters
STEP = 0.08         # seconds per cell
LEAD = 8            # cells of run-up outside the map
P, X0, Y0 = 12, 14, 26          # cell pitch, left/top padding
LEVEL_COLORS = ["#1c0a0a", "#5a0000", "#8b0000", "#c40000", "#ff1a1a"]
SNAKE_HEAD = "#ffffff"
LEVELS = {"NONE": 0, "FIRST_QUARTILE": 1, "SECOND_QUARTILE": 2,
          "THIRD_QUARTILE": 3, "FOURTH_QUARTILE": 4}
ROWS = 7
MONTHS = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()


# ---------------- data ----------------
def fetch_grid(user, token):
    query = """query($login:String!){user(login:$login){contributionsCollection{
      contributionCalendar{weeks{contributionDays{contributionLevel date weekday}}}}}}"""
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": {"login": user}}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json",
                 "User-Agent": "snake-game"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    weeks = data["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"][-53:]
    grid = [[0] * ROWS for _ in weeks]
    first_dates = []
    for c, w in enumerate(weeks):
        days = w["contributionDays"]
        first_dates.append(days[0]["date"])
        for d in days:
            grid[c][d["weekday"]] = LEVELS.get(d["contributionLevel"], 0)
    return grid, first_dates


def demo_grid(cols=53):
    grid = []
    for c in range(cols):
        col = []
        for r in range(ROWS):
            base = [0.45, 0.2, 0.18, 0.1, 0.07] if r not in (0, 6) else [0.6, 0.18, 0.12, 0.06, 0.04]
            col.append(random.choices(range(5), base)[0])
        grid.append(col)
    return grid, None


# ---------------- game simulation ----------------
def simulate(grid, foods=FOODS):
    cols = len(grid)
    in_grid = lambda x, y: 0 <= x < cols and 0 <= y < ROWS
    r0 = random.randint(1, ROWS - 2)
    path = [(x, r0) for x in range(-LEAD, 1)]          # run-up, index LEAD = first cell
    body = [(0, r0)] + [(-i, r0) for i in range(1, START_LEN)]   # head first
    eaten = set()
    meals = []                                          # (step_index, cell)

    def pick_food(head, body_set):
        commits = [(x, y) for x in range(cols) for y in range(ROWS)
                   if grid[x][y] > 0 and (x, y) not in eaten and (x, y) not in body_set]
        far = [c for c in commits if abs(c[0] - head[0]) + abs(c[1] - head[1]) >= 6]
        pool = far or commits or [(x, y) for x in range(cols) for y in range(ROWS) if (x, y) not in body_set]
        return random.choice(pool)

    def reach(start, blocked):
        seen = {start}; st = [start]
        while st:
            x, y = st.pop()
            for n in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if in_grid(*n) and n not in blocked and n not in seen:
                    seen.add(n); st.append(n)
        return seen

    food = pick_food(body[0], set(body))
    foods_list = [food]
    steps = 0
    while len(meals) < foods and steps < 4000:
        steps += 1
        hx, hy = body[0]
        px, py = path[-1][0] - path[-2][0], path[-1][1] - path[-2][1]
        cands = []
        for n in ((hx + 1, hy), (hx - 1, hy), (hx, hy + 1), (hx, hy - 1)):
            if not in_grid(*n): continue
            grows = n == food
            blocked_now = set(body) if grows else set(body[:-1])
            if n in blocked_now: continue
            new_body = [n] + body if grows else [n] + body[:-1]
            area = reach(n, set(new_body[1:]))
            ok = len(area) >= len(new_body) + 3 and (grows or food in area)
            d_old = abs(hx - food[0]) + abs(hy - food[1])
            d_new = abs(n[0] - food[0]) + abs(n[1] - food[1])
            w = 7.0 if d_new < d_old else 0.8
            if (n[0] - hx, n[1] - hy) == (px, py): w *= 1.4
            w *= random.uniform(0.5, 1.5)
            if grows: w = 50
            cands.append((n, w, ok, len(area), grows))
        if not cands:
            return None
        good = [c for c in cands if c[2]]
        if good:
            if random.random() < 0.07 and not any(c[4] for c in good):
                n, *_ = random.choice(good)                   # random wiggle
            else:
                n = random.choices([c[0] for c in good], [c[1] for c in good])[0]
        else:
            n = max(cands, key=lambda c: c[3])[0]
        grows = n == food
        body = [n] + body if grows else [n] + body[:-1]
        path.append(n)
        if grows:
            eaten.add(n)
            meals.append((len(path) - 1, n))
            if len(meals) < foods:
                food = pick_food(n, set(body))
                foods_list.append(food)
    if len(meals) < foods:
        return None
    return path, meals, foods_list


def valid(path, grid):
    cols = len(grid)
    for a, b in zip(path, path[1:]):
        if abs(a[0] - b[0]) + abs(a[1] - b[1]) != 1: return False
    for x, y in path[LEAD:]:
        if not (0 <= x < cols and 0 <= y < ROWS): return False
    return True


# ---------------- svg ----------------
def px(c): return X0 + c * P + P // 2
def py(r): return Y0 + r * P + P // 2


def compress(pts):
    out = [pts[0]]
    for i in range(1, len(pts) - 1):
        a, b, c = pts[i - 1], pts[i], pts[i + 1]
        if (b[0] - a[0], b[1] - a[1]) != (c[0] - b[0], c[1] - b[1]):
            out.append(b)
    out.append(pts[-1])
    return out


def discrete(events, initial, D):
    """SMIL discrete animation values from [(time, value), ...]."""
    vals, keys = [initial], [0.0]
    for t, v in sorted(events):
        vals.append(v); keys.append(t / D)
    return (f'<animate attributeName="opacity" calcMode="discrete" dur="{D:.3f}s" '
            f'repeatCount="indefinite" values="{";".join(map(str, vals))}" '
            f'keyTimes="{";".join(f"{k:.6f}" for k in keys)}"/>')


def build_svg(grid, first_dates, path, meals, foods_list):
    cols = len(grid)
    W = cols * P + 2 * X0
    H = Y0 + ROWS * P + 34
    E = len(path) - 1
    TE = E * STEP
    D = TE + 1.5
    eat_t = [s * STEP for s, _ in meals]
    eaten_cells = {c: t for (s, c), t in zip(meals, eat_t)}

    # month labels
    labels = ""
    if first_dates:
        prev = None
        for c, d in enumerate(first_dates):
            m = int(d[5:7])
            if m != prev and c < cols - 2:
                labels += f'<text x="{X0 + c * P}" y="18" font-size="9" fill="#8b0000">{MONTHS[m - 1]}</text>'
            prev = m
    else:
        for i, m in enumerate(MONTHS):
            labels += f'<text x="{X0 + round(i * cols / 12) * P}" y="18" font-size="9" fill="#8b0000">{m}</text>'

    # cells
    cells = ""
    for c in range(cols):
        for r in range(ROWS):
            lvl = grid[c][r]
            x, y = X0 + c * P + 1, Y0 + r * P + 1
            if (c, r) in eaten_cells:
                cells += (f'<rect x="{x}" y="{y}" width="10" height="10" rx="2" fill="{LEVEL_COLORS[0]}"/>'
                          f'<rect x="{x}" y="{y}" width="10" height="10" rx="2" fill="{LEVEL_COLORS[lvl]}">'
                          + discrete([(eaten_cells[(c, r)], 0), (D - 0.25, 1)], 1, D) + '</rect>')
            else:
                cells += f'<rect x="{x}" y="{y}" width="10" height="10" rx="2" fill="{LEVEL_COLORS[lvl]}"/>'

    # food markers
    foods = ""
    for j, (cell, te) in enumerate(zip(foods_list, eat_t)):
        spawn = 0 if j == 0 else eat_t[j - 1]
        ev = [(te, 0)] if j == 0 else [(spawn, 1), (te, 0)]
        x, y = X0 + cell[0] * P, Y0 + cell[1] * P
        foods += (f'<g>{discrete(ev, 1 if j == 0 else 0, D)}'
                  f'<rect x="{x}" y="{y}" width="12" height="12" fill="none" stroke="#ffffff" stroke-width="1">'
                  '<animate attributeName="opacity" values="1;0.2;1" dur="0.5s" repeatCount="indefinite"/></rect>'
                  f'<rect x="{x + 3}" y="{y + 3}" width="6" height="6" fill="#ffffff">'
                  '<animate attributeName="fill" values="#ffffff;#ff3b3b;#ffffff" dur="0.5s" repeatCount="indefinite"/></rect></g>')

    # snake
    total_len = START_LEN + len(meals)
    pts_px = [(px(x), py(y)) for x, y in path]
    blink = [(TE + 0.2, 0), (TE + 0.4, 1), (TE + 0.6, 0), (TE + 0.8, 1), (TE + 1.0, 0)]
    segs = ""
    for i in reversed(range(total_len)):
        sub = compress(pts_px[: E - i + 1])
        d = "M" + " L".join(f"{x} {y}" for x, y in sub)
        a, b = i * STEP / D, E * STEP / D
        if a > 0:
            kp, kt = "0;0;1;1", f"0;{a:.6f};{b:.6f};1"
        else:
            kp, kt = "0;1;1", f"0;{b:.6f};1"
        t = i / max(total_len - 1, 1)
        shade = int(255 - 90 * t)                     # white head -> red tail
        color = SNAKE_HEAD if i == 0 else f"#ff{shade - 70 if shade > 70 else 0:02x}{shade - 70 if shade > 70 else 0:02x}"
        if i >= START_LEN:
            ev = [(eat_t[i - START_LEN], 1)] + blink
            ini = 0
        else:
            ev, ini = blink, 1
        segs += (f'<rect x="-5" y="-5" width="10" height="10" rx="2" fill="{color}" stroke="#000" stroke-width="1">'
                 f'{discrete(ev, ini, D)}'
                 f'<animateMotion dur="{D:.3f}s" repeatCount="indefinite" calcMode="linear" keyPoints="{kp}" '
                 f'keyTimes="{kt}" path="{d}"/></rect>')

    # score + game over
    score = ""
    for s in range(len(meals) + 1):
        ev = []
        if s >= 1: ev.append((eat_t[s - 1], 1))
        if s < len(meals): ev.append((eat_t[s], 0))
        score += (f'<text x="{X0}" y="{H - 8}" font-size="10" fill="#ff2b2b">SCORE {s:02d}'
                  f'{discrete(ev, 1 if s == 0 else 0, D)}</text>')
    over = (f'<text x="{W // 2}" y="{H - 8}" font-size="10" fill="#ffffff" text-anchor="middle">GAME OVER'
            + discrete([(TE + 0.1, 1), (TE + 0.3, 0), (TE + 0.5, 1), (TE + 0.7, 0), (TE + 0.9, 1), (D - 0.25, 0)], 0, D)
            + '</text>')
    lx = W - X0 - 5 * 13 - 60
    legend = (f'<text x="{lx}" y="{H - 8}" font-size="9" fill="#8b0000" text-anchor="end">Less</text>'
              + "".join(f'<rect x="{lx + 6 + i * 13}" y="{H - 17}" width="10" height="10" rx="2" fill="{c}"/>'
                        for i, c in enumerate(LEVEL_COLORS))
              + f'<text x="{lx + 6 + 5 * 13 + 4}" y="{H - 8}" font-size="9" fill="#8b0000">More</text>')

    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="100%">'
            "<style>text{font-family:'Courier New',Courier,monospace;font-weight:700}</style>"
            f'<rect width="{W}" height="{H}" fill="#000"/>{labels}{cells}{foods}{segs}{score}{over}{legend}</svg>')


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "dist/snake.svg"
    user, token = os.environ.get("GITHUB_USER"), os.environ.get("GITHUB_TOKEN")
    grid = dates = None
    if user and token:
        try:
            grid, dates = fetch_grid(user, token)
        except Exception as e:
            print("Could not read contributions, using demo data:", e)
    if grid is None:
        print("Demo mode (no GITHUB_USER / GITHUB_TOKEN)")
        grid, dates = demo_grid()
    for _ in range(50):
        res = simulate(grid)
        if res and valid(res[0], grid):
            break
    else:
        raise SystemExit("could not simulate a game")
    svg = build_svg(grid, dates, *res)
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    open(out, "w", encoding="utf-8").write(svg)
    print(f"wrote {out}: {len(res[0])} steps, {len(res[1])} meals, {len(svg)//1024} KB")


if __name__ == "__main__":
    main()