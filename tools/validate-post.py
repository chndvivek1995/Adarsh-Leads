#!/usr/bin/env python3
"""Check scheduled blog posts against the writing and SEO rules before they are committed.

    python3 tools/validate-post.py                      # every file in content/posts/
    python3 tools/validate-post.py <slug> [<slug> ...]  # just these

Hard rules (exit 1 on any failure):
  * content/posts/<slug>.html starts with a ---json header: metaTitle, h1, description, coverAlt, faq, sources
  * h1 equals the calendar title; metaTitle ≤ 60 chars; description 120–160 chars
  * the primary keyword appears in metaTitle, h1 (spacing/hyphens ignored), description and the first 100 words
  * no other page (existing site or other scheduled post) uses this primary keyword in its title, H1 or slug
  * no Adarsh project name and none of "review", "price list", "floor plan", "master plan" in metaTitle or h1
  * at most one plain-text mention of each Adarsh project name in the body (links are fine)
  * 1,800–2,500 words in the body; 4–6 FAQs; a table in every "vs" post
  * outbound links (body + sources) only to government sites; no listing portals anywhere
  * body links to the calendar's linksTo page, at least two other blog posts, and /site-visit/
  * every internal link points to an existing page or a scheduled post
  * banned filler words absent
"""
import glob
import html
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GOV = re.compile(r"(\.gov\.in|\.nic\.in|^(www\.)?rbi\.org\.in)$")
PROJECTS = ["adarsh parkland", "adarsh rosewood", "adarsh savana", "adarsh tropica", "adarsh welkin"]
TITLE_BANNED = ["review", "price list", "floor plan", "master plan"]
PORTALS = ["99acres", "magicbricks", "housing.com", "nobroker", "housiey", "roofandfloor", "squareyards", "makaan",
           "proptiger", "commonfloor", "anarock", "propequity"]
BANNED = ["nestled", "in the heart of", "world-class", "state-of-the-art", "unparalleled", "seamless", "discerning",
          "look no further", "dream home", "perfect blend", "comprehensive guide", "elevate", "luxurious",
          "unmatched", "plethora", "delve", "testament to", "vibrant", "strategically located", "well-connected",
          "prime location", "meticulously", "boasts", "utilize", "leverage", "facilitate", "in order to",
          "a wide range of", "cutting-edge", "game-changer", "guaranteed", "will appreciate"]


def norm(s):
    s = html.unescape(re.sub(r"<[^>]+>", " ", s)).lower().replace("–", " ").replace("-", " ")
    return re.sub(r"[^a-z0-9.₹ ]+", " ", re.sub(r"\s+", " ", s)).strip()


STOP = {"in", "on", "of", "the", "a", "an", "for", "to", "and"}


def has_kw(kw, text):
    """Every keyword word appears in the text (plural "s" ignored, filler words skipped)."""
    stem = lambda w: w[:-1] if len(w) > 3 and w.endswith("s") else w
    have = {stem(w) for w in norm(text).split()}
    return all(stem(w) in have for w in kw.split() if w not in STOP)


def words(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).split()


cal = json.load(open(os.path.join(ROOT, "content/blog-calendar.json"), encoding="utf-8"))
by_slug = {e["slug"]: e for e in cal}
slugs = sys.argv[1:] or [os.path.basename(f)[:-5] for f in sorted(glob.glob(os.path.join(ROOT, "content/posts/*.html")))]

# titles / h1 / slugs of the existing site
site = []
for f in glob.glob(os.path.join(ROOT, "**/index.html"), recursive=True):
    rel = os.path.relpath(f, ROOT)
    if rel.split("/")[0] in ("dist", "tools", "partials", "content"):
        continue
    h = open(f, encoding="utf-8").read()
    t = re.search(r"<title>(.*?)</title>", h, re.S)
    h1 = re.search(r"<h1[^>]*>(.*?)</h1>", h, re.S)
    site.append((rel, norm(t.group(1)) if t else "", norm(h1.group(1)) if h1 else "", rel))

