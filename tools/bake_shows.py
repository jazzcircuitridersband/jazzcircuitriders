#!/usr/bin/env python3
"""
Bake the upcoming dates from shows.json into index.html.

    python3 tools/bake_shows.py _site/index.html

Runs inside the publish workflow, on the COPY of the site that gets
published. The index.html in the repo is never rewritten, so shows.json
stays the only file anyone edits.

Why: the dates used to exist only after JavaScript ran. Link previews, most
crawlers and anyone with scripts off saw "Loading dates..." forever, and
there was no Event data for Google's event listings.

The rows written here must be IDENTICAL to what render() in
assets/js/main.js draws, because the script redraws the list on load (and
drops any date that passed since the last publish). tools/layout_check.mjs
compares the two and fails the build if they ever differ. If you change one,
change the other.

Standard library only. Exits non-zero, and so blocks the publish, if the
markers are missing or shows.json can't be read.
"""
import datetime as dt
import html as _html
import json, os, re, sys
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TZ = ZoneInfo('America/Detroit')      # the band's dates are Michigan dates
SITE = 'https://jazzcircuitriders.com/'
BAND = 'Jazz Circuit Riders'

LIST_RE = re.compile(r'(<ol class="shows" id="shows-list">)(.*?)(</ol>)', re.S)
LD_MARK = '<!-- events:ld -->'

MONTHS = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec']
DAYS = ['Mon','Tue','Wed','Thu','Fri','Sat','Sun']      # Python weekday() order


def esc(v):
    """Same four replacements as esc() in main.js, nothing more."""
    s = '' if v is None else str(v)
    return s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;')


SAFE_URL = re.compile(r'^https://[^\s"\'<>]+$', re.I)
SAFE_PATH = re.compile(r'^[a-z0-9][\w\-./]*$', re.I)

def safe_url(u):
    """Same rule as safeUrl() in main.js and url_is_safe() in test_site.py."""
    u = '' if u is None else str(u).strip()
    if SAFE_URL.match(u) or (SAFE_PATH.match(u) and '..' not in u):
        return u
    return ''


def parse_date(s):
    y, m, d = (int(x) for x in str(s).split('-'))
    return dt.date(y, m, d)


def _natural(s):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r'(\d+)', str(s))]


def upcoming(shows, today):
    rows = [s for s in shows if isinstance(s, dict) and parse_date(s['date']) >= today]
    def first_time(s):
        t = s.get('time') or ''
        return t[0] if isinstance(t, list) and t else t
    return sorted(rows, key=lambda s: (parse_date(s['date']), _natural(first_time(s))))


def row_html(s):
    """Mirror of the map() in render(), main.js. Order of attributes, spacing
    and entities match character for character."""
    d = parse_date(s['date'])
    date = ('<span class="show-day">' + DAYS[d.weekday()] + '</span>'
            + '<span class="show-num">' + MONTHS[d.month - 1] + ' ' + str(d.day) + '</span>')

    bits = []
    if s.get('time'):
        times = s['time'] if isinstance(s['time'], list) else [s['time']]
        # House style for ranges: a short dash, no spaces ("5–7 PM"). Same as main.js.
        bits.append('<span class="show-set-break"></span>'.join(
            esc(re.sub(r'\s*[-\u2013\u2014]\s*', '\u2013', str(t))) for t in times))
    if s.get('cover'):
        bits.append('<span class="show-cover">' + esc(s['cover']) + '</span>')
    link, venue_url = safe_url(s.get('link')), safe_url(s.get('venueUrl'))
    map_url, poster_url = safe_url(s.get('mapUrl')), safe_url(s.get('poster'))
    if link:
        bits.append('<a href="' + esc(link) + '" target="_blank" '
                    'rel="noopener noreferrer">' + esc(s.get('linkText') or 'Details') + '</a>')
    right = '<span class="show-sep">&middot;</span>'.join(bits)

    poster = ''
    if poster_url:
        palt = s.get('posterAlt') or ('Poster for Jazz Circuit Riders at ' + str(s.get('venue')) + ', '
                                      + MONTHS[d.month - 1] + ' ' + str(d.day))
        poster = ('<a class="show-poster" href="' + esc(poster_url) + '" '
                  'aria-label="' + esc(palt) + ' &ndash; enlarge">'
                  '<img src="' + esc(poster_url) + '" alt="" '
                  'width="900" height="900" loading="lazy" decoding="async">'
                  '</a>')

    venue = ('<a href="' + esc(venue_url) + '" target="_blank" rel="noopener noreferrer">'
             + esc(s.get('venue')) + '</a>') if venue_url else esc(s.get('venue'))
    addr = ''
    if s.get('address'):
        inner = ('<a href="' + esc(map_url) + '" target="_blank" '
                 'rel="noopener noreferrer">' + esc(s['address']) + '</a>') if map_url else esc(s['address'])
        addr = '<span class="show-addr">' + inner + '</span>'
    note = '<span class="show-note">' + esc(s['note']) + '</span>' if s.get('note') else ''

    return ('<li class="show">'
            + '<span class="show-date">' + date + '</span>'
            + '<span class="show-venue">' + venue
            + '<span class="show-city">' + esc(s.get('city')) + addr + note + '</span>'
            + '</span>'
            + '<span class="show-right">' + right + '</span>'
            + poster
            + '</li>')


EMPTY = ('<li class="shows-status">We&rsquo;re booking now. Confirmed dates appear here. '
         '<a href="#booking">Get yours on the calendar.</a></li>')


# ------------------------------------------------------------ Event data
CLOCK = re.compile(r'^\s*(\d{1,2})(?::(\d{2}))?\s*([ap]\.?m\.?)?\s*$', re.I)

