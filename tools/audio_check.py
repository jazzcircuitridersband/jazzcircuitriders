#!/usr/bin/env python3
"""
Every track plays at the same level.

    python3 tools/audio_check.py

Measures each MP3 in assets/audio with ffmpeg (EBU R128) and fails if a
track is more than 1 LU from the target, or its true peak is above -1 dBFS,
which can distort on some phones. Needs ffmpeg; CI installs it.
"""
import glob, json, os, re, subprocess, sys

TARGET, TOLERANCE, PEAK_MAX = -16.0, 1.0, -1.0
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def measure(path):
    out = subprocess.run(
        ['ffmpeg', '-nostats', '-hide_banner', '-i', path,
         '-af', 'loudnorm=I=-16:TP=-1.5:print_format=json', '-f', 'null', '-'],
        capture_output=True, text=True).stderr
    # ffmpeg versions differ in what they print after the JSON, so pick the
    # block that holds the measurement rather than "the last brace".
    m = re.search(r'\{[^{}]*"input_i"[^{}]*\}', out)
    if not m:
        raise SystemExit(f'audio: could not measure {os.path.basename(path)}')
    j = json.loads(m.group(0))
    return float(j['input_i']), float(j['input_tp'])


def main():
    files = sorted(glob.glob(os.path.join(ROOT, 'assets', 'audio', '*.mp3')))
    fails = []
    for f in files:
        i, tp = measure(f)
        name = os.path.basename(f)
        status = 'ok'
        if abs(i - TARGET) > TOLERANCE:
            fails.append(f'{name} plays at {i:.1f} LUFS; it should be {TARGET:.0f} (within {TOLERANCE:.0f})')
            status = 'level'
        if tp > PEAK_MAX:
            fails.append(f'{name} peaks at {tp:+.1f} dBFS; keep it below {PEAK_MAX:.0f}')
            status = 'peak'
        print(f'  {name:28s} {i:6.1f} LUFS  {tp:+5.1f} dBTP  {status}')
    for f in fails:
        print('  FAIL  audio: ' + f)
    if fails:
        print(f'\n{len(fails)} audio failure(s) - do not deploy')
        sys.exit(1)
    print(f'Audio checks passed: {len(files)} track(s) at {TARGET:.0f} LUFS')


if __name__ == '__main__':
    main()
