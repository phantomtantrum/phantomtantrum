"""Renders assets/stats.svg and assets/langs.svg from the GitHub GraphQL API.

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
      contributionCalendar { totalContributions }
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
    return {
        "contrib": u["contributionsCollection"]["contributionCalendar"]["totalContributions"],
        "repos": u["repositories"]["totalCount"],
        "stars": sum(r["stargazerCount"] for r in u["repositories"]["nodes"]),
        "followers": u["followers"]["totalCount"],
        "langs": sorted(langs.items(), key=lambda kv: -kv[1]),
    }


def frame(w: int, h: int, title: str, body: str) -> str:
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{escape(title)}">
  <style>text {{ font-family: {MONO}; }}</style>
  <rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="14" fill="{BG}" stroke="{LINE}"/>
  <text x="36" y="48" font-size="18" fill="{DIM}">$ {escape(title)}</text>
  <line x1="1" y1="70" x2="{w - 1}" y2="70" stroke="{LINE}"/>
{body}
</svg>
"""


def fmt(n) -> str:
    if n is None:
        return "···"
    return f"{n / 1000:.1f}k" if n >= 10000 else f"{n:,}".replace(",", " ")


def stats_svg(d: dict | None) -> str:
    w, h = 1200, 230
    items = [("contributions", "last 12 months", d and d["contrib"]),
             ("public repos", "owned, no forks", d and d["repos"]),
             ("stars", "across public repos", d and d["stars"]),
             ("followers", "on github", d and d["followers"])]
    col = (w - 72) / len(items)
    body = []
    for i, (label, sub, val) in enumerate(items):
        x = 36 + i * col
        if i:
            body.append(f'  <line x1="{x - 18:.0f}" y1="98" x2="{x - 18:.0f}" y2="200" stroke="{LINE}"/>')
        body.append(f'  <text x="{x:.0f}" y="150" font-size="52" font-weight="700" fill="{TEXT}" letter-spacing="-1">{fmt(val)}</text>')
        body.append(f'  <text x="{x:.0f}" y="182" font-size="18" fill="{MUTED}">{label}</text>')
        body.append(f'  <text x="{x:.0f}" y="205" font-size="14" fill="{DIM}">{sub}</text>')
    title = "phantom stats --year" if d else "phantom stats --year   # syncing…"
    return frame(w, h, title, "\n".join(body))


def langs_svg(d: dict | None) -> str:
    w, h = 1200, 300
    body = []
    langs = (d or {}).get("langs") or []
    total = sum(s for _, s in langs) or 1
    top = langs[:5]
    rest = total - sum(s for _, s in top)
    if rest > 0 and len(langs) > 5:
        top.append(("other", rest))
    bx, by, bw, bh = 36, 100, w - 72, 18
    body.append(f'  <rect x="{bx}" y="{by}" width="{bw}" height="{bh}" rx="9" fill="#18181b"/>')
    body.append(f'  <clipPath id="bar"><rect x="{bx}" y="{by}" width="{bw}" height="{bh}" rx="9"/></clipPath>')
    x = bx
    for i, (name, size) in enumerate(top):
        seg = bw * size / total
        body.append(f'  <rect x="{x:.1f}" y="{by}" width="{seg:.1f}" height="{bh}" fill="{SHADES[i]}" clip-path="url(#bar)"/>')
        x += seg
    if not top:
        body.append(f'  <text x="{bx}" y="175" font-size="18" fill="{DIM}">waiting for the first sync…</text>')
    for i, (name, size) in enumerate(top):
        cx = 36 + (i % 3) * ((w - 72) / 3)
        cy = 172 + (i // 3) * 64
        pct = 100 * size / total
        body.append(f'  <rect x="{cx:.0f}" y="{cy - 15}" width="16" height="16" rx="4" fill="{SHADES[i]}"/>')
        body.append(f'  <text x="{cx + 30:.0f}" y="{cy}" font-size="22" fill="{TEXT}">{escape(name.lower())}</text>')
        body.append(f'  <text x="{cx + 30:.0f}" y="{cy + 26}" font-size="16" fill="{MUTED}">{pct:.1f}%</text>')
    return frame(w, h, "phantom langs --top", "\n".join(body))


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
    print("stats: rendered", "placeholders" if data is None else json.dumps({k: v for k, v in data.items() if k != "langs"}))


if __name__ == "__main__":
    main()
