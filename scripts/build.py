"""Draws the profile cards and README from live GitHub data. Standard library only.

  GITHUB_TOKEN=... python scripts/build.py          use live data
  python scripts/build.py --data saved.json         use a saved API response
"""
import base64, datetime as dt, hashlib, json, mimetypes, os, pathlib, re, sys, tarfile, textwrap, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
from html import escape

ROOT = pathlib.Path(__file__).resolve().parent.parent
CFG = json.loads((ROOT / "profile.json").read_text("utf-8"))
USER = os.environ.get("GITHUB_REPOSITORY_OWNER", "niravgill4")
CARDS = ROOT / "cards"
FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI Variable Display','Segoe UI',Inter,Roboto,Helvetica,Arial,sans-serif"
THEMES = {
    "light": dict(ink="#1d1d1f", soft="#6e6e73", tile="#f5f5f7", accent="#0071e3", track="#e3e3e8", mono="#1d1d1f", monoink="#fff",
                  edge="none", heat=["#e3e3e8", "#a9cff7", "#5ba6f0", "#0071e3", "#004488"]),
    "dark": dict(ink="#f5f5f7", soft="#a1a1a6", tile="#161b22", accent="#2f8ff5", track="#2a313a", mono="#f5f5f7", monoink="#1d1d1f",
                 edge="#30363d", heat=["#252c35", "#0f3f73", "#1766b8", "#2f8ff5", "#9accff"]),
}
QUERY = """query($u:String!){user(login:$u){
 repositories(first:100,ownerAffiliations:OWNER,isFork:false,privacy:PUBLIC,orderBy:{field:PUSHED_AT,direction:DESC}){nodes{
  name description isArchived pushedAt primaryLanguage{name} languages(first:20,orderBy:{field:SIZE,direction:DESC}){edges{size node{name}}}}}
 contributionsCollection{totalCommitContributions totalPullRequestContributions
  contributionCalendar{totalContributions weeks{contributionDays{date weekday contributionCount}}}}}}"""


def fetch():
    if "--data" in sys.argv:
        body = json.loads(pathlib.Path(sys.argv[sys.argv.index("--data") + 1]).read_text("utf-8"))
    else:
        req = urllib.request.Request("https://api.github.com/graphql", json.dumps({"query": QUERY, "variables": {"u": USER}}).encode(),
                                     {"Authorization": "bearer " + os.environ["GITHUB_TOKEN"], "User-Agent": "profile-build"})
        body = json.load(urllib.request.urlopen(req, timeout=30))
    if body.get("errors") or not (body.get("data") or {}).get("user"):
        sys.exit(f"GitHub returned no usable data: {body.get('errors')}")
    return body["data"]["user"]


CODE = set("""py pyi rs ts tsx js jsx mjs cjs vue svelte astro css scss sass less html sql sh bash ps1 bat c h cc cpp cxx hpp cs java kt
 kts swift go rb php lua r jl m mm dart scala ex exs hs ml zig sol glsl wgsl hlsl cu cl asm proto graphql tf blood""".split())
# Other people's packages, build output and generated files are not counted.
SKIP = re.compile(r"(^|/)(node_modules|vendor|third_party|dist|build|out|target|\.next|\.agents|\.claude|__pycache__|coverage|generated)/"
                  r"|\.min\.(js|css)$|\.d\.ts$|\.generated\.|(^|/)[^/]*bundle[^/]*\.js$", re.I)


def current_name(name, live):
    """The name a repo has now. GitHub redirects old names, so settings survive a rename."""
    if name in live:
        return name
    req = urllib.request.Request(f"https://api.github.com/repos/{USER}/{name}")
    if os.environ.get("GITHUB_TOKEN"):
        req.add_header("Authorization", "Bearer " + os.environ["GITHUB_TOKEN"])
    try:
        return json.load(urllib.request.urlopen(req, timeout=30))["name"]
    except urllib.error.HTTPError as e:
        if e.code == 404:  # deleted or private
            return name
        raise