def _clock(text, meridiem=None):
    m = CLOCK.match(text)
    if not m:
        return None, None
    h, mins, ap = int(m.group(1)), int(m.group(2) or 0), (m.group(3) or meridiem or '')
    ap = ap.lower().replace('.', '')
    if not ap or h > 12 or mins > 59:
        return None, None
    h = h % 12 + (12 if ap == 'pm' else 0)
    return dt.time(h, mins), ap


def time_span(t):
    """'7:30 PM' -> (19:30, None); '9:00 - 11:00 PM' -> (21:00, 23:00);
    '5 – 7 PM' -> (17:00, 19:00). Anything else -> (None, None), and the
    event is published with a date and no time rather than a wrong one."""
    parts = re.split(r'\s*[-–—]\s*|\s+to\s+', str(t).strip())
    if len(parts) == 1:
        start, _ = _clock(parts[0])
        return start, None
    if len(parts) == 2:
        end, ap = _clock(parts[1])
        start, _ = _clock(parts[0], ap)
        if start and end and start > end:          # "11 - 1 AM": crosses midnight
            start, _ = _clock(parts[0], 'am' if ap == 'pm' else 'pm')
        return start, end
    return None, None


def _iso(day, t):
    if t is None:
        return day.isoformat()
    return dt.datetime.combine(day, t, TZ).isoformat(timespec='minutes')


def event(s):
    """One MusicEvent per public date. Private events get none: there is
    nothing for a stranger to attend, and Google flags events without a
    public place."""
    if re.search(r'\bprivate\b', str(s.get('venue', '')), re.I):
        return None
    day = parse_date(s['date'])
    times = s.get('time') or []
    times = times if isinstance(times, list) else [times]
    start = time_span(times[0])[0] if times else None
    end = time_span(times[-1])[1] if times else None
    if end and start and end < start:
        end_day = day + dt.timedelta(days=1)
    else:
        end_day = day

    city, _, region = str(s.get('city', '')).partition(',')
    address = {'@type': 'PostalAddress', 'addressLocality': city.strip(),
               'addressRegion': region.strip(), 'addressCountry': 'US'}
    if s.get('address'):
        address['streetAddress'] = str(s['address']).split(',')[0].strip()
        z = re.search(r'\b(\d{5})(?:-\d{4})?\b', str(s['address']))
        if z:
            address['postalCode'] = z.group(1)
    place = {'@type': 'Place', 'name': s.get('venue'), 'address': address}
    if safe_url(s.get('venueUrl')).startswith('https://'):
        place['url'] = s['venueUrl']

    ev = {
        '@type': 'MusicEvent',
        'name': BAND + ' at ' + str(s.get('venue')),
        'startDate': _iso(day, start),
        'eventStatus': 'https://schema.org/EventScheduled',
        'eventAttendanceMode': 'https://schema.org/OfflineEventAttendanceMode',
        'location': place,
        'performer': {'@type': 'MusicGroup', 'name': BAND, 'url': SITE},
        'organizer': {'@type': 'MusicGroup', 'name': BAND, 'url': SITE},
        'url': safe_url(s.get('link')) if safe_url(s.get('link')).startswith('https://') else SITE + '#circuit',
    }
    if end:
        ev['endDate'] = _iso(end_day, end)
    if s.get('note'):
        ev['description'] = str(s['note'])
    p = safe_url(s.get('poster'))
    if p:
        ev['image'] = p if p.startswith('https://') else SITE + p
    price = re.search(r'\$\s*(\d+(?:\.\d{2})?)', str(s.get('cover') or ''))
    if price:
        ev['offers'] = {'@type': 'Offer', 'price': price.group(1), 'priceCurrency': 'USD',
                        'url': ev['url'], 'availability': 'https://schema.org/InStock'}
    elif re.search(r'\bno cover\b|\bfree\b', str(s.get('cover') or ''), re.I):
        ev['isAccessibleForFree'] = True
    return ev


def events_ld(rows):
    evs = [e for e in (event(s) for s in rows) if e]
    if not evs:
        return ''
    data = {'@context': 'https://schema.org', '@graph': evs}
    # "</" can't appear inside a script block; escape it the JSON way.
    text = json.dumps(data, indent=2, ensure_ascii=False).replace('</', '<\\/')
    return '<script type="application/ld+json" id="events-ld">\n' + text + '\n</script>'


# ------------------------------------------------------------------- bake
def bake(page, shows, today):
    rows = upcoming(shows, today)
    inner = ''.join(row_html(s) for s in rows) if rows else EMPTY
    if not LIST_RE.search(page):
        raise SystemExit('bake: <ol class="shows" id="shows-list"> not found in index.html')
    if LD_MARK not in page:
        raise SystemExit('bake: the ' + LD_MARK + ' marker is missing from <head>')
    page = LIST_RE.sub(lambda m: m.group(1) + inner + m.group(3), page, count=1)
    return page.replace(LD_MARK, events_ld(rows), 1), rows


def main(argv):
    if len(argv) != 2:
        raise SystemExit('usage: python3 tools/bake_shows.py path/to/index.html')
    target = argv[1]
    shows = json.load(open(os.path.join(os.path.dirname(os.path.abspath(target)), 'shows.json'),
                           encoding='utf-8'))
    today = dt.datetime.now(TZ).date()
    page, rows = bake(open(target, encoding='utf-8').read(), shows, today)
    with open(target, 'w', encoding='utf-8') as f:
        f.write(page)
    public = sum(1 for s in rows if event(s))
    print(f'bake: {len(rows)} upcoming date(s), {public} with Event data, as of {today}')


if __name__ == '__main__':
    main(sys.argv)
