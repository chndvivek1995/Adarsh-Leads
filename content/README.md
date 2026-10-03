# Scheduled blog posts

New blog posts are written ahead of time and go live one by one on their publish dates.

| File | What it is |
|---|---|
| `content/blog-calendar.json` | The schedule: one entry per post with `n`, `publishDate` (IST), `title` (= H1), `primaryKeyword`, `slug`, `cluster`, `linksTo`. Six H1s were adjusted from the original calendar so they contain their keyword; the original wording is kept as `calendarTitle`. |
| `content/posts/<slug>.html` | One post: a `---json` header (`metaTitle`, `h1`, `description`, `coverAlt`, `faq`, `sources`) and the body HTML. |
| `covers/blog-<slug>.jpg` (+ `-w480/-w768/-w1200.webp`) | Cover and share image. Not published until the post's date. |
| `tools/build.py` | Builds the deployable site into `dist/`. Vercel runs it on every deploy. |
| `tools/validate-post.py` | Checks a post against the writing and SEO rules. |
| `.github/workflows/daily-publish.yml` | Calls the Vercel deploy hook at 06:00 IST every day. |

## How a post goes live

1. Every deploy, `tools/build.py` copies the site into `dist/` and adds only the posts whose `publishDate` is today or earlier in IST.
   Those posts get their page, a card on `/blog/` (in their category), an entry in `sitemap.xml` and on `/sitemap/`,
   and appear in other posts' "Keep reading" blocks. A post dated in the future is in none of these places, and its URL returns 404.
2. A link inside a post to another scheduled post that is not live yet is turned into plain text until that post goes live.
3. The GitHub Action triggers a fresh deploy every morning at 06:00 IST, so the day's post appears on its own.

## One-time setup (owner)

1. Vercel → Project → Settings → Git → **Deploy Hooks** → create a hook named `daily-publish` for branch `main`. Copy the URL.
2. GitHub → repo → Settings → Secrets and variables → Actions → **New repository secret**: `VERCEL_DEPLOY_HOOK_URL` = that URL.
3. GitHub → repo → Actions → `daily-publish` → **Run workflow** once to test it. The run summary shows what went live.

## Everyday commands

```
python3 tools/validate-post.py <slug>                 # check one post
BUILD_DATE=2026-11-20 python3 tools/build.py          # build the site as it will look on a date
python3 tools/check-site.py dist                      # SEO / link / schema checks on the build
python3 -m http.server 4901 --directory dist          # preview at http://localhost:4901
```

To move a post, change its `publishDate` in `content/blog-calendar.json`. To pull a post, delete or rename its file in `content/posts/` (the build skips posts with no file and warns if one is due).
