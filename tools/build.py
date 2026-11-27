#!/usr/bin/env python3
"""Build the deployable site into dist/ and publish scheduled blog posts on their date.

    python3 tools/build.py                       # what Vercel runs on every deploy
    BUILD_DATE=2026-11-20 python3 tools/build.py # preview the site as it will look on a date

How scheduling works
  * content/blog-calendar.json lists every scheduled post (publishDate in IST).
  * content/posts/<slug>.html holds each post: a JSON header between "---json" and "---", then body HTML.
  * A post goes into dist/ only when its publishDate (IST) is today or earlier. Until then it is not in
    the blog index, the sitemap, "Keep reading" blocks, or anywhere else — its URL simply 404s.
  * A GitHub Action (.github/workflows/daily-publish.yml) calls the Vercel deploy hook every day at
    06:00 IST, so the day's post appears without anyone committing.

Only the Python standard library is used, so the build runs on Vercel with no install step.
"""
import datetime as dt
import html
import json
import os
import re
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(ROOT, "dist")
SITE = "https://www.adarshprojects.co.in"
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
TEMPLATE = "blog/plot-vs-apartment-bangalore/index.html"  # an existing post: head, header, footer, layout
EXCLUDE_TOP = {".git", ".github", ".vercel", "dist", "tools", "partials", "content", "node_modules",
               "SEO-FIXES-TODO.md", ".vercelignore", "vercel.json", ".gitignore", ".DS_Store"}

# Calendar cluster → blog-index section (id, heading/eyebrow label)
SECTIONS = {
    "Buying basics": ("buying-basics", "Buying basics"),
    "Tax and cost": ("tax-costs", "Tax & costs"),
    "Legal": ("legal-finance", "Legal & finance"),
    "Finance": ("legal-finance", "Legal & finance"),
    "Locality": ("locality", "Locality guides"),
    "Plots": ("plots", "Plots"),
    "Infrastructure": ("infrastructure", "Roads & metro"),
}
# Existing guides used to fill "Keep reading" when a cluster has few live posts yet
EXISTING_BY_CLUSTER = {
    "Buying basics": ["/blog/plot-vs-apartment-bangalore/"],
    "Tax and cost": ["/blog/plot-loan-vs-home-loan/"],
    "Legal": ["/blog/documents-to-check-before-buying-plot-bangalore/", "/blog/a-khata-vs-b-khata-vs-e-khata/"],
    "Finance": ["/blog/plot-loan-vs-home-loan/"],
    "Locality": ["/blog/devanahalli-property-investment-guide/"],
    "Plots": ["/blog/documents-to-check-before-buying-plot-bangalore/", "/blog/plot-vs-apartment-bangalore/"],
    "Infrastructure": ["/blog/devanahalli-property-investment-guide/"],
}


def esc(s):
    return html.escape(s, quote=True)


def today():
    if os.environ.get("BUILD_DATE"):
        return dt.date.fromisoformat(os.environ["BUILD_DATE"])
    return dt.datetime.now(IST).date()


def fmt_date(d):
    return "%d %s %d" % (d.day, ["Jan", "Feb", "March", "April", "May", "June", "July", "Aug", "Sept",
                                 "Oct", "Nov", "Dec"][d.month - 1], d.year)


def slugify(s):
    s = html.unescape(re.sub(r"<[^>]+>", "", s)).lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def text_of(fragment):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragment))).strip()


# ---------------------------------------------------------------- load content
def load_posts(day):
    cal = json.load(open(os.path.join(ROOT, "content/blog-calendar.json"), encoding="utf-8"))
    posts, problems = [], []
    for e in cal:
        pub = dt.date.fromisoformat(e["publishDate"][:10])
        path = os.path.join(ROOT, "content/posts/%s.html" % e["slug"])
        if not os.path.exists(path):
            if pub <= day:
                problems.append("post %d (%s) is due but content/posts/%s.html is missing" % (e["n"], pub, e["slug"]))
            continue
        raw = open(path, encoding="utf-8").read()
        m = re.match(r"\s*---json\s*\n(.*?)\n---\s*\n(.*)", raw, re.S)
        if not m:
            problems.append("%s: missing ---json header" % path)
            continue
        meta = json.loads(m.group(1))
        p = dict(e)
        p.update(meta)
        p["body"] = m.group(2).strip()
        p["date"] = pub
        p["updated_date"] = dt.date.fromisoformat(meta.get("updated", e["publishDate"][:10]))
        p["url"] = "/blog/%s/" % e["slug"]
        p["section"] = SECTIONS[e["cluster"]]
        p["live"] = pub <= day
        posts.append(p)
    return cal, posts, problems


