#!/usr/bin/env python3
"""
Hidden-content check: lists anything stored inside media files that a visitor
does not see on the page but can read by downloading the file.

    python3 tools/hidden_content_check.py            # scan this repo
    python3 tools/hidden_content_check.py some/dir   # scan any folder
    python3 tools/hidden_content_check.py --json     # machine-readable
    python3 tools/hidden_content_check.py --strict   # exit 1 on a label or location

What it looks for, by reading each file's own structure (not by guessing at
loose bytes, which gives false alarms inside compressed video):
  label     content credentials (C2PA / JUMBF), or XMP that marks a file as
            made or changed by software such as an AI tool
  location  GPS position in EXIF or XMP
  info      everything else: EXIF camera data, XMP, IPTC, comments, text
            chunks, audio tags (ID3), video tags, PDF document info

It only reports. It never changes or removes anything. Deciding what to do
with a finding is a person's job.

Known findings live in tools/hidden_content_known.json, recorded by file
content (sha256). A finding is "new" when that exact file is not recorded
there, so a re-exported image that is labelled again still counts as new.
To record the current state after reviewing it:

    python3 tools/hidden_content_check.py --record

Standard library only, so the same file can be copied into any other site.
"""
import argparse, hashlib, json, os, re, struct, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KNOWN = os.path.join(ROOT, 'tools', 'hidden_content_known.json')
SKIP_DIRS = {'.git', 'node_modules', '__pycache__', '_site'}
MEDIA = {
    '.jpg': 'jpeg', '.jpeg': 'jpeg', '.png': 'png', '.webp': 'riff', '.avif': 'bmff',
    '.heic': 'bmff', '.gif': 'gif', '.mp4': 'bmff', '.m4a': 'bmff', '.m4v': 'bmff',
    '.mov': 'bmff', '.mp3': 'mp3', '.wav': 'riff', '.pdf': 'pdf', '.svg': 'svg',
    '.ico': 'ico', '.tif': 'tiff', '.tiff': 'tiff', '.webm': 'webm',
}
C2PA_UUID = bytes.fromhex('d8fec3d61b0e483c92975828877ec481')
XMP_UUID = bytes.fromhex('be7acfcb97a942e89c71999491e3afac')
# XMP values that say "software made or changed this".
AI_XMP = re.compile(rb'trainedAlgorithmicMedia|compositeWithTrainedAlgorithmicMedia|'
                    rb'algorithmicMedia|compositeSynthetic|DigitalSourceType', re.I)


class Findings:
    def __init__(self):
        self.items = []

    def add(self, level, what, detail=''):
        self.items.append({'level': level, 'what': what, 'detail': detail.strip()[:300]})


def printable(b, n=5):
    return [s.decode('ascii', 'replace') for s in re.findall(rb'[ -~]{%d,}' % n, b)]


def describe_c2pa(blob):
    """Pull the human-readable parts of a content-credentials block."""
    s = printable(blob, 4)
    keep = []
    for t in s:
        for key in ('description', 'softwareAgent', 'claim_generator', 'Content Signing',
                    'Root CA', 'c2pa.created', 'c2pa.edited', 'c2pa.opened', 'trainedAlgorithmic',
                    'provided', 'origin'):
            if key in t:
                keep.append(t)
                break
    text = ' | '.join(dict.fromkeys(keep))
    # The readable sentence usually sits after the word "description".
    m = re.search(r'description.?.?([A-Z][^|]{10,200}?\.)', text)
    who = re.findall(r'(?:CN=)?([A-Z][\w ,.]+(?:Content Signing|Root CA))', text)
    out = []
    if m:
        out.append('says: "' + m.group(1).strip() + '"')
    if who:
        out.append('signed by: ' + ', '.join(dict.fromkeys(w.strip() for w in who)))
    return '; '.join(out) or text[:200]


