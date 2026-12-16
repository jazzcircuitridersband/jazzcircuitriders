#!/usr/bin/env python3
"""
Last touches on the published copy of the site.

    python3 tools/finish_page.py _site

Runs in the publish workflow after the dates are baked in. The repo copy
is never changed.

1. Years. <span data-since="1985">Forty-one</span> becomes the right number
   for this year, written the same way (words or digits, capitalised or not).
2. sitemap.xml lastmod becomes the date of the commit being published.
3. Notes in the source stay in the repo for whoever edits the site; the
   published HTML, CSS and script go out without them.
"""
import datetime as dt
import os, re, subprocess, sys
from zoneinfo import ZoneInfo

TZ = ZoneInfo('America/Detroit')
ONES = ['zero', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine',
        'ten', 'eleven', 'twelve', 'thirteen', 'fourteen', 'fifteen', 'sixteen',
        'seventeen', 'eighteen', 'nineteen']
TENS = ['', '', 'twenty', 'thirty', 'forty', 'fifty', 'sixty', 'seventy', 'eighty', 'ninety']


def words(n):
    if n < 20:
        return ONES[n]
    if n < 100:
        return TENS[n // 10] + ('-' + ONES[n % 10] if n % 10 else '')
    return str(n)


def years(page, year):
    def sub(m):
        since, old = int(m.group(2)), m.group(3)
        n = year - since
        if old.strip().isdigit():
            new = str(n)
        else:
            new = words(n)
            if old[:1].isupper():
                new = new[:1].upper() + new[1:]
        return m.group(1) + new + m.group(4)
    return re.sub(r'(<span data-since="(\d{4})">)([^<]*)(</span>)', sub, page)


def strip_html_comments(page):
    # Leave conditional/marker-free comments only; nothing else needs to ship.
    return re.sub(r'<!--(?!\[if).*?-->\n?', '', page, flags=re.S)


def strip_css_comments(page):
    def clean(m):
        return m.group(1) + re.sub(r'/\*.*?\*/', '', m.group(2), flags=re.S) + m.group(3)
    return re.sub(r'(<style[^>]*>)(.*?)(</style>)', clean, page, flags=re.S)


def strip_js_comments(js):
    """Whole-line // comments and /* */ blocks that start a line. Anything
    sharing a line with code is left alone, so a URL in a string can't be cut."""
    js = re.sub(r'^[ \t]*/\*(?:(?!\*/).)*\*/[ \t]*\n', '', js, flags=re.S | re.M)
    js = re.sub(r'^[ \t]*//[^\n]*\n', '', js, flags=re.M)
    return js


def tidy(text):
    text = re.sub(r'[ \t]+\n', '\n', text)
    return re.sub(r'\n{3,}', '\n\n', text)


def last_commit_date(repo):
    try:
        out = subprocess.run(['git', '-C', repo, 'log', '-1', '--format=%cs'],
                             capture_output=True, text=True, check=True).stdout.strip()
        if re.fullmatch(r'\d{4}-\d{2}-\d{2}', out):
            return out
    except (OSError, subprocess.CalledProcessError):
        pass
    return dt.datetime.now(TZ).date().isoformat()


def main(argv):
    if len(argv) != 2:
        raise SystemExit('usage: python3 tools/finish_page.py path/to/_site')
    site = argv[1]
    repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    year = dt.datetime.now(TZ).year

    for name in ('index.html', '404.html'):
        p = os.path.join(site, name)
        if not os.path.exists(p):
            continue
        with open(p, encoding='utf-8') as f:
            page = f.read()
        page = tidy(strip_css_comments(strip_html_comments(years(page, year))))
        with open(p, 'w', encoding='utf-8') as f:
            f.write(page)

    js = os.path.join(site, 'assets', 'js', 'main.js')
    if os.path.exists(js):
        with open(js, encoding='utf-8') as f:
            text = tidy(strip_js_comments(f.read()))
        with open(js, 'w', encoding='utf-8') as f:
            f.write(text)

    sm = os.path.join(site, 'sitemap.xml')
    if os.path.exists(sm):
        with open(sm, encoding='utf-8') as f:
            text = f.read()
        text = re.sub(r'<lastmod>[^<]*</lastmod>', '<lastmod>' + last_commit_date(repo) + '</lastmod>', text)
        with open(sm, 'w', encoding='utf-8') as f:
            f.write(text)
    print(f'finish: years as of {year}, notes removed, sitemap dated')


if __name__ == '__main__':
    main(sys.argv)