# ---------------------------------------------------------------- copy static site
def copy_site(unpublished_slugs):
    if os.path.exists(DIST):
        shutil.rmtree(DIST)
    hidden_cover = re.compile(r"^blog-(%s)(-w\d+)?\.(jpg|webp)$" % "|".join(map(re.escape, unpublished_slugs))) if unpublished_slugs else None

    def ignore(d, names):
        rel = os.path.relpath(d, ROOT)
        out = set()
        if rel == ".":
            out |= {n for n in names if n in EXCLUDE_TOP}
        if rel == "covers" and hidden_cover:
            out |= {n for n in names if hidden_cover.match(n)}
        out |= {n for n in names if n == ".DS_Store"}
        return out
    shutil.copytree(ROOT, DIST, ignore=ignore)


# ---------------------------------------------------------------- page pieces
CARD = ('<a class="card group flex overflow-hidden transition hover:shadow-lg flex-col" href="{url}">'
        '<div class="relative bg-sand aspect-[1200/630]"><img alt="{alt}" loading="lazy" decoding="async" class="object-cover" '
        'style="position:absolute;height:100%;width:100%;left:0;top:0;right:0;bottom:0;color:transparent" '
        'src="/covers/blog-{slug}-w1200.webp" srcset="/covers/blog-{slug}-w480.webp 480w, /covers/blog-{slug}-w768.webp 768w, '
        '/covers/blog-{slug}-w1200.webp 1200w" sizes="(min-width: 1024px) 384px, (min-width: 640px) 50vw, 100vw" width="1200" height="630"/></div>'
        '<div class="flex flex-1 flex-col gap-2 p-5 "><p class="eyebrow">{label}</p><h3 class="font-semibold text-ink group-hover:text-forest text-lg">{title}</h3>'
        '<p class="mt-auto pt-2 text-xs text-muted">{mins}<!-- --> min read · Updated <!-- -->{updated}</p></div></a>')


def card(p):
    return CARD.format(url=p["url"], alt=esc(p["h1"]), slug=p["slug"], label=esc(p["section"][1]),
                       title=esc(p["h1"]), mins=p["mins"], updated=fmt_date(p["updated_date"]))


def existing_card(dist_index, url):
    """Reuse the card markup that the blog index already has for an existing post."""
    m = re.search(r'<a class="card group flex overflow-hidden[^"]*" href="%s">.*?</a>' % re.escape(url), dist_index, re.S)
    return m.group(0) if m else ""


def prepare_body(p, live_urls):
    body = p["body"]
    # ids on h2/h3 for the table of contents
    toc = []

    def hid(m):
        tag, attrs, inner = m.group(1), m.group(2), m.group(3)
        if "id=" in attrs:
            i = re.search(r'id="([^"]+)"', attrs).group(1)
        else:
            i = slugify(inner)
            attrs += ' id="%s"' % i
        if tag == "h2":
            toc.append((i, text_of(inner)))
        return "<%s%s>%s</%s>" % (tag, attrs, inner, tag)
    body = re.sub(r"<(h2|h3)([^>]*)>(.*?)</\1>", hid, body, flags=re.S)
    # wrap bare tables in the site's scroll wrapper
    body = re.sub(r"(?<!<div class=\"table-wrap\">)<table>", '<div class="table-wrap"><table>', body)
    body = re.sub(r"</table>(?!</div>)", "</table></div>", body)

    # never link to a scheduled post that is not live yet: unwrap the link, keep the words
    def guard(m):
        href = m.group(1).split("#")[0]
        if href.startswith("/blog/") and href not in live_urls:
            return m.group(2)
        return m.group(0)
    body = re.sub(r'<a [^>]*href="(/blog/[^"]*)"[^>]*>(.*?)</a>', guard, body, flags=re.S)
    return body, toc


