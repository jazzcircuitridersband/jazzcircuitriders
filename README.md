# jazzcircuitriders.com

The band's website. Hosted free on GitHub Pages — every commit that passes
the checks goes live in about two minutes. A commit that fails them doesn't.

**Live:** https://jazzcircuitriders.com

---

## What's in here

**The site**

```
index.html              the entire site — styles are inside it
assets/js/main.js       the script. Kept in a file so the page can refuse inline script
shows.json              the only file edited routinely
404.html                shown when a URL doesn't exist
assets/audio/           MP3s
assets/img/             photos and logo
```

**Icons**

```
favicon.ico             browser tabs — Safari ignores SVG, so this one matters
favicon.svg             browser tabs everywhere else
apple-touch-icon.png    iOS home screen
manifest.webmanifest    Android home screen
```

**Publishing tools** — run by the checks, never by hand

```
tools/bake_shows.py     writes the dates into the page when it publishes
tools/layout_check.mjs  checks nothing is wider than a phone, in a real browser
```

**Search engines**

```
robots.txt              tells crawlers what to index
sitemap.xml             update lastmod on real content changes
```

**Machinery — don't delete these**

```
CNAME                   the custom domain. Delete it and the site stops working.
.nojekyll               stops GitHub running the site through Jekyll. Empty on purpose.
test_site.py            checks the site before it goes out
.github/workflows/      runs those checks, and publishes only when they pass
```

Everything except the `assets/` folders must stay at the **root**. `robots.txt`,
`404.html` and `.nojekyll` are only recognised there.

---

## Adding a show

Edit **`shows.json`**. Nothing else.

Tap the file → **pencil icon** → edit → **Commit changes**. Works from a phone.

```json
[
  {
    "date": "2026-01-15",
    "venue": "Venue Name",
    "city": "Town, ST",
    "time": "7:30 – 9:00 PM"
  }
]
```

**Required:** `date`, `venue`, `city`.
**Optional:** `time`, `cover`, `note`, `link`, `linkText`, `venueUrl`,
`poster`, `posterAlt`.

| Field | What it does |
|---|---|
| `time` | A start, or a range when the finish matters: `"7:30 PM"`, `"9:00 - 11:00 PM"`. Write it like that and Google's event listing gets the right time. |
| `cover` | Shows beside the time. `"$10 suggested"`, `"No cover"`. |
| `note` | A line under the city — a guest player, an unusual detail. |
| `link` | A Facebook event, tickets, anything. |
| `linkText` | The words people click. Defaults to "Details". |
| `venueUrl` | Makes the venue name itself a link. |
| `poster` | Artwork for that date, e.g. `"assets/img/poster-oct3.webp"`. |
| `posterAlt` | What the poster says, for screen readers and for search. |

Rules that matter:

- Keys are **lowercase**. `date` must be `YYYY-MM-DD`.
- Every link must start with **`https://`**. Anything else (including `http://`)
  fails the check and isn't published; the page also refuses to turn it into a link.
- A `poster` must be a **900 × 900 `.webp`** living in `assets/img/`. The
  page shows it at 300px and enlarges it in place when clicked — it never
  navigates away. The test suite fails the build if the size is wrong or
  the file is missing.
- Comma after every entry **except the last one**.
- **Past dates disappear on their own.** Never delete anything.
- **Only confirmed dates go in here.** Un-announcing is worse than announcing late.

---

## Linking to a section

These work as deep links and **must never be renamed** — they're in posts and
printed material, and those links are permanent.

`#listen` · `#circuit` · `#riders` · `#booking`

Content inside a section can be rearranged freely. Only the id is a promise.
`test_site.py` fails the build if one disappears.

---

## What the site does on its own

**No dates booked?** The dates section stays visible and invites booking. That's
deliberate — an empty calendar reads as availability, not inexperience.

**Audio doesn't load until you press play.** Durations show a dash until then.
Loading it up front meant 22MB downloaded by every visitor and a page that took
52 seconds to finish.

**Dates are in the page itself.** When the site publishes, the upcoming dates
from `shows.json` are written into the HTML, with event listings for Google
(private events are left out of those). So the dates show up in link
previews and with scripts off, not just after the page loads. Passed dates
drop off the page straight away in a browser, and from the HTML itself at the
next publish; it republishes every Monday morning on its own to make sure.

**`shows.json` broken?** A missing or extra comma fails the check, so the broken
version never goes live: the site keeps the last dates that worked, and you get
an email naming the problem.

---

## The automated check

Every commit runs `test_site.py` on GitHub's servers, and the site is only
published if it passes. Look at the **Actions** tab: green tick means it's
live, red X means **nothing was published** and the site is still the last
version that passed. Whoever pushed it gets an email.

**A red X never takes the site down.** It means your change is waiting, not
lost. Fix the line the failure names and commit again.

What it checks, among other things:

- `shows.json` reads cleanly, every poster exists, and every link starts with `https://`
- No script is written straight into the page. The page only runs its own
  `assets/js/main.js`, so a bad link or pasted text can't run as code
- Nothing is wider than a small phone screen (320px), measured in a real browser
- The dates can be written into the page, with valid event listings for Google

Click into a failed run and read the failure. It names the problem in plain
language and, for `shows.json`, says exactly what's wrong with which entry.

Run it yourself before committing: `python3 test_site.py`

---

## Adding media

**Photos** → `assets/img/`
WebP, under 250KB. Process at squoosh.app — runs in your browser, nothing gets
uploaded. Generate at about 3× the size it'll be shown at.

**Music** → `assets/audio/`
MP3 at 192kbps, under 15MB. Match loudness across tracks — Audacity: Effect →
Volume and Compression → Loudness Normalization → −14 LUFS. Filenames must
match the `data-src` values in `index.html`.

---

## Please don't

- Rename or move `index.html` — it must stay at the root
- Delete `CNAME` or `.nojekyll`
- Use `../` in any file path — breaks when served from a subfolder
- Add `{{` or `{%` anywhere — those can fail the build
- Add a `<script>` with code inside it to `index.html` — the page blocks it on
  purpose. Code goes in `assets/js/main.js`
- Change the two GitHub settings below

---

## Two GitHub settings that must stay this way

**Settings → Pages → Source: GitHub Actions.** This is what makes a red X stop
a publish. Set back to "Deploy from a branch", the site publishes everything
again, checked or not.

**Settings → Rules → Rulesets → Protect main.** Stops anyone, or any tool,
deleting `main` or overwriting its history. Editing, committing and merging
work exactly as before.

---

## After any edit

**Open the live site and check.** Thirty seconds now beats a season of wrong dates.

---

## Backing out

Every change from December 2026 on can be undone from a phone, without
touching a file. The version from before those changes is commit `ee71c62`
(Dec 15, 2026), still in the history.

**Undo one pull request:** the December 2026 changes are pull requests #1
(publish only when checks pass), #2 (script and link safety) and #3 (dates in
the page, phone layout). Open one under **Pull requests → Closed** →
**Revert** → **Create pull request** → **Merge**. The site republishes
without that change in about two minutes. Each one reverts on its own.

**If publishing itself misbehaves** (nothing goes live, or the Actions tab
stays red for a reason that isn't your edit): Settings → **Pages** → Source →
**Deploy from a branch** → `main` / `(root)` → **Save**. The site is back to
publishing every commit straight from `main`, the way it always did. Then
revert the pull request that added `deploy.yml`.

