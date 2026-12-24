#!/usr/bin/env python3
"""Sync the rubric from the Google Sheet export into the website.

The Google Sheet is the master copy until v1.0. This script takes a CSV of the
Sheet's Credits tab and:

  1. writes rubric/credits.csv with only the public columns (the internal
     "Comments" column, and any column not on the allowlist, is dropped),
  2. updates the rubric in index.html (the DATA object, the prerendered pillar
     tables and the prerequisite count),
  3. generates the rubric pages: rubric/index.html and one page per credit at
     rubric/<id>/index.html, each with a comment box.

Usage:
  python3 scripts/rubric_sync.py --csv path-or-URL-of-Credits-export.csv
  python3 scripts/rubric_sync.py            # rebuild from rubric/credits.csv

Standard library only. Run from anywhere; paths are relative to the repo root.
"""
import argparse
import csv
import io
import json
import os
import re
import shutil
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INDEX = os.path.join(ROOT, "index.html")
RUBRIC_DIR = os.path.join(ROOT, "rubric")
CREDITS_CSV = os.path.join(RUBRIC_DIR, "credits.csv")
CONFIG = os.path.join(RUBRIC_DIR, "config.json")
REPO = "rebexcodex/commongroundcompute"
SITE = "https://commongroundcompute.org"

# Public columns, in order. Anything else in the export (such as "Comments",
# which holds internal notes) is never written to the repo.
COLUMNS = [
    ("ID", "id"),
    ("Pillar", "pillar"),
    ("Focus area", "area"),
    ("Credit", "name"),
    ("Type", "type"),
    ("Max points", "max_points"),
    ("Intent (plain language)", "intent"),
    ("Requirement and thresholds", "requirement"),
    ("Metric", "metric"),
    ("Verification", "verification"),
    ("Reference standard", "reference"),
    ("Status", "status"),
    ("Intended reviewers", "reviewers"),
    ("Open questions for reviewers", "questions"),
]
NEVER_PUBLISH = {"comments"}
PILLAR_KEYS = {"people": "people", "place": "place", "purpose": "purpose", "common ground": "center"}
PILLAR_ORDER = ["people", "place", "purpose", "center"]
PILLAR_SLUG = {"people": "people", "place": "place", "purpose": "purpose", "center": "common-ground"}


def fail(msg):
    sys.exit("rubric_sync: " + msg)


def esc(s):
    # Same escaping as the homepage's esc() helper
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def slug(cid):
    return cid.lower()


def credit_url(cid):
    return "/rubric/" + slug(cid) + "/"


# ---------------------------------------------------------------- read input

def read_csv(src):
    if re.match(r"https?://", src):
        req = urllib.request.Request(src, headers={"User-Agent": "rubric-sync"})
        with urllib.request.urlopen(req, timeout=60) as r:
            text = r.read().decode("utf-8-sig")
    else:
        with open(src, encoding="utf-8-sig") as f:
            text = f.read()
    rows = list(csv.reader(io.StringIO(text)))
    if not rows:
        fail("the CSV is empty")
    header = [h.strip() for h in rows[0]]
    idx = {h.lower(): i for i, h in enumerate(header)}
    missing = [h for h, _ in COLUMNS if h.lower() not in idx]
    if missing:
        fail("the CSV is missing columns: " + ", ".join(missing) +
             ". Export the Credits tab (File > Download > CSV) or the public export tab.")
    out = []
    for r in rows[1:]:
        r = r + [""] * (len(header) - len(r))
        rec = {key: r[idx[h.lower()]].strip() for h, key in COLUMNS}
        if not rec["id"]:
            continue
        out.append(rec)
    return out