def count_lines(repo):
    """Non-blank lines in a repo's source files, read from its default branch."""
    url = f"https://codeload.github.com/{USER}/{repo}/tar.gz/HEAD"
    found = {}
    with urllib.request.urlopen(url, timeout=60) as res, tarfile.open(fileobj=res, mode="r|gz") as tar:
        for m in tar:
            path = m.name.partition("/")[2]
            if m.isfile() and path.rpartition(".")[2].lower() in CODE and not SKIP.search(path):
                data = tar.extractfile(m).read()
                if b"\0" not in data[:8000]:
                    found[path] = sum(1 for line in data.splitlines() if line.strip())
    return found


def text(x, y, s, size, fill, weight=400, anchor="middle", track=0.0):
    return (f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" fill="{fill}" text-anchor="{anchor}" '
            f'letter-spacing="{track * size:.2f}">{escape(str(s))}</text>')


def svg(w, h, body, tile=None, x=0, tw=None):
    bg = f'<rect x="{x}" width="{tw or w}" height="{h}" rx="28" fill="{tile}"/>' if tile else ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{w}" height="{h}" '
            f'viewBox="0 0 {w} {h}" font-family="{FONT}">{bg}{body}</svg>')


def half(h, body, t, right):
    """A 404px card in a 412px image, so two sit side by side with an even gap."""
    x = 8 if right else 0
    return svg(412, h, f'<g transform="translate({x})">{body}</g>', t["tile"], x, 404)


def data_uri(path):
    p = ROOT / path
    return f"data:{mimetypes.guess_type(p.name)[0]};base64,{base64.b64encode(p.read_bytes()).decode()}"


def hero(t, line):
    return svg(828, 220, text(414, 118, CFG["name"], 76, t["ink"], 600, track=-.035) + text(414, 172, line, 24, t["soft"], track=-.01))


def stats(t, items):
    b = text(36, 56, "Past year", 24, t["ink"], 600, "start", -.02)
    for i, (n, label) in enumerate(items):
        x, y = 36 + i % 2 * 176, 140 + i // 2 * 112
        b += text(x, y, f"{n:,}", 52, t["ink"], 600, "start", -.035) + text(x + 2, y + 28, label, 16, t["soft"], anchor="start")
    return half(310, b, t, False)


def languages(t, langs):
    b = text(36, 56, "Languages", 24, t["ink"], 600, "start", -.02)
    for i, (n, share) in enumerate(langs):
        y = 98 + i * 40
        b += text(36, y, n, 16, t["ink"], anchor="start") + text(368, y, pct(share), 16, t["soft"], anchor="end")
        b += f'<rect x="36" y="{y + 9}" width="332" height="6" rx="3" fill="{t["track"]}"/><rect x="36" y="{y + 9}" width="{max(6, 332 * share):.1f}" height="6" rx="3" fill="{t["accent"]}"/>'
    return half(310, b, t, True)


def pct(v):
    return "<1%" if v < .01 else f"{v * 100:.0f}%"


def heatmap(t, cal):
    weeks = cal["weeks"][-53:]
    counts = sorted(d["contributionCount"] for w in weeks for d in w["contributionDays"] if d["contributionCount"])
    cuts = [counts[int(len(counts) * q)] for q in (.25, .5, .75)] if counts else [1, 1, 1]
    n = cal["totalContributions"]
    b = text(36, 56, "Contributions", 24, t["ink"], 600, "start", -.02) + text(792, 56, f"{n:,} in the past year", 16, t["soft"], anchor="end")
    step, size, last, last_x = 756 / 53, 11.2, None, -99
    for i, w in enumerate(weeks):
        x = 36 + i * step
        m = dt.date.fromisoformat(w["contributionDays"][0]["date"])
        if m.month != last and x - last_x > 40 and i < 51:
            if last is not None or m.day <= 14:
                b += text(f"{x:.1f}", 96, m.strftime("%b"), 14, t["soft"], anchor="start"); last_x = x
        last = m.month
        for d in w["contributionDays"]:
            c = d["contributionCount"]
            lvl = 0 if not c else 1 + sum(c > q for q in cuts)
            b += f'<rect x="{x:.1f}" y="{108 + d["weekday"] * step:.1f}" width="{size}" height="{size}" rx="3" fill="{t["heat"][lvl]}"/>'
    b += text(676, 240, "Less", 14, t["soft"], anchor="end")
    b += "".join(f'<rect x="{684 + i * 14.3:.1f}" y="229" width="{size}" height="{size}" rx="3" fill="{c}"/>' for i, c in enumerate(t["heat"]))
    return svg(828, 268, b + text(792, 240, "More", 14, t["soft"], anchor="end"), t["tile"])