def check_xmp(f, blob, where):
    if AI_XMP.search(blob):
        m = AI_XMP.search(blob)
        f.add('label', f'XMP marks this file as software-made ({where})', m.group(0).decode())
    if re.search(rb'exif:GPS(Latitude|Longitude)', blob):
        f.add('location', f'GPS position in XMP ({where})')
    tool = re.search(rb'(?:xmp:CreatorTool|photoshop:History)[=>"\s]+([^<"]{1,80})', blob)
    f.add('info', f'XMP metadata ({where})', ('made with: ' + tool.group(1).decode('utf-8', 'replace')) if tool else '')


def check_exif(f, blob, where):
    # TIFF header, then IFD0; tag 0x8825 = GPS, 0x0131 = Software, 0x010f = Make
    i = blob.find(b'II*\x00')
    j = blob.find(b'MM\x00*')
    k = min(x for x in (i, j, 10**9) if x >= 0)
    if k == 10**9:
        f.add('info', f'EXIF block ({where})')
        return
    t = blob[k:]
    e = '<' if t[:2] == b'II' else '>'
    tags = []
    try:
        off = struct.unpack(e + 'I', t[4:8])[0]
        n = struct.unpack(e + 'H', t[off:off + 2])[0]
        for x in range(n):
            tag = struct.unpack(e + 'H', t[off + 2 + 12 * x: off + 4 + 12 * x])[0]
            tags.append(tag)
    except Exception:
        pass
    if 0x8825 in tags:
        f.add('location', f'GPS position in EXIF ({where})')
    names = {0x010f: 'camera make', 0x0110: 'camera model', 0x0131: 'software',
             0x0132: 'date', 0x013b: 'artist', 0x8298: 'copyright', 0x9286: 'comment'}
    found = [names[t] for t in tags if t in names]
    f.add('info', f'EXIF metadata ({where})', ', '.join(found))


def scan_jpeg(d, f):
    i = 2
    while i + 4 <= len(d) and d[i] == 0xFF:
        m = d[i + 1]
        if m in (0xD9, 0xDA):
            break
        if 0xD0 <= m <= 0xD7 or m == 0x01:
            i += 2
            continue
        n = struct.unpack('>H', d[i + 2:i + 4])[0]
        seg = d[i + 4:i + 2 + n]
        if m == 0xE1 and seg.startswith(b'Exif'):
            check_exif(f, seg, 'APP1')
        elif m == 0xE1 and b'ns.adobe.com/xap' in seg[:60]:
            check_xmp(f, seg, 'APP1')
        elif m == 0xEB and (b'jumb' in seg[:40] or b'c2pa' in seg[:80]):
            f.add('label', 'Content credentials (C2PA)', describe_c2pa(d[i:]))
        elif m == 0xED:
            f.add('info', 'IPTC / Photoshop block (APP13)')
        elif m == 0xFE:
            f.add('info', 'Comment', seg.decode('latin-1')[:120])
        elif m == 0xE2 and seg.startswith(b'MPF'):
            f.add('info', 'Extra embedded image (MPF)')
        i += 2 + n


def scan_png(d, f):
    i = 8
    while i + 8 <= len(d):
        n, t = struct.unpack('>I4s', d[i:i + 8])
        c = d[i + 8:i + 8 + n]
        if t == b'caBX':
            f.add('label', 'Content credentials (C2PA)', describe_c2pa(c))
        elif t == b'eXIf':
            check_exif(f, c, 'eXIf')
        elif t == b'iTXt' and c.startswith(b'XML:com.adobe.xmp'):
            check_xmp(f, c, 'iTXt')
        elif t in (b'tEXt', b'iTXt', b'zTXt'):
            key = c.split(b'\0', 1)[0].decode('latin-1')
            val = c.split(b'\0', 1)[1] if b'\0' in c else b''
            f.add('info', f'Text note "{key}"', ' '.join(printable(val, 3))[:120] if t == b'tEXt' else '')
        elif t == b'tIME':
            f.add('info', 'Last-modified time (tIME)')
        i += 12 + n