def write_public_csv(records):
    os.makedirs(RUBRIC_DIR, exist_ok=True)
    with open(CREDITS_CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow([h for h, _ in COLUMNS])
        for rec in records:
            w.writerow([rec[k] for _, k in COLUMNS])


def to_credits(records):
    credits, seen = [], set()
    for rec in records:
        cid = rec["id"]
        if cid in seen:
            fail("duplicate credit ID " + cid)
        seen.add(cid)
        pkey = PILLAR_KEYS.get(rec["pillar"].lower())
        if not pkey:
            fail(f"{cid}: unknown pillar {rec['pillar']!r}")
        mp = rec["max_points"]
        if rec["type"].lower() == "prerequisite" or mp.lower() == "required":
            points = 0
        else:
            try:
                points = int(float(mp))
            except ValueError:
                fail(f"{cid}: max points {mp!r} is not a number")
        questions = [re.sub(r"^\s*[*\-•]\s*", "", q).strip()
                     for q in rec["questions"].splitlines() if q.strip()]
        credits.append({
            "id": cid, "pillar": pkey, "area": rec["area"], "name": rec["name"],
            "points": points, "intent": rec["intent"], "requirement": rec["requirement"],
            "metric": rec["metric"], "verification": rec["verification"],
            "reference": rec["reference"],
            # Extra fields used only by the rubric pages
            "_status": rec["status"], "_reviewers": rec["reviewers"], "_questions": questions,
        })
    return credits


# ---------------------------------------------------------------- homepage

def load_data(page):
    m = re.search(r"const DATA = (\{.*?\});\n", page)
    if not m:
        fail("could not find `const DATA = {...};` in index.html")
    return m, json.loads(m.group(1))


def pillar_html(p, credits):
    """Same markup the homepage's renderPillars() builds, for the prerendered copy."""
    areas = []
    for c in credits:
        if c["area"] not in areas:
            areas.append(c["area"])
    rows = ""
    for a in areas:
        rows += f'<tr class="area-row"><td colspan="4">{esc(a)}</td></tr>'
        for c in [c for c in credits if c["area"] == a]:
            pts = f"<b>{c['points']}</b>" if c["points"] else '<span class="req-pill">Required</span>'
            rows += (f'<tr><td class="cid"><a href="{credit_url(c["id"])}">{esc(c["id"])}</a></td>'
                     f'<td><div class="cname">{esc(c["name"])}</div><div class="cintent">{esc(c["intent"])}</div></td>'
                     f'<td class="creq">{esc(c["requirement"])}<div class="cmet" style="margin-top:6px">Measured as: {esc(c["metric"])}</div></td>'
                     f'<td class="num">{pts}</td></tr>')
    n_req = sum(1 for c in credits if c["points"] == 0)
    label = f"all {len(credits)} credits" + (f" ({n_req} required)" if n_req else "")
    k = p["key"]
    return (f'<div class="pillar" id="pillar-{k}" style="--pc: var(--{k}); --pci: var(--{k}-ink); --pct: var(--{k}-tint);">'
            f'<div class="pillar-head"><div><h3 style="font-size:clamp(30px,3.6vw,40px);font-weight:800"><span class="dot" aria-hidden="true"></span>{esc(p["name"])}</h3>'
            f'<div class="q">{esc(p["question"])}</div></div><div class="pts">{p["points"]}<small>points</small></div></div>'
            f'<p class="sum">{esc(p["summary"])}</p><details class="ctoggle"><summary><span class="show-label">Show {label}</span>'
            f'<span class="hide-label">Hide {label}</span></summary><div class="credits"><table><thead><tr><th>ID</th><th style="width:28%">Credit</th>'
            f'<th>Requirement</th><th class="num">Points</th></tr></thead><tbody>{rows}</tbody></table></div></details></div>')


def update_homepage(credits, warnings):
    with open(INDEX, encoding="utf-8") as f:
        page = f.read()
    m, data = load_data(page)
    ids = {c["id"] for c in credits}

    public = [{k: v for k, v in c.items() if not k.startswith("_")} for c in credits]
    data["credits"] = public
    page = page[:m.start(1)] + json.dumps(data, ensure_ascii=False) + page[m.end(1):]

    # Prerendered pillars (shown before the script runs, and to search engines)
    pillars = "".join(pillar_html(p, [c for c in credits if c["pillar"] == p["key"]]) for p in data["pillars"])
    page, n = re.subn(r'(<div id="pillars"[^>]*>).*?(</div>\n  </div>\n</section>)',
                      lambda mm: mm.group(1) + pillars + mm.group(2), page, count=1, flags=re.S)
    if n != 1:
        fail("could not find the prerendered pillars block in index.html")
    prereqs = sum(1 for c in credits if c["points"] == 0)
    page = re.sub(r'(id="prereqCount">)\d+(<)', lambda mm: f"{mm.group(1)}{prereqs}{mm.group(2)}", page, count=1)

    # Credit IDs cited in the "Where recent law already agrees" table become links
    def link_ids(mm):
        cells = re.sub(r"<[^>]+>", "", mm.group(2))
        out = []
        for cid in [s.strip() for s in cells.split(",") if s.strip()]:
            if cid not in ids:
                warnings.append(f"law table cites {cid}, which is not in the Sheet")
                out.append(esc(cid))
            else:
                out.append(f'<a href="{credit_url(cid)}">{esc(cid)}</a>')
        return mm.group(1) + ", ".join(out) + mm.group(3)
    page = re.sub(r'(<td class="cid">)((?:(?!</td>).)*)(</td></tr>)', link_ids, page)

    # Checks against the homepage's own numbers
    for p in data["pillars"]:
        total = sum(c["points"] for c in credits if c["pillar"] == p["key"])
        if total != p["points"]:
            warnings.append(f"{p['name']} credits add up to {total} points, but the site says {p['points']}")
    for s in data.get("scenarios", []):
        for cid in s["scores"]:
            if cid not in ids:
                warnings.append(f"example '{s['name']}' scores {cid}, which is not in the Sheet")
        for c in credits:
            if c["points"] and c["id"] not in s["scores"]:
                warnings.append(f"example '{s['name']}' has no score for {c['id']}")
            elif c["points"] and s["scores"].get(c["id"], 0) > c["points"]:
                warnings.append(f"example '{s['name']}' scores {c['id']} above its max of {c['points']}")

    with open(INDEX, "w", encoding="utf-8") as f:
        f.write(page)
    return page, data


# ---------------------------------------------------------------- rubric pages

EXTRA_CSS = """
/* Rubric pages */
.crumbs { font-size: 14px; color: var(--muted); display: flex; flex-wrap: wrap; gap: 4px 8px; }
.crumbs a { color: var(--muted); }
.rhero { padding: clamp(28px, 4.5vw, 48px) 0 clamp(28px, 4vw, 40px); }
.rhero h1 { font-size: clamp(36px, 5vw, 56px); font-weight: 800; line-height: 1.05; margin-top: 10px; }
.rhero .subhead { max-width: 52ch; }
.ways3 { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 16px; margin-top: 28px; }
.ways3 > div { background: var(--panel); border: 1px solid var(--rule); border-radius: var(--radius); padding: 18px 20px; display: grid; gap: 6px; align-content: start; }
.ways3 b { font-size: 17px; }
.ways3 p { font-size: 15px; color: var(--muted); }
@media (max-width: 760px) { .ways3 { grid-template-columns: minmax(0, 1fr); } }
.toc { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 22px; }
.toc a { display: inline-flex; align-items: center; gap: 8px; text-decoration: none; font-weight: 700; font-size: 15px; padding: 6px 14px; border-radius: 999px; background: var(--pct); color: var(--pci); }
.toc a::before { content: ""; width: 10px; height: 10px; border-radius: 50%; background: var(--pc); }
.clist { list-style: none; margin: 14px 0 0; padding: 0; display: grid; gap: 0; }
.clist .area { font-size: 14px; font-weight: 700; color: var(--pci); background: var(--pct); padding: 8px 12px; border-radius: 8px; margin-top: 14px; }
.clist a.citem { display: grid; grid-template-columns: 64px minmax(0, 1fr) auto; gap: 4px 16px; align-items: baseline; padding: 14px 12px; border-bottom: 1px solid var(--rule); text-decoration: none; color: var(--ink); }
.clist a.citem:hover { background: var(--pct); }
.clist a.citem:hover .cname { text-decoration: underline; text-decoration-thickness: 2px; text-underline-offset: 3px; }
.clist .num { font-weight: 700; color: var(--pci); white-space: nowrap; font-variant-numeric: tabular-nums; }
@media (max-width: 560px) { .clist a.citem { grid-template-columns: minmax(0, 1fr) auto; } .clist a.citem .cid { grid-column: 1 / -1; } }
.chead { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 18px; align-items: end; padding-bottom: 16px; border-bottom: 3px solid var(--pc); }
.chead .idchip { display: inline-flex; align-items: center; gap: 8px; font-weight: 700; font-size: 15px; color: var(--pci); background: var(--pct); border-radius: 999px; padding: 4px 12px; }
.chead .idchip::before { content: ""; width: 10px; height: 10px; border-radius: 50%; background: var(--pc); }
.chead h1 { font-size: clamp(32px, 4.4vw, 48px); font-weight: 800; line-height: 1.08; margin-top: 12px; }
.chead .pts { font-family: var(--display); font-weight: 800; font-size: 44px; line-height: 0.95; color: var(--pci); text-align: right; }
.chead .pts small { font-size: 13px; color: var(--muted); font-weight: 500; display: block; }
.chead .pts .req-pill { font-size: 15px; padding: 6px 12px; }
.intent { font-size: clamp(20px, 2.2vw, 24px); font-weight: 500; line-height: 1.35; margin-top: 20px; max-width: 46ch; }
.cgrid { display: grid; grid-template-columns: minmax(0, 1.4fr) minmax(0, 1fr); gap: 28px 48px; margin-top: 28px; }
@media (max-width: 820px) { .cgrid { grid-template-columns: minmax(0, 1fr); } }
.facts { margin: 0; display: grid; gap: 18px; align-content: start; }
.facts dt { font-size: 13px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.04em; color: var(--muted); }
.facts dd { margin: 4px 0 0; max-width: 66ch; }
.ask { background: var(--pct); border-radius: var(--radius); padding: 20px 22px; display: grid; gap: 10px; align-content: start; }
.ask h2 { font-size: 20px; line-height: 1.25; }
.ask ul { margin: 0; padding-left: 20px; display: grid; gap: 8px; }
.ask .who { font-size: 14px; color: var(--muted); }
.actions { display: flex; flex-wrap: wrap; gap: 10px 14px; margin-top: 4px; }
.btn { display: inline-flex; align-items: center; height: 42px; padding: 0 18px; border-radius: 999px; font-weight: 700; font-size: 15px; text-decoration: none; border: 2px solid var(--ink); color: var(--ink); background: var(--panel); }
.btn.solid { background: var(--accent); color: var(--accent-ink); border-color: var(--accent); }
.btn:hover { text-decoration: underline; text-underline-offset: 3px; }
.comments h2 { font-size: clamp(26px, 3vw, 32px); }
.comments .note { margin-top: 6px; }
.giscus-wrap { margin-top: 20px; }
.giscus-placeholder { margin-top: 20px; border: 2px dashed var(--rule); border-radius: var(--radius); padding: 28px; color: var(--muted); text-align: center; }
.pager { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; }
.pager a { display: grid; gap: 2px; padding: 16px 18px; border: 1px solid var(--rule); border-radius: var(--radius); text-decoration: none; color: var(--ink); background: var(--panel); }
.pager a small { color: var(--muted); font-size: 13px; }
.pager a.next { text-align: right; grid-column: 2; }
.pager a:hover b { text-decoration: underline; }
.cid a { color: inherit; }
.sitecomments { margin-top: 24px; }
.sitecomments h3, .cform h3 { font-size: 20px; }
.ghfold { margin-top: 28px; }
.ghfold > summary { cursor: pointer; font-weight: 700; font-size: 16px; text-decoration: underline; text-underline-offset: 3px; }
.ghfold[open] > summary { margin-bottom: 8px; }
.clist2 { list-style: none; margin: 12px 0 0; padding: 0; display: grid; gap: 12px; }
.clist2 li { background: var(--panel); border: 1px solid var(--rule); border-left: 4px solid var(--pc); border-radius: var(--radius); padding: 16px 18px; display: grid; gap: 6px; }
.clist2 .who { font-size: 14px; color: var(--muted); }
.clist2 .who b { color: var(--ink); }
.clist2 .who time::before { content: " · "; }
.clist2 .body { white-space: pre-line; }
.cform { margin-top: 24px; max-width: 760px; }
.cform .row2 { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; }
@media (max-width: 560px) { .cform .row2 { grid-template-columns: minmax(0, 1fr); } }
.cpublic { display: grid; grid-template-columns: auto minmax(0, 1fr); gap: 10px; align-items: start; font-size: 15px; }
.cpublic input { width: 20px; height: 20px; margin: 2px 0 0; accent-color: var(--pci); }
"""

BANNER_AND_NAV = """<div class="draftbanner" role="note">
  <div class="wrap"><b>Draft v0.1 is open for comment until January 31, 2027.</b><span><a href="/#contact">Tell us what we missed</a> or become a reviewer.</span></div>
</div>

<nav class="brandbar" aria-label="Site">
  <div class="wrap">
    <a class="lockup" href="/" aria-label="Common Ground Compute, home">
      <span class="mark" aria-hidden="true"><i></i><i></i><i></i></span>
      <span class="wordmark">Common Ground <em>Compute</em></span>
    </a>
    <div class="headright">
      <div class="brandnav"><a href="/#use">For communities</a><a href="/#how">How it works</a><a href="/#contribute">Contribute</a><a href="/#about">About us</a></div>
      <a class="navcta" href="/#contact">Contact<span class="us">&nbsp;us</span></a>
      <button type="button" class="theme-toggle" id="themeToggle" aria-label="Switch to dark mode" aria-pressed="false">
        <svg class="i-moon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20.5 14.5A8.5 8.5 0 0 1 9.5 3.5a8.5 8.5 0 1 0 11 11Z"/></svg>
        <svg class="i-sun" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="4.5"/><path d="M12 2v2.5M12 19.5V22M2 12h2.5M19.5 12H22M4.9 4.9l1.8 1.8M17.3 17.3l1.8 1.8M4.9 19.1l1.8-1.8M17.3 6.7l1.8-1.8"/></svg>
      </button>
    </div>
  </div>
</nav>
"""

THEME_JS = """<script>
(function () {
  const root = document.documentElement, btn = document.getElementById("themeToggle");
  function sync() {
    const dark = root.getAttribute("data-theme") === "dark";
    btn.setAttribute("aria-pressed", String(dark));
    btn.setAttribute("aria-label", dark ? "Switch to light mode" : "Switch to dark mode");
  }
  btn.addEventListener("click", function () {
    const dark = root.getAttribute("data-theme") !== "dark";
    root.setAttribute("data-theme", dark ? "dark" : "light");
    try { localStorage.setItem("cgc-theme", dark ? "dark" : "light"); } catch (e) {}
    sync();
    const f = document.querySelector("iframe.giscus-frame");
    if (f) f.contentWindow.postMessage({ giscus: { setConfig: { theme: dark ? "dark" : "light" } } }, "https://giscus.app");
  });
  sync();
})();
</script>"""


def head(title, desc, path):
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{SITE}{path}">
<meta name="theme-color" content="#FCF8F0">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<meta property="og:type" content="website">
<meta property="og:site_name" content="Common Ground Compute">
<meta property="og:url" content="{SITE}{path}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:image" content="{SITE}/og-image.png">
<meta name="twitter:card" content="summary_large_image">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Rethink+Sans:ital,wght@0,400..800;1,400..800&display=swap" rel="stylesheet">
<script>
(function () {{ try {{ if (localStorage.getItem("cgc-theme") === "dark") document.documentElement.setAttribute("data-theme", "dark"); }} catch (e) {{}} }})();
</script>
<link rel="stylesheet" href="/rubric/rubric.css">
<script src="/analytics.js" defer></script>
</head>
<body>

{BANNER_AND_NAV}"""


def footer(version):
    return f"""
<footer>
  <div class="wrap footgrid">
    <p><b>Common Ground Compute</b> · {esc(version)} · by Rebecca Butler and Christina Liebner. Thresholds are a first draft, open for testing and public comment. This is a personal project, created on our own time. It reflects our own perspectives and is not endorsed by our employers.</p>
    <p><b>License.</b> The text, the framework and the scoring method are licensed under <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. The name and logo aren't covered.</p>
    <p><b>Self-assessment only.</b> We are not offering reviews or certification at this time.</p>
    <p><b>Comments.</b> Comments come to us first. We use every one in the review, and we show a comment on the site only with your permission.</p>
    <p><b>Privacy.</b> We use PostHog to count visits, without cookies or recordings, and what you type in our forms isn't sent to it. To tell visitors apart, it turns your IP address and browser type into a code that changes every day. If your browser asks sites not to track you, we don't count your visit. If you send us a form, we also note which link brought you here.</p>
  </div>
</footer>

{THEME_JS}
</body>
</html>
"""


def pstyle(k):
    return f"--pc: var(--{k}); --pci: var(--{k}-ink); --pct: var(--{k}-tint);"


def points_label(c):
    if not c["points"]:
        return '<span class="req-pill">Required</span>'
    return f"{c['points']} pt" + ("s" if c["points"] != 1 else "")


def issue_url(c, version):
    from urllib.parse import quote
    title = f"{c['id']}: {c['name']}"
    body = (f"**Credit:** {c['id']}, {c['name']}\n**Version:** {version}\n"
            f"**Page:** {SITE}{credit_url(c['id'])}\n\n"
            "**What should change?**\n\n\n**Suggested wording (optional)**\n\n\n**Why?**\n")
    return f"https://github.com/{REPO}/issues/new?title={quote(title)}&body={quote(body)}&labels=rubric"


def form_url(c):
    from urllib.parse import quote
    return "/?credit=" + quote(c["id"]) + "#contact"


def site_comments_block(cfg, c):
    """Comments approved in the review tracker, and a comment form that needs no account."""
    ep = cfg.get("form_endpoint", "")
    if not ep:
        return ('<p class="note" style="margin-top:16px">No GitHub account? <a href="' + esc(form_url(c)) +
                '">Use our comment form</a>.</p>')
    cid = esc(c["id"])
    return f"""<div class="sitecomments" id="siteComments" data-credit="{cid}" hidden><h3>What people have said</h3><ol class="clist2"></ol></div>
    <form class="contact-form cform" id="add-comment" novalidate>
      <h3>Add a comment</h3>
      <p class="note">No account needed. We read every comment and use it in the review. Your email is never shown.</p>
      <div class="row2">
        <div class="field"><label for="ccName">Name</label><input id="ccName" name="name" autocomplete="name" required></div>
        <div class="field"><label for="ccEmail">Email</label><input id="ccEmail" name="email" type="email" autocomplete="email" required></div>
      </div>
      <div class="field"><label for="ccOrg">Organization <span class="opt">(optional)</span></label><input id="ccOrg" name="organization" autocomplete="organization"></div>
      <div class="field"><label for="ccMsg">Your comment on {cid}</label><textarea id="ccMsg" name="comment" required></textarea></div>
      <div class="field"><label for="ccSug">Suggested wording <span class="opt">(optional)</span></label><textarea id="ccSug" name="suggestion" style="min-height:80px" placeholder="If you'd change the requirement or a threshold, how would you word it?"></textarea></div>
      <label class="cpublic"><input type="checkbox" name="show_public" value="yes"><span>You may show my name, organization and comment on this page once you've reviewed it.</span></label>
      <input class="hp" type="text" name="_gotcha" tabindex="-1" autocomplete="off" aria-hidden="true">
      <input type="hidden" name="form_type" value="credit_comment"><input type="hidden" name="credit" value="{cid}"><input type="hidden" name="source" value="rubric-{esc(slug(c["id"]))}">
      <div class="form-actions"><button type="submit">Send comment</button><p class="form-status" role="status" aria-live="polite"></p></div>
    </form>
    <script>
(function () {{
  var EP = {json.dumps(ep)}, CREDIT = {json.dumps(c["id"])};
  var form = document.getElementById("add-comment"), status = form.querySelector(".form-status");
  form.addEventListener("submit", function (e) {{
    e.preventDefault();
    status.className = "form-status";
    if (!form.checkValidity()) {{
      status.textContent = "Please add your name, a valid email and a comment.";
      status.classList.add("err");
      var bad = form.querySelector(":invalid"); if (bad) bad.focus();
      return;
    }}
    var btn = form.querySelector("button"); btn.disabled = true;
    status.textContent = "Sending…";
    var data = new URLSearchParams(new FormData(form));
    var msg = data.get("comment"), sug = data.get("suggestion");
    data.delete("comment"); data.delete("suggestion");
    data.set("message", sug ? msg + "\\n\\nSuggested wording: " + sug : msg);
    fetch(EP, {{ method: "POST", body: data, headers: {{ Accept: "application/json" }} }})
      .then(function (r) {{ return r.json(); }})
      .then(function (d) {{
        if (!d.ok) throw new Error(d.error || "failed");
        form.reset();
        status.textContent = "Thank you. We've received your comment.";
        status.classList.add("ok");
      }})
      .catch(function () {{
        status.textContent = "Sorry, that didn't go through. Please email hello@commongroundcompute.org instead.";
        status.classList.add("err");
      }})
      .finally(function () {{ btn.disabled = false; }});
  }});
  document.querySelectorAll("[data-suggest]").forEach(function (a) {{
    a.addEventListener("click", function () {{ setTimeout(function () {{ document.getElementById("ccSug").focus(); }}, 300); }});
  }});
  var box = document.getElementById("siteComments"), list = box.querySelector("ol");
  fetch(EP).then(function (r) {{ return r.json(); }}).then(function (d) {{
    var mine = (d.comments || []).filter(function (x) {{ return x.credit === CREDIT; }});
    if (!mine.length) return;
    mine.forEach(function (x) {{
      var li = document.createElement("li"), who = document.createElement("div"), body = document.createElement("p");
      who.className = "who"; body.className = "body";
      var b = document.createElement("b"); b.textContent = x.name; who.appendChild(b);
      if (x.org) who.appendChild(document.createTextNode(", " + x.org));
      if (x.date) {{ var t = document.createElement("time"); t.dateTime = x.date; t.textContent = new Date(x.date + "T12:00:00Z").toLocaleDateString("en-US", {{ year: "numeric", month: "long", day: "numeric" }}); who.appendChild(t); }}
      body.textContent = x.comment;
      li.appendChild(who); li.appendChild(body); list.appendChild(li);
    }});
    box.hidden = false;
  }}).catch(function () {{}});
}})();
    </script>"""


def github_fold(cfg, c):
    if not cfg.get("github_comments"):
        return ""
    return ('<details class="ghfold"><summary>Prefer to discuss on GitHub?</summary>'
            '<p class="note">Posts there appear right away, with replies, and need a free GitHub account.</p>'
            + giscus_block(cfg, "Rubric " + c["id"]) + "</details>")

def giscus_block(cfg, term):
    if not (cfg.get("repo_id") and cfg.get("category_id")):
        return ('<div class="giscus-placeholder">Comments will appear here once GitHub Discussions is switched on '
                'for this site. Until then, please use the comment form.</div>')
    return f"""<div class="giscus-wrap"><script>
(function () {{
  var s = document.createElement("script");
  s.src = "https://giscus.app/client.js";
  var a = {{ "data-repo": {json.dumps(cfg.get("repo", REPO))}, "data-repo-id": {json.dumps(cfg["repo_id"])},
    "data-category": {json.dumps(cfg.get("category", "Announcements"))}, "data-category-id": {json.dumps(cfg["category_id"])},
    "data-mapping": "specific", "data-term": {json.dumps(term)}, "data-strict": "1",
    "data-reactions-enabled": "1", "data-emit-metadata": "0", "data-input-position": "top",
    "data-theme": document.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "light",
    "data-lang": "en", "data-loading": "lazy", "crossorigin": "anonymous" }};
  for (var k in a) s.setAttribute(k, a[k]);
  s.async = true;
  document.currentScript.parentNode.appendChild(s);
}})();
</script><div class="giscus"></div></div>"""


def build_pages(credits, data, cfg):
    version = data.get("version", "Draft")
    pillars = {p["key"]: p for p in data["pillars"]}

    # Clean out old generated credit folders (IDs can be renamed or removed)
    if os.path.isdir(RUBRIC_DIR):
        for name in os.listdir(RUBRIC_DIR):
            p = os.path.join(RUBRIC_DIR, name)
            if os.path.isdir(p) and os.path.exists(os.path.join(p, ".generated")):
                shutil.rmtree(p)

    # Shared stylesheet: the homepage's own styles plus the rubric additions
    with open(INDEX, encoding="utf-8") as f:
        page = f.read()
    m = re.search(r"<style>\n(.*?)</style>", page, re.S)
    with open(os.path.join(RUBRIC_DIR, "rubric.css"), "w", encoding="utf-8") as f:
        f.write("/* Generated by scripts/rubric_sync.py from index.html. Do not edit by hand. */\n")
        f.write(m.group(1) + EXTRA_CSS)

    ordered = [c for k in PILLAR_ORDER for c in credits if c["pillar"] == k]

    # Overview page
    sections = ""
    toc = ""
    for k in PILLAR_ORDER:
        p = pillars[k]
        pc = [c for c in ordered if c["pillar"] == k]
        if not pc:
            continue
        toc += f'<a href="#{PILLAR_SLUG[k]}" style="{pstyle(k)}">{esc(p["name"])}</a>'
        items, area = "", None
        for c in pc:
            if c["area"] != area:
                area = c["area"]
                items += f'<li class="area">{esc(area)}</li>'
            items += (f'<li><a class="citem" href="{credit_url(c["id"])}"><span class="cid">{esc(c["id"])}</span>'
                      f'<span><span class="cname">{esc(c["name"])}</span><span class="cintent" style="display:block">{esc(c["intent"])}</span></span>'
                      f'<span class="num">{points_label(c)}</span></a></li>')
        n_req = sum(1 for c in pc if c["points"] == 0)
        sections += f"""
<section id="{PILLAR_SLUG[k]}" style="{pstyle(k)}">
  <div class="wrap">
    <div class="pillar-head"><div><h2 style="display:flex;align-items:center;gap:0.4em;font-size:clamp(30px,3.6vw,40px);font-weight:800"><span class="dot" aria-hidden="true" style="width:0.8em;height:0.8em;border-radius:50%;background:var(--pc);flex:none"></span>{esc(p["name"])}</h2><div class="q" style="font-size:19px;font-weight:600;margin-top:4px">{esc(p["question"])}</div></div><div class="pts">{p["points"]}<small>points</small></div></div>
    <p class="note" style="margin-top:12px">{len(pc)} credits, {n_req} required.</p>
    <ul class="clist">{items}</ul>
  </div>
</section>"""

    overview = head("The rubric, credit by credit · Common Ground Compute",
                    "Read every prerequisite and credit in the Common Ground Compute rubric for data centers, comment on each one, or suggest a change.",
                    "/rubric/")
    overview += f"""
<header class="rhero">
  <div class="wrap">
    <div class="crumbs"><a href="/">Home</a><span aria-hidden="true">/</span><span>Rubric</span></div>
    <h1>The rubric, credit by credit</h1>
    <p class="subhead">{esc(version)}. Every prerequisite and credit, with what it asks for and the questions we most want help with.</p>
    <div class="ways3">
      <div><b>Read it</b><p>Pick a pillar below, then open any credit to see its requirement, how it is measured and how it is checked.</p></div>
      <div><b>Comment</b><p>Each credit has its own comment box. No account needed. We read every comment, and with your permission we show it on the page once we've reviewed it.</p></div>
      <div><b>Suggest a change</b><p>Think a threshold or a word is wrong? Use the same box to suggest new wording. Everything comes to us in one place.</p></div>
    </div>
    <div class="toc" aria-label="Pillars">{toc}</div>
  </div>
</header>
{sections}
<section>
  <div class="wrap comments">
    <h2>General comments</h2>
    <p class="note">For comments on the rubric as a whole, such as the tiers, the balance rule or anything we missed.</p>
    {giscus_block(cfg, "Rubric: general comments") if cfg.get("github_comments") else '<p style="margin-top:14px"><a class="btn solid" href="/#contact">Send us a comment</a></p>'}
  </div>
</section>
"""
    overview += footer(version)
    with open(os.path.join(RUBRIC_DIR, "index.html"), "w", encoding="utf-8") as f:
        f.write(overview)

    # One page per credit
    for i, c in enumerate(ordered):
        k, p = c["pillar"], pillars[c["pillar"]]
        d = os.path.join(RUBRIC_DIR, slug(c["id"]))
        os.makedirs(d, exist_ok=True)
        open(os.path.join(d, ".generated"), "w").close()
        facts = f"<div><dt>Requirement</dt><dd>{esc(c['requirement'])}</dd></div>"
        for label, key in [("Measured as", "metric"), ("How it is checked", "verification"), ("Builds on", "reference")]:
            if c[key]:
                facts += f"<div><dt>{label}</dt><dd>{esc(c[key])}</dd></div>"
        facts += f"<div><dt>Focus area</dt><dd>{esc(p['name'])}, {esc(c['area'])}</dd></div>"
        qs = "".join(f"<li>{esc(q)}</li>" for q in c["_questions"])
        ask = ""
        if qs:
            ask = f'<h2>Questions we\'d like your help with</h2><ul>{qs}</ul>'
        else:
            ask = "<h2>What do you think?</h2><p>Is this the right bar? Is anything missing or unclear?</p>"
        if c["_reviewers"]:
            ask += f'<p class="who">We especially want to hear from: {esc(c["_reviewers"])}.</p>'
        prev_c = ordered[i - 1] if i > 0 else None
        next_c = ordered[i + 1] if i + 1 < len(ordered) else None
        pager = ""
        if prev_c:
            pager += f'<a class="prev" href="{credit_url(prev_c["id"])}"><small>Previous</small><b>{esc(prev_c["id"])} {esc(prev_c["name"])}</b></a>'
        if next_c:
            pager += f'<a class="next" href="{credit_url(next_c["id"])}"><small>Next</small><b>{esc(next_c["id"])} {esc(next_c["name"])}</b></a>'
        kind = "prerequisite" if c["points"] == 0 else "credit"
        pts = ('<span class="req-pill">Required</span>' if c["points"] == 0
               else f"{c['points']}<small>points max</small>")
        title = f"{c['id']} {c['name']} · Common Ground Compute rubric"
        body = head(title, c["intent"], credit_url(c["id"]))
        body += f"""
<main style="{pstyle(k)}">
<header class="rhero">
  <div class="wrap">
    <div class="crumbs"><a href="/">Home</a><span aria-hidden="true">/</span><a href="/rubric/">Rubric</a><span aria-hidden="true">/</span><a href="/rubric/#{PILLAR_SLUG[k]}">{esc(p["name"])}</a></div>
    <div class="chead" style="margin-top:18px">
      <div><span class="idchip">{esc(c["id"])} · {esc(p["name"])} {kind}</span><h1>{esc(c["name"])}</h1></div>
      <div class="pts">{pts}</div>
    </div>
    <p class="intent">{esc(c["intent"])}</p>
    <div class="cgrid">
      <dl class="facts">{facts}</dl>
      <aside class="ask">{ask}
        <div class="actions"><a class="btn solid" href="#add-comment">Comment</a><a class="btn" href="#add-comment" data-suggest>Suggest a change</a></div>
      </aside>
    </div>
  </div>
</header>
<section id="comments">
  <div class="wrap comments">
    <h2>Comments on {esc(c["id"])}</h2>
    <p class="note">Status: {esc(c["_status"] or version)}.</p>
    {site_comments_block(cfg, c)}
    {github_fold(cfg, c)}
  </div>
</section>
<section>
  <div class="wrap"><nav class="pager" aria-label="Other credits">{pager}</nav></div>
</section>
</main>
"""
        body += footer(version)
        with open(os.path.join(d, "index.html"), "w", encoding="utf-8") as f:
            f.write(body)

    # Sitemap entries for the rubric pages
    sm = os.path.join(ROOT, "sitemap.xml")
    if os.path.exists(sm):
        with open(sm, encoding="utf-8") as f:
            xml = f.read()
        xml = re.sub(r"\s*<url>\s*<loc>" + re.escape(SITE) + r"/rubric/[^<]*</loc>\s*</url>", "", xml)
        urls = ["/rubric/"] + [credit_url(c["id"]) for c in ordered]
        add = "".join(f"\n  <url><loc>{SITE}{u}</loc></url>" for u in urls)
        xml = xml.replace("\n</urlset>", add + "\n</urlset>")
        with open(sm, "w", encoding="utf-8") as f:
            f.write(xml)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--csv", help="path or URL of the Sheet's Credits export (CSV)")
    args = ap.parse_args()

    if args.csv:
        records = read_csv(args.csv)
        write_public_csv(records)
    elif os.path.exists(CREDITS_CSV):
        records = read_csv(CREDITS_CSV)
    else:
        fail("no --csv given and rubric/credits.csv does not exist")

    with open(CREDITS_CSV, encoding="utf-8") as f:
        header = f.readline().lower()
    if any(col in header for col in NEVER_PUBLISH):
        fail("rubric/credits.csv contains a column that must not be published")

    credits = to_credits(records)
    cfg = {}
    if os.path.exists(CONFIG):
        with open(CONFIG, encoding="utf-8") as f:
            cfg = json.load(f)
    warnings = []
    _, data = update_homepage(credits, warnings)
    build_pages(credits, data, cfg)
    n_req = sum(1 for c in credits if c["points"] == 0)
    print(f"Synced {len(credits)} credits ({n_req} prerequisites) into index.html and rubric/.")
    for w in warnings:
        print("Check: " + w)


if __name__ == "__main__":
    main()