def featured(t, p):
    b = text(414, 98, p["title"], 52, t["ink"], 600, track=-.03) + text(414, 140, p["tagline"], 21, t["soft"], track=-.01)
    b += ('<defs><clipPath id="s"><path d="M64 560V200a14 14 0 0 1 14-14h672a14 14 0 0 1 14 14v360z"/></clipPath>'
          '<filter id="f" x="-20%" y="-20%" width="140%" height="140%"><feGaussianBlur stdDeviation="22"/></filter>'
          '<clipPath id="c"><rect width="828" height="560" rx="28"/></clipPath></defs>')
    b += '<g clip-path="url(#c)"><rect x="72" y="206" width="684" height="360" rx="14" opacity=".28" filter="url(#f)"/></g>'
    b += f'<image x="64" y="186" width="700" height="374" preserveAspectRatio="xMidYMin slice" clip-path="url(#s)" xlink:href="{data_uri(p["screenshot"])}"/>'
    b += f'<path d="M64 560V200a14 14 0 0 1 14-14h672a14 14 0 0 1 14 14v360" fill="none" stroke="{t["edge"]}"/>'
    return svg(828, 560, b, t["tile"])


def project(t, p, right, wide):
    cx = 414 if wide else 202
    lines = textwrap.wrap(p["tagline"], 60 if wide else 32)
    if len(lines) > 2:
        lines = [lines[0], textwrap.shorten(" ".join(lines[1:]), 60 if wide else 32, placeholder="…")]
    b = text(cx, 76, p["title"], 34 if len(p["title"]) < 20 else 24, t["ink"], 600, track=-.025)
    b += "".join(text(cx, 110 + i * 24, s, 17, t["soft"]) for i, s in enumerate(lines))
    y = 178
    if p.get("icon"):
        b += f'<image x="{cx - 68}" y="{y}" width="136" height="136" xlink:href="{data_uri(p["icon"])}"/>'
    else:
        b += f'<rect x="{cx - 63}" y="{y + 5}" width="126" height="126" rx="30" fill="{t["mono"]}"/>' + text(cx, y + 91, p["title"][0].upper(), 64, t["monoink"], 600)
    b += text(cx, 350, p["language"], 14, t["soft"])
    return svg(828, 380, b, t["tile"]) if wide else half(380, b, t, right)