def scan_riff(d, f):
    i = 12
    while i + 8 <= len(d):
        t = d[i:i + 4]
        n = struct.unpack('<I', d[i + 4:i + 8])[0]
        c = d[i + 8:i + 8 + n]
        if t == b'C2PA':
            f.add('label', 'Content credentials (C2PA)', describe_c2pa(c))
        elif t == b'EXIF':
            check_exif(f, c, 'EXIF chunk')
        elif t == b'XMP ':
            check_xmp(f, c, 'XMP chunk')
        elif t == b'LIST':
            f.add('info', 'Text tags (LIST/INFO)', ' '.join(printable(c, 3))[:120])
        elif t == b'iXML' or t == b'bext':
            f.add('info', f'Recorder notes ({t.decode().strip()})')
        i += 8 + n + (n & 1)


def scan_bmff(d, f, s=0, e=None, depth=0):
    e = len(d) if e is None else e
    i = s
    while i + 8 <= e and depth < 8:
        n, t = struct.unpack('>I4s', d[i:i + 8])
        h = 8
        if n == 1:
            n = struct.unpack('>Q', d[i + 8:i + 16])[0]
            h = 16
        elif n == 0:
            n = e - i
        if n < h:
            break
        body = d[i + h:i + n]
        if t == b'uuid' and body[:16] == C2PA_UUID:
            f.add('label', 'Content credentials (C2PA)', describe_c2pa(body))
        elif t == b'uuid' and body[:16] == XMP_UUID:
            check_xmp(f, body, 'uuid box')
        elif t == b'XMP_':
            check_xmp(f, body, 'XMP_ box')
        elif t in (b'moov', b'udta', b'trak', b'mdia', b'minf'):
            scan_bmff(d, f, i + h, i + n, depth + 1)
        elif t == b'meta':
            scan_bmff(d, f, i + h + 4, i + n, depth + 1)
        elif t == b'ilst':
            tags = []
            j = i + h
            while j + 8 <= i + n:
                m, tt = struct.unpack('>I4s', d[j:j + 8])
                val = printable(d[j + 8:j + m], 2)
                tags.append(tt.decode('latin-1').replace('\xa9', '') + (': ' + val[-1] if val else ''))
                j += max(m, 8)
            f.add('info', 'Video/audio tags', ', '.join(tags)[:200])
        elif t in (b'\xa9xyz', b'loci'):
            f.add('location', 'Recording location in video tags')
        elif t == b'Exif':
            check_exif(f, body, 'Exif box')
        i += n


def scan_mp3(d, f):
    if d[:3] == b'ID3':
        size = (d[6] << 21) | (d[7] << 14) | (d[8] << 7) | d[9]
        tag = d[10:10 + size]
        frames = []
        v = d[3]
        idlen, hdr = (3, 6) if v == 2 else (4, 10)  # v2.2 uses 3-letter frame names
        j = 0
        while j + hdr <= len(tag) and tag[j:j + idlen].strip(b'\0'):
            fid = tag[j:j + idlen].decode('latin-1')
            b = tag[j + idlen:j + hdr if v == 2 else j + 8]
            if v == 2:
                n = (b[0] << 16) | (b[1] << 8) | b[2]
            elif v == 4:  # v2.4 uses sync-safe sizes
                n = (b[0] << 21) | (b[1] << 14) | (b[2] << 7) | b[3]
            else:
                n = struct.unpack('>I', b)[0]
            body = tag[j + hdr:j + hdr + n]
            txt = ' '.join(printable(body.replace(b'\0', b' '), 2))[:60]
            frames.append(f'{fid}' + (f'={txt}' if txt and fid not in ('APIC', 'PIC') else ''))
            if fid in ('GEOB', 'PRIV', 'GEO'):
                if b'c2pa' in body.lower() or b'jumb' in body:
                    f.add('label', 'Content credentials (C2PA) in ID3', describe_c2pa(body))
            j += hdr + n
        f.add('info', 'Audio tags (ID3)', ', '.join(frames)[:300])
    if len(d) > 128 and d[-128:-125] == b'TAG':
        f.add('info', 'Audio tags (ID3v1)', ' '.join(printable(d[-125:], 2))[:120])


def scan_gif(d, f):
    if b'!\xfe' in d:
        f.add('info', 'Comment block')
    if b'XMP DataXMP' in d:
        check_xmp(f, d[d.find(b'XMP DataXMP'):][:65536], 'application block')