def faq_html(faq):
    items = "".join(
        '<details class="group p-5"><summary class="flex cursor-pointer list-none items-start justify-between gap-4 font-semibold">'
        '<h3 class="font-sans text-base">%s</h3><span class="mt-0.5 text-gold transition group-open:rotate-45" aria-hidden="true">＋</span>'
        '</summary><p class="mt-3 text-muted">%s</p></details>' % (esc(q["q"]), esc(q["a"])) for q in faq)
    return ('<div class="mt-10"><section id="faqs" class="scroll-mt-24"><h2 class="text-2xl font-semibold text-forest md:text-3xl">'
            'Frequently asked questions</h2><div class="mt-5 divide-y divide-line overflow-hidden rounded-2xl border border-line bg-white">'
            '%s</div></section></div>' % items)


def toc_html(toc):
    lis = "".join('<li class=""><a href="#%s" class="hover:text-forest hover:underline">%s</a></li>' % (i, esc(t)) for i, t in toc)
    return ('<nav aria-label="Table of contents" class="card p-5"><p class="eyebrow">On this page</p>'
            '<ol class="mt-3 space-y-1.5 text-sm">%s</ol></nav>' % lis)


SIDE_FORM = ('<div class="card p-5 shadow-sm"><p class="font-display text-xl font-semibold text-forest">Book a free site visit</p>'
             '<p class="mt-1 text-sm text-muted">We call you at the time you pick. Your number is never sold.</p>'
             '<form class="mt-4 grid gap-3" data-leadform="" data-project="" data-intent="site-visit" data-brochure="">'
             '<label class="sr-only" for="lf-name">Name</label><input id="lf-name" class="field" required="" placeholder="Your name" autoComplete="name" value=""/>'
             '<label class="sr-only" for="lf-phone">Mobile number</label><div class="flex gap-2"><span class="field !w-auto text-muted">+91</span>'
             '<input id="lf-phone" class="field" required="" inputMode="numeric" placeholder="Mobile number" autoComplete="tel-national" value=""/></div>'
             '<select aria-label="Project" class="field"><option>Adarsh Mayberry</option><option>Adarsh Greens Phase 3</option><option>Adarsh Crest Phase 2</option><option>Adarsh Stratuss Phase 2</option><option>Adarsh Parkland Phase 2</option><option>Adarsh Rosewood</option><option>Adarsh Savana Phase 3</option>'
             '<option>Adarsh Tropica Phase 2</option><option>Adarsh Welkin Park</option><option selected="">Not sure yet</option></select>'
             '<select aria-label="Best time to call" class="field"><option value="Morning (9–12)">Best time to call: Morning (9–12)</option>'
             '<option value="Afternoon (12–4)">Best time to call: Afternoon (12–4)</option><option value="Evening (4–8)" selected="">Best time to call: Evening (4–8)</option>'
             '<option value="Weekend only">Best time to call: Weekend only</option></select>'
             '<label class="flex items-start gap-2 text-xs text-muted"><input type="checkbox" class="mt-0.5" checked=""/>I agree to be contacted by phone, SMS or WhatsApp about Adarsh projects. See our privacy policy.</label>'
             '<button class="btn btn-gold w-full">Book free site visit</button></form></div>')

CTA = ('<section class="overflow-hidden rounded-3xl bg-forest p-8 text-white md:p-12"><div class="grid items-center gap-6 md:grid-cols-[1fr_auto]"><div>'
       '<p class="eyebrow !text-gold">Free site visit</p><h2 class="mt-2 text-3xl font-semibold md:text-4xl">See the project before you decide.</h2>'
       '<p class="mt-2 max-w-xl text-white/75">Walk the site, check the plot or tower, and get the dated price sheet in hand. We check the RERA record with you.</p></div>'
       '<div class="flex flex-wrap gap-3"><a class="btn btn-gold" href="/site-visit/">Book a site visit</a>'
       '<a href="https://wa.me/918790309004?text=Hi%2C%20I%20want%20details%20on%20an%20Adarsh%20project" class="btn border border-white/30 text-white" target="_blank" rel="noopener">WhatsApp us</a>'
       '</div></div></section>')