def main():
    u = fetch()
    cc, cal = u["contributionsCollection"], u["contributionsCollection"]["contributionCalendar"]
    live = {r["name"] for r in u["repositories"]["nodes"]}
    CFG["hide"] = [current_name(n, live) for n in CFG["hide"]]
    CFG["projects"] = {current_name(n, live): o for n, o in CFG["projects"].items()}
    repos = [r for r in u["repositories"]["nodes"] if r["name"] != USER and r["name"] not in CFG["hide"]]
    size = {}
    for r in repos:
        for e in r["languages"]["edges"]:
            size[e["node"]["name"]] = size.get(e["node"]["name"], 0) + e["size"]
    total = sum(size.values()) or 1
    ranked = sorted(((k, v / total) for k, v in size.items()), key=lambda kv: -kv[1])
    langs = ranked[:5] if len(ranked) < 6 else ranked[:4] + [("Other", sum(v for _, v in ranked[4:]))]

    since = max(d["date"] for w in cal["weeks"] for d in w["contributionDays"])
    since = str(dt.date.fromisoformat(since) - dt.timedelta(days=365))
    items = [(cal["totalContributions"], "Contributions"), (cc["totalCommitContributions"], "Commits"),
             (cc["totalPullRequestContributions"], "Pull requests"), (sum(r["pushedAt"] >= since for r in repos), "Active projects")]

    order = list(CFG["projects"])
    projects = []
    for r in sorted((r for r in repos if not r["isArchived"]), key=lambda r: order.index(r["name"]) if r["name"] in order else len(order)):
        o = CFG["projects"].get(r["name"], {})
        projects.append({"repo": r["name"], "title": r["name"], "tagline": r["description"] or "", "language": (r["primaryLanguage"] or {}).get("name", ""), **o})
    big = [p for p in projects if p.get("screenshot")]
    small = [p for p in projects if not p.get("screenshot")]

    CARDS.mkdir(exist_ok=True)
    made = set()
    def card(name, alt, draw, width=828, link=None):
        url = {}  # the file name changes with the picture, so GitHub never shows an old cached copy
        for theme, t in THEMES.items():
            body = draw(t)
            f = CARDS / f"{name}-{theme}-{hashlib.sha256(body.encode()).hexdigest()[:10]}.svg"; made.add(f.name)
            f.write_text(body, "utf-8", newline="\n")
            url[theme] = f"cards/{f.name}"
        pic = (f'<picture><source media="(prefers-color-scheme: dark)" srcset="{url["dark"]}">'
               f'<img src="{url["light"]}" width="{width}" alt="{escape(alt)}"></picture>')
        return f'<a href="https://github.com/{USER}/{link}">{pic}</a>' if link else pic

    with ThreadPoolExecutor(4) as pool:
        names = [r["name"] for r in repos if r["languages"]["edges"]]
        per_repo = dict(zip(names, pool.map(count_lines, names)))
    lines = f'{sum(sum(f.values()) for f in per_repo.values()):,} lines of code'
    rows = [card("hero", f'{CFG["name"]}. {lines}.', lambda t: hero(t, lines))]
    rows.append(card("stats", "Past year: " + ", ".join(f"{n} {l.lower()}" for n, l in items), lambda t: stats(t, items), 412) + "\n  " +
                card("languages", "Languages: " + ", ".join(f"{k} {pct(v)}" for k, v in langs), lambda t: languages(t, langs), 412))
    rows.append(card("contributions", f'{cal["totalContributions"]} contributions in the past year', lambda t: heatmap(t, cal)))
    for p in big:
        rows.append(card("project-" + p["repo"], f'{p["title"]}. {p["tagline"]}', lambda t: featured(t, p), link=p["repo"]))
    for i in range(0, len(small), 2):
        pair = small[i:i + 2]; wide = len(pair) == 1
        rows.append("\n  ".join(card("project-" + p["repo"], f'{p["title"]}. {p["tagline"]}', lambda t: project(t, p, j == 1, wide), 828 if wide else 412, p["repo"])
                                for j, p in enumerate(pair)))
    rows += [escape(CFG["footer"]), f'<sub>{CFG["credits"]}</sub>']
    (ROOT / "README.md").write_text("<!-- Made by scripts/build.py. Edit profile.json instead. -->\n" +
                                    "\n\n".join(f'<p align="center">\n  {r}\n</p>' for r in rows) + "\n", "utf-8", newline="\n")
    for f in CARDS.glob("*-*.svg"):  # old versions, and cards of repos that are gone or hidden
        if f.name not in made:
            f.unlink()
    print(f"{len(made)} cards, {len(projects)} projects")


if __name__ == "__main__":
    main()