def scan_pdf(d, f):
    # PDFs keep these as plain text dictionaries, so a direct search is safe.
    for key in (b'/Author', b'/Creator', b'/Producer', b'/Title', b'/Subject', b'/Keywords'):
        m = re.search(re.escape(key) + rb'\s*\(([^)]{0,120})\)', d)
        if m:
            f.add('info', f'Document info {key.decode()[1:]}', m.group(1).decode('latin-1'))
    if b'/Metadata' in d and b'x:xmpmeta' in d:
        x = d[d.find(b'x:xmpmeta'):][:200000]
        check_xmp(f, x, 'document')
    if b'c2pa' in d.lower() and b'jumb' in d:
        k = d.find(b'jumb')
        f.add('label', 'Content credentials (C2PA)', describe_c2pa(d[k:k + 20000]))
    if b'/JavaScript' in d or b'/JS' in d:
        f.add('label', 'Script inside the PDF (/JavaScript)')
    if b'/EmbeddedFile' in d:
        f.add('info', 'File attached inside the PDF')


def scan_svg(d, f):
    t = d.decode('utf-8', 'replace')
    if re.search(r'<metadata', t, re.I):
        f.add('info', 'Metadata element')
    for c in re.findall(r'<!--(.*?)-->', t, re.S):
        f.add('info', 'Comment', c.strip()[:120])
    if re.search(r'inkscape:|sodipodi:|xmlns:x="adobe:ns:meta', t):
        f.add('info', 'Editor notes (Inkscape / Illustrator)')
    if re.search(r'<script|on\w+\s*=', t, re.I):
        f.add('label', 'Script inside the SVG')
    if AI_XMP.search(d):
        f.add('label', 'Marked as software-made', AI_XMP.search(d).group(0).decode())


def scan_ico(d, f):
    # Icons can carry whole PNGs inside; check each one.
    try:
        n = struct.unpack('<H', d[4:6])[0]
        for k in range(n):
            size, off = struct.unpack('<II', d[6 + 16 * k + 8: 6 + 16 * k + 16])
            img = d[off:off + size]
            if img.startswith(b'\x89PNG'):
                scan_png(img, f)
    except Exception:
        pass


def scan_tiff(d, f):
    check_exif(f, d, 'TIFF')


def scan_webm(d, f):
    # Matroska tags: only report that tags exist; the title/encoder live here.
    if b'\x12\x54\xc3\x67' in d[:1 << 20]:
        f.add('info', 'Video tags (Matroska)')


SCANNERS = {'jpeg': scan_jpeg, 'png': scan_png, 'riff': scan_riff, 'bmff': scan_bmff,
            'mp3': scan_mp3, 'gif': scan_gif, 'pdf': scan_pdf, 'svg': scan_svg,
            'ico': scan_ico, 'tiff': scan_tiff, 'webm': scan_webm}


def scan_file(path):
    d = open(path, 'rb').read()
    f = Findings()
    kind = MEDIA[os.path.splitext(path)[1].lower()]
    try:
        SCANNERS[kind](d, f)
    except Exception as ex:  # a broken file is worth knowing about too
        f.add('info', 'Could not read the whole file', str(ex))
    # Last-resort net for a label tucked somewhere the parser does not look.
    # Only for still images, where a 4-letter match by chance is not plausible.
    if kind in ('jpeg', 'png', 'riff', 'gif') and not any(x['level'] == 'label' for x in f.items):
        if b'jumdc2pa' in d or b'c2pa.claim' in d:
            k = d.find(b'jumd')
            f.add('label', 'Content credentials (C2PA), outside the usual place', describe_c2pa(d[k:]))
    # Collapse duplicates (same level + what).
    seen, items = set(), []
    for x in f.items:
        key = (x['level'], x['what'], x['detail'])
        if key not in seen:
            seen.add(key)
            items.append(x)
    return hashlib.sha256(d).hexdigest(), items


