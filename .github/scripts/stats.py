"""Renders assets/stats.svg, assets/langs.svg and assets/graph.svg from the GitHub GraphQL API.

Runs in GitHub Actions with GITHUB_TOKEN. No third-party services: the images
are plain files in this repository, so they never show as broken.
Usage: python stats.py            # fetch + render
       python stats.py --pending  # render "syncing" placeholders
"""
import json
import os
import sys
import urllib.request
from xml.sax.saxutils import escape

USER = os.environ.get("GH_USER", "phantomtantrum")
OUT = os.path.join(os.path.dirname(__file__), "..", "..", "assets")
MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,'Liberation Mono',monospace"
BG, LINE, TEXT, MUTED, DIM = "#0a0a0a", "#27272a", "#fafafa", "#a1a1aa", "#52525b"
SHADES = ["#fafafa", "#d4d4d8", "#a1a1aa", "#71717a", "#52525b", "#3f3f46"]
SKIP_LANGS = {"Jupyter Notebook"}

QUERY = """
query($login: String!) {
  user(login: $login) {
    followers { totalCount }
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { contributionLevel date } }
      }
    }
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
      totalCount
      nodes {
        stargazerCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name } }
        }
      }
    }
  }
}"""


def fetch() -> dict:
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": USER}}).encode(),
        headers={"Authorization": f"bearer {os.environ['GITHUB_TOKEN']}",
                 "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        body = json.load(r)
    if "errors" in body:
        raise RuntimeError(body["errors"])
    u = body["data"]["user"]
    langs: dict[str, int] = {}
    for repo in u["repositories"]["nodes"]:
        for e in repo["languages"]["edges"]:
            name = e["node"]["name"]
            if name not in SKIP_LANGS:
                langs[name] = langs.get(name, 0) + e["size"]
    cal = u["contributionsCollection"]["contributionCalendar"]
    return {
        "weeks": [[d["contributionLevel"] for d in w["contributionDays"]] for w in cal["weeks"]],
        "first_day": cal["weeks"][0]["contributionDays"][0]["date"],
        "contrib": cal["totalContributions"],
        "repos": u["repositories"]["totalCount"],
        "stars": sum(r["stargazerCount"] for r in u["repositories"]["nodes"]),
        "followers": u["followers"]["totalCount"],
        "langs": sorted(langs.items(), key=lambda kv: -kv[1]),
    }


def frame(w: int, h: int, title: str, body: str) -> str:
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{escape(title)}">
  <style>text {{ font-family: {MONO}; }}</style>
  <rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="14" fill="{BG}" stroke="{LINE}"/>
  <text x="40" y="56" font-size="26" fill="{DIM}">$ {escape(title)}</text>
  <line x1="1" y1="86" x2="{w - 1}" y2="86" stroke="{LINE}"/>
{body}
</svg>
"""


def fmt(n) -> str:
    if n is None:
        return "···"
    return f"{n / 1000:.1f}k" if n >= 10000 else f"{n:,}".replace(",", " ")


def stats_svg(d: dict | None) -> str:
    w, h = 1200, 420
    items = [("contributions", "last 12 months", d and d["contrib"]),
             ("public repos", "owned, no forks", d and d["repos"]),
             ("stars", "across public repos", d and d["stars"]),
             ("followers", "on github", d and d["followers"])]
    body = [f'  <line x1="{w / 2}" y1="110" x2="{w / 2}" y2="{h - 24}" stroke="{LINE}"/>',
            f'  <line x1="40" y1="{(h + 86) / 2:.0f}" x2="{w - 40}" y2="{(h + 86) / 2:.0f}" stroke="{LINE}"/>']
    for i, (label, sub, val) in enumerate(items):
        x = 48 + (i % 2) * (w / 2)
        y = 86 + (i // 2) * ((h - 86) / 2)
        body.append(f'  <text x="{x:.0f}" y="{y + 82:.0f}" font-size="72" font-weight="700" fill="{TEXT}" letter-spacing="-2">{fmt(val)}</text>')
        body.append(f'  <text x="{x:.0f}" y="{y + 122:.0f}" font-size="30" fill="{MUTED}">{label}</text>')

    title = "phantom stats --year" if d else "phantom stats --year  # syncing…"
    return frame(w, h, title, "\n".join(b for b in body if b))


def langs_svg(d: dict | None) -> str:
    langs = (d or {}).get("langs") or []
    total = sum(sz for _, sz in langs) or 1
    top = langs[:5]
    rest = total - sum(sz for _, sz in top)
    if rest > 0 and len(langs) > 5:
        top.append(("other", rest))
    rows = max(1, (len(top) + 1) // 2)
    w, h = 1200, 190 + rows * 78
    bx, by, bw, bh = 40, 116, w - 80, 26
    body = [f'  <clipPath id="bar"><rect x="{bx}" y="{by}" width="{bw}" height="{bh}" rx="13"/></clipPath>',
            f'  <rect x="{bx}" y="{by}" width="{bw}" height="{bh}" rx="13" fill="#18181b"/>']
    x = bx
    for i, (_, size) in enumerate(top):
        seg = bw * size / total
        body.append(f'  <rect x="{x:.1f}" y="{by}" width="{seg:.1f}" height="{bh}" fill="{SHADES[i]}" clip-path="url(#bar)"/>')
        x += seg
    if not top:
        body.append(f'  <text x="{bx}" y="{by + 100}" font-size="28" fill="{DIM}">waiting for the first sync…</text>')
    for i, (name, size) in enumerate(top):
        cx = 40 + (i % 2) * (w / 2)
        cy = by + 96 + (i // 2) * 78
        body.append(f'  <rect x="{cx:.0f}" y="{cy - 24}" width="26" height="26" rx="6" fill="{SHADES[i]}"/>')
        body.append(f'  <text x="{cx + 44:.0f}" y="{cy}" font-size="34" fill="{TEXT}">{escape(name.lower())}</text>')
        body.append(f'  <text x="{cx + w / 2 - 80:.0f}" y="{cy}" font-size="30" fill="{MUTED}" text-anchor="end">{100 * size / total:.1f}%</text>')
    return frame(w, h, "phantom langs --top", "\n".join(body))


LEVELS = {"NONE": "#18181b", "FIRST_QUARTILE": "#3f3f46", "SECOND_QUARTILE": "#71717a",
          "THIRD_QUARTILE": "#a1a1aa", "FOURTH_QUARTILE": "#fafafa"}
MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()


def graph_svg(d: dict | None) -> str:
    """Static contribution heatmap: renders the same in browsers and the mobile app."""
    weeks = (d or {}).get("weeks") or [["NONE"] * 7 for _ in range(53)]
    w = 1200
    cell, gap = 17, 4
    step = cell + gap
    gx = (w - len(weeks) * step + gap) / 2
    gy = 150
    h = gy + 7 * step + 76
    body = []
    if d:
        import datetime as dt
        day = dt.date.fromisoformat(d["first_day"])
        last = None
        for i in range(len(weeks)):
            m = (day + dt.timedelta(weeks=i)).month
            if m != last and i < len(weeks) - 2:
                body.append(f'  <text x="{gx + i * step:.0f}" y="{gy - 16}" font-size="20" fill="{DIM}">{MONTHS[m - 1]}</text>')
                last = m
    for i, week in enumerate(weeks):
        for j, lvl in enumerate(week):
            body.append(f'  <rect x="{gx + i * step:.0f}" y="{gy + j * step}" width="{cell}" height="{cell}" rx="4" fill="{LEVELS.get(lvl, LEVELS["NONE"])}"/>')
    ly = gy + 7 * step + 38
    body.append(f'  <text x="{w - 40 - 5 * step - 70:.0f}" y="{ly + 14}" font-size="20" fill="{DIM}" text-anchor="end">less</text>')
    for k, col in enumerate(LEVELS.values()):
        body.append(f'  <rect x="{w - 40 - (5 - k) * step - 50:.0f}" y="{ly}" width="{cell}" height="{cell}" rx="4" fill="{col}"/>')
    body.append(f'  <text x="{w - 40:.0f}" y="{ly + 14}" font-size="20" fill="{DIM}" text-anchor="end">more</text>')
    title = "phantom log --graph" if d else "phantom log --graph  # syncing…"
    return frame(w, h, title, "\n".join(body))


def write(name: str, svg: str) -> None:
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, name), "w", encoding="utf-8") as f:
        f.write(svg)


def main() -> None:
    if "--pending" in sys.argv:
        data = None
    else:
        try:
            data = fetch()
        except Exception as exc:  # keep the last good images on any failure
            print(f"stats: fetch failed, keeping existing images: {exc}", file=sys.stderr)
            return
    write("stats.svg", stats_svg(data))
    write("langs.svg", langs_svg(data))
    write("graph.svg", graph_svg(data))
    print("stats: rendered", "placeholders" if data is None else json.dumps({k: v for k, v in data.items() if k not in ("langs", "weeks")}))


if __name__ == "__main__":
    main()