def render_post(p, template, live, blog_index):
    live_urls = {x["url"] for x in live} | set(re.findall(r'href="(/blog/[^"]+/)"', blog_index))
    body, toc = prepare_body(p, live_urls)
    words = len(text_of(body).split())
    p["words"] = words
    url = SITE + p["url"]
    cover = "/covers/blog-%s" % p["slug"]
    pub, upd = p["date"].isoformat(), p["updated_date"].isoformat()

    # --- head: reuse the template head, swap page-specific values
    head = template[:template.find("</head>")]
    head = re.sub(r"<title>.*?</title>", "<title>%s</title>" % esc(p["metaTitle"]), head, flags=re.S)
    for attr, val in [('name="description"', p["description"]), ('property="og:title"', p["metaTitle"]),
                      ('property="og:description"', p["description"]), ('property="og:url"', url),
                      ('property="og:image"', SITE + cover + ".jpg"), ('property="og:image:alt"', p["h1"]),
                      ('name="twitter:title"', p["metaTitle"]), ('name="twitter:description"', p["description"]),
                      ('name="twitter:image"', SITE + cover + ".jpg"),
                      ('property="article:published_time"', pub), ('property="article:modified_time"', upd)]:
        head = re.sub(r'(<meta %s content=")[^"]*(")' % re.escape(attr), lambda m: m.group(1) + esc(val) + m.group(2), head)
    head = re.sub(r'(<link rel="canonical" href=")[^"]*(")', lambda m: m.group(1) + url + m.group(2), head)
    head = re.sub(r'<link rel="preload" as="image"[^>]*data-hero=""/>',
                  '<link rel="preload" as="image" href="{c}-w1200.webp" imagesrcset="{c}-w480.webp 480w, {c}-w768.webp 768w, {c}-w1200.webp 1200w" '
                  'imagesizes="(min-width: 1024px) 600px, 100vw" fetchpriority="high" data-hero=""/>'.format(c=cover), head)

    # --- JSON-LD
    graph = {"@context": "https://schema.org", "@graph": [
        {"@type": "Article", "@id": url + "#article", "headline": p["h1"][:110], "description": p["description"],
         "image": [SITE + cover + ".jpg"], "datePublished": pub, "dateModified": upd, "mainEntityOfPage": url,
         "wordCount": words, "keywords": p["primaryKeyword"], "inLanguage": "en-IN",
         "author": {"@type": "Organization", "@id": SITE + "/#org", "name": "Adarsh Projects", "url": SITE + "/"},
         "publisher": {"@type": "Organization", "@id": SITE + "/#org", "name": "Adarsh Projects", "url": SITE + "/",
                       "logo": {"@type": "ImageObject", "url": SITE + "/icon-512.png", "width": 512, "height": 512}}},
        {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Home", "item": SITE + "/"},
            {"@type": "ListItem", "position": 2, "name": "Research", "item": SITE + "/blog/"},
            {"@type": "ListItem", "position": 3, "name": p["h1"], "item": url}]},
        {"@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": q["q"],
                                             "acceptedAnswer": {"@type": "Answer", "text": q["a"]}} for q in p["faq"]]}]}
    if p.get("sources"):
        graph["@graph"][0]["citation"] = [s["url"] for s in p["sources"]]
    ld = '<script type="application/ld+json">%s</script>' % json.dumps(graph, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")

    # --- related ("Keep reading"): live posts in the same cluster first, newest first, then existing guides
    same = [x for x in sorted(live, key=lambda x: x["date"], reverse=True) if x["cluster"] == p["cluster"] and x["slug"] != p["slug"]]
    cards = [card(x) for x in same[:6]]
    for u in [p["linksTo"]] + EXISTING_BY_CLUSTER.get(p["cluster"], []) + ["/blog/plot-vs-apartment-bangalore/", "/blog/plot-loan-vs-home-loan/"]:
        if len(cards) >= 3:
            break
        c = existing_card(blog_index, u) if u.startswith("/blog/") else ""
        if c and c not in cards:
            cards.append(c)
    more_label = p["section"][1]
    more = [x for x in same if x["section"] == p["section"]][:5]
    more_nav = ""
    if more:
        more_nav = ('<nav aria-label="More %s" class="card p-5"><p class="eyebrow">More %s</p><ul class="mt-3 space-y-2 text-sm">%s</ul></nav>'
                    % (esc(more_label), esc(more_label.lower()),
                       "".join('<li><a class="hover:text-forest hover:underline" href="%s">%s</a></li>' % (x["url"], esc(x["h1"])) for x in more)))

    sources = ""
    if p.get("sources"):
        sources = ('<section class="mt-10 rounded-2xl border border-line bg-white p-5 text-sm"><h2 class="font-sans text-base font-semibold">Sources</h2>'
                   '<ol class="mt-2 list-decimal space-y-1 pl-5 text-muted">%s</ol></section>'
                   % "".join('<li><a href="%s" target="_blank" rel="noopener" class="underline">%s</a></li>' % (esc(s["url"]), esc(s["label"])) for s in p["sources"]))

    main = (
        '<main id="main">' + ld +
        '<header class="border-b border-line bg-sand/50"><div class="container-x grid grid-cols-1 gap-8 py-8 md:grid-cols-[1fr_1.1fr] md:items-center md:py-12"><div>'
        '<nav aria-label="Breadcrumb" class="text-sm text-muted"><ol class="flex flex-wrap items-center gap-1"><li class="flex items-center gap-1"><a class="hover:underline" href="/">Home</a></li>'
        '<li class="flex items-center gap-1"><span aria-hidden="true">›</span><a class="hover:underline" href="/blog/">Research</a></li>'
        '<li class="flex items-center gap-1"><span aria-hidden="true">›</span><span aria-current="page" class="text-ink">%s</span></li></ol></nav>'
        '<p class="eyebrow mt-6">%s</p><h1 class="mt-2 text-3xl font-semibold leading-tight text-forest md:text-5xl">%s</h1>'
        '<p class="mt-4 text-sm text-muted">By Adarsh Projects Research Desk · Updated %s · %d min read</p></div>'
        '<img alt="%s" width="1200" height="630" decoding="async" class="w-full rounded-2xl shadow-lg" style="color:transparent" src="%s-w1200.webp" '
        'srcset="%s-w480.webp 480w, %s-w768.webp 768w, %s-w1200.webp 1200w" sizes="(min-width: 1024px) 600px, 100vw" fetchpriority="high" loading="eager"/></div></header>'
        % (esc(p["h1"]), esc(p["section"][1]), esc(p["h1"]), fmt_date(p["updated_date"]), p["mins"], esc(p["coverAlt"]), cover, cover, cover, cover) +
        '<div class="container-x grid grid-cols-1 gap-10 py-10 lg:grid-cols-[minmax(0,1fr)_320px]"><article>'
        '<div class="lg:hidden mb-6">%s</div>' % toc_html(toc) +
        '<div class="prose prose-article prose-headings:text-forest">%s</div>' % body +
        sources + faq_html(p["faq"]) +
        '<div class="mt-10"><div class="card flex items-start gap-4 p-5"><span class="flex h-12 w-12 shrink-0 items-center justify-center rounded-full bg-forest font-semibold text-white">AP</span>'
        '<div><p class="font-semibold">Adarsh Projects Research Desk</p><p class="text-xs text-muted">Channel-partner research team · Last reviewed %s</p>'
        '<p class="mt-1 text-sm text-muted">We track K-RERA filings, price sheets and site progress for every Adarsh project in Bengaluru.</p></div></div></div>'
        % fmt_date(p["updated_date"]) +
        '<p class="mt-4 text-xs text-muted">This guide is general information, not legal, tax or investment advice. Rules and rates change; check the current figure with the source before you act.</p>'
        '</article><aside class="space-y-6 lg:sticky lg:top-24 lg:h-fit"><div class="hidden lg:block">%s</div>%s%s</aside></div>' % (toc_html(toc), more_nav, SIDE_FORM) +
        '<div class="container-x space-y-12">' +
        ('<section><h2 class="text-2xl font-semibold text-forest">Keep reading</h2><div class="mt-5 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">%s</div></section>' % "".join(cards) if cards else "") +
        CTA + '</div></main>')

    tail = template[template.find("</main>") + len("</main>"):]
    return head + "</head>" + template[template.find("</head>") + 7:template.find("<main")] + main + tail


# ---------------------------------------------------------------- index, sitemaps
def update_blog_index(idx, live):
    for p in sorted(live, key=lambda x: x["date"]):  # oldest first, each inserted at the front → newest first
        sid, label = p["section"]
        if 'href="%s"' % p["url"] in idx:
            continue
        sec = re.search(r'<section id="%s"[^>]*>.*?<div class="mt-5 grid[^"]*">' % re.escape(sid), idx, re.S)
        if not sec:
            new = ('<section id="%s" class="mt-14 scroll-mt-24"><h2 class="text-2xl font-semibold text-forest">%s</h2>'
                   '<div class="mt-5 grid gap-6 sm:grid-cols-2 lg:grid-cols-3"></div></section>' % (sid, esc(label)))
            last = idx.rfind("</section>", 0, idx.find("</main>")) + len("</section>")
            idx = idx[:last] + new + idx[last:]
            sec = re.search(r'<section id="%s"[^>]*>.*?<div class="mt-5 grid[^"]*">' % re.escape(sid), idx, re.S)
        idx = idx[:sec.end()] + card(p) + idx[sec.end():]
    # topic chips with live counts
    chips = []
    for sid, label in re.findall(r'<section id="([^"]+)" class="mt-14[^"]*"><h2[^>]*>(.*?)</h2>', idx):
        block = re.search(r'<section id="%s".*?</section>' % re.escape(sid), idx, re.S).group(0)
        chips.append('<a href="#%s" class="chip">%s<!-- --> · <!-- -->%d</a>' % (sid, label, block.count('class="card group')))
    idx = re.sub(r'(<nav class="mt-6 flex flex-wrap gap-2" aria-label="Topics">).*?(</nav>)', lambda m: m.group(1) + "".join(chips) + m.group(2), idx, flags=re.S)
    return idx


def update_sitemap_xml(sm, live):
    add = ""
    for p in sorted(live, key=lambda x: x["date"]):
        loc = SITE + p["url"]
        if "<loc>%s</loc>" % loc in sm:
            continue
        add += ("<url>\n<loc>%s</loc>\n<image:image>\n<image:loc>%s/covers/blog-%s.jpg</image:loc>\n</image:image>\n<lastmod>%s</lastmod>\n</url>\n"
                % (loc, SITE, p["slug"], p["updated_date"].isoformat()))
    return sm.replace("</urlset>", add + "</urlset>")


def update_html_sitemap(page, live):
    m = re.search(r'(<a[^>]*href="/blog/plot-loan-vs-home-loan/"[^>]*>.*?</a>\s*</li>)', page, re.S)
    if not m:
        return page
    li_tpl = re.search(r'<li[^>]*>\s*<a[^>]*href="/blog/plot-loan-vs-home-loan/"[^>]*>.*?</a>\s*</li>', page, re.S).group(0)
    adds = ""
    for p in sorted(live, key=lambda x: x["date"]):
        if 'href="%s"' % p["url"] in page:
            continue
        adds += re.sub(r'href="/blog/plot-loan-vs-home-loan/"', 'href="%s"' % p["url"],
                       re.sub(r">[^<>]*</a>", ">%s</a>" % esc(p["h1"]), li_tpl, count=1))
    i = page.find(li_tpl) + len(li_tpl)
    return page[:i] + adds + page[i:]


# ---------------------------------------------------------------- main
def main():
    day = today()
    cal, posts, problems = load_posts(day)
    live = [p for p in posts if p["live"]]
    for p in posts:
        p["mins"] = max(3, round(len(text_of(p["body"]).split()) / 200))
    unpublished = [e["slug"] for e in cal if dt.date.fromisoformat(e["publishDate"][:10]) > day or e["slug"] not in {p["slug"] for p in live}]
    copy_site(unpublished)

    template = open(os.path.join(ROOT, TEMPLATE), encoding="utf-8").read()
    blog_index = open(os.path.join(ROOT, "blog/index.html"), encoding="utf-8").read()
    for p in live:
        out = os.path.join(DIST, "blog", p["slug"], "index.html")
        os.makedirs(os.path.dirname(out), exist_ok=True)
        open(out, "w", encoding="utf-8").write(render_post(p, template, live, blog_index))
    open(os.path.join(DIST, "blog/index.html"), "w", encoding="utf-8").write(update_blog_index(blog_index, live))
    sm = open(os.path.join(DIST, "sitemap.xml"), encoding="utf-8").read()
    open(os.path.join(DIST, "sitemap.xml"), "w", encoding="utf-8").write(update_sitemap_xml(sm, live))
    hs = os.path.join(DIST, "sitemap/index.html")
    page = open(hs, encoding="utf-8").read()
    open(hs, "w", encoding="utf-8").write(update_html_sitemap(page, live))

    print("Build date (IST): %s" % day)
    print("Scheduled posts live: %d of %d written (%d in calendar)" % (len(live), len(posts), len(cal)))
    nxt = sorted((p for p in posts if not p["live"]), key=lambda x: x["date"])
    if nxt:
        print("Next post: %s on %s" % (nxt[0]["url"], nxt[0]["date"]))
    for pr in problems:
        print("WARNING: " + pr)
    print("Output: dist/")


if __name__ == "__main__":
    sys.exit(main())