def scan_tree(root):
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(x for x in dirnames if x not in SKIP_DIRS)
        for fn in sorted(filenames):
            if os.path.splitext(fn)[1].lower() not in MEDIA:
                continue
            p = os.path.join(dirpath, fn)
            rel = os.path.relpath(p, root).replace(os.sep, '/')
            sha, items = scan_file(p)
            out.append({'file': rel, 'sha256': sha, 'findings': items})
    return out


def load_known(path):
    if not os.path.exists(path):
        return {}
    data = json.load(open(path, encoding='utf-8'))
    return {(r['file'], r['sha256']) for r in data.get('files', [])}


LEVEL_ORDER = {'label': 0, 'location': 1, 'info': 2}
LEVEL_WORD = {'label': 'Label', 'location': 'Location', 'info': 'Info'}


def report_md(results, known):
    hits = [r for r in results if r['findings']]
    new = [r for r in hits if (r['file'], r['sha256']) not in known]
    lines = ['### Hidden content in site files', '',
             f'Scanned {len(results)} media files. {len(hits)} carry something hidden; '
             f'{len(new)} of those are new since the last review.', '',
             'This check only reports. Nothing was changed or blocked.', '']
    if hits:
        lines += ['| File | New? | Level | What | Detail |', '|---|---|---|---|---|']
        for r in sorted(hits, key=lambda r: (min(LEVEL_ORDER[x['level']] for x in r['findings']), r['file'])):
            isnew = 'new' if (r['file'], r['sha256']) not in known else ''
            for x in sorted(r['findings'], key=lambda x: LEVEL_ORDER[x['level']]):
                det = x['detail'].replace('|', '/').replace('\n', ' ')
                lines.append(f"| `{r['file']}` | {isnew} | {LEVEL_WORD[x['level']]} | {x['what']} | {det} |")
                isnew = ''
    lines += ['', '**Label** = content credentials or a "made by software" mark. '
              '**Location** = GPS position. **Info** = other tags (camera, encoder, titles).']
    return '\n'.join(lines), new


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('folder', nargs='?', default=ROOT)
    ap.add_argument('--json', action='store_true', help='print results as JSON')
    ap.add_argument('--strict', action='store_true', help='exit 1 if any label or location is found')
    ap.add_argument('--known', default=None, help='known-findings file (default: tools/hidden_content_known.json in the scanned folder)')
    ap.add_argument('--record', action='store_true', help='write the current findings to the known-findings file')
    ap.add_argument('--new-only-exit', action='store_true', help='exit 3 when there are new findings (used to raise an alert)')
    a = ap.parse_args()

    root = os.path.abspath(a.folder)
    known_path = a.known or os.path.join(root, 'tools', 'hidden_content_known.json')
    results = scan_tree(root)
    known = load_known(known_path)

    if a.record:
        rec = {'note': 'Files reviewed by a person. Recorded by content, so a changed file shows up as new again. '
                       'Regenerate with: python3 tools/hidden_content_check.py --record',
               'files': [{'file': r['file'], 'sha256': r['sha256'],
                          'found': sorted({x['what'] for x in r['findings']})}
                         for r in results if r['findings']]}
        with open(known_path, 'w', encoding='utf-8') as fh:
            json.dump(rec, fh, indent=2)
            fh.write('\n')
        print(f'Recorded {len(rec["files"])} files in {os.path.relpath(known_path, root)}')
        return 0

    md, new = report_md(results, known)
    if a.json:
        print(json.dumps({'results': results, 'new': [r['file'] for r in new]}, indent=2))
    else:
        print(md)

    summary = os.environ.get('GITHUB_STEP_SUMMARY')
    if summary:
        with open(summary, 'a', encoding='utf-8') as fh:
            fh.write(md + '\n')
    if os.environ.get('GITHUB_ACTIONS'):
        # Yellow notes next to the file in the pull request view. Never red.
        for r in new:
            what = '; '.join(sorted({x['what'] for x in r['findings']}))
            print(f"::warning file={r['file']},title=Hidden content::{what}")

    serious = any(x['level'] in ('label', 'location') for r in results for x in r['findings'])
    if a.strict and serious:
        return 1
    if a.new_only_exit and new:
        return 3
    return 0


if __name__ == '__main__':
    sys.exit(main())