total_fail = 0
for slug in slugs:
    errs = []
    e = by_slug.get(slug)
    path = os.path.join(ROOT, "content/posts/%s.html" % slug)
    if not e:
        print("%s: not in content/blog-calendar.json" % slug); total_fail += 1; continue
    if not os.path.exists(path):
        print("%s: file missing" % slug); total_fail += 1; continue
    raw = open(path, encoding="utf-8").read()
    m = re.match(r"\s*---json\s*\n(.*?)\n---\s*\n(.*)", raw, re.S)
    if not m:
        print("%s: no ---json header" % slug); total_fail += 1; continue
    try:
        meta = json.loads(m.group(1))
    except ValueError as ex:
        print("%s: header JSON error: %s" % (slug, ex)); total_fail += 1; continue
    body = m.group(2)
    kw = norm(e["primaryKeyword"])
    for k in ("metaTitle", "h1", "description", "coverAlt", "faq", "sources"):
        if k not in meta:
            errs.append("header missing %s" % k)
    if errs:
        print("%s:\n  - %s" % (slug, "\n  - ".join(errs))); total_fail += 1; continue

    if meta["h1"] != e["title"]:
        errs.append("h1 must equal the calendar title: %r" % e["title"])
    if len(meta["metaTitle"]) > 60:
        errs.append("metaTitle is %d chars (max 60)" % len(meta["metaTitle"]))
    if not 120 <= len(meta["description"]) <= 160:
        errs.append("description is %d chars (120–160)" % len(meta["description"]))
    for field in ("metaTitle", "h1", "description"):
        if not has_kw(kw, meta[field]):
            errs.append("primary keyword %r not in %s" % (e["primaryKeyword"], field))
    if not has_kw(kw, " ".join(words(body)[:100])):
        errs.append("primary keyword not in the first 100 words")
    for field in ("metaTitle", "h1"):
        low = meta[field].lower()
        for bad in PROJECTS + TITLE_BANNED:
            if bad in low:
                errs.append("%s contains %r" % (field, bad))
    plain = re.sub(r"<a\b[^>]*>.*?</a>", " ", body, flags=re.S).lower()
    for pn in PROJECTS:
        n = plain.count(pn)
        if n > 1:
            errs.append("project name %r appears %d times outside links (max 1)" % (pn, n))
    wc = len(words(body))
    if not 1800 <= wc <= 2500:
        errs.append("body is %d words (1,800–2,500)" % wc)
    if not 4 <= len(meta["faq"]) <= 6:
        errs.append("%d FAQs (4–6)" % len(meta["faq"]))
    if " vs " in e["title"].lower() and "<table" not in body:
        errs.append("'vs' post needs a comparison table")
    if "<h1" in body:
        errs.append("body must not contain <h1> (the page renders it)")
    links = re.findall(r'href="([^"]+)"', body) + [s.get("url", "") for s in meta["sources"]]
    for u in links:
        if u.startswith("http"):
            host = re.match(r"https?://([^/]+)", u).group(1).lower()
            if not GOV.search(host):
                errs.append("outbound link to non-government site: %s" % u)
        elif u.startswith("/"):
            p = u.split("#")[0]
            ok = os.path.isfile(os.path.join(ROOT, p.lstrip("/"), "index.html")) or \
                (p.startswith("/blog/") and p.strip("/").split("/")[-1] in by_slug)
            if not ok:
                errs.append("internal link to missing page: %s" % u)
    low_all = (raw).lower()
    for pt in PORTALS:
        if pt in low_all:
            errs.append("mentions listing portal %r" % pt)
    hrefs = set(re.findall(r'href="(/[^"#]*)', body))
    if e["linksTo"] not in hrefs:
        errs.append("body does not link to linksTo page %s" % e["linksTo"])
    blog_links = {h for h in hrefs if h.startswith("/blog/") and h != "/blog/" and h != "/blog/%s/" % slug}
    if len(blog_links) < 2:
        errs.append("links to only %d other blog posts (need ≥2)" % len(blog_links))
    if "/site-visit/" not in hrefs:
        errs.append("body should end with a link to /site-visit/")
    text_low = " " + norm(body + " " + json.dumps(meta)) + " "
    for b in BANNED:
        if " " + norm(b) + " " in text_low:
            errs.append("banned word/phrase %r" % b)
    # keyword ownership: not in any other page's title/h1/slug
    for rel, t, h1, path_ in site:
        if kw in t or kw in h1 or slug in path_:
            errs.append("primary keyword clashes with existing page %s" % rel)
    for other in cal:
        if other["slug"] == slug:
            continue
        if kw in norm(other["title"]):
            errs.append("primary keyword appears in post %d title" % other["n"])
    if errs:
        total_fail += 1
        print("%s:\n  - %s" % (slug, "\n  - ".join(errs)))
    else:
        print("%s: OK (%d words, %d FAQs, %d sources)" % (slug, wc, len(meta["faq"]), len(meta["sources"])))
sys.exit(1 if total_fail else 0)
