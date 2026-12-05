#!/usr/bin/env python3
"""Point-layer icons: a Maki glyph on a disc in the layer colour.

    python3 build/icons.py            # (re)render build/icons/*.png from datasets.json

The PNGs are committed. `build.py build` only reads them, so a build stays
standard-library and byte-for-byte reproducible; this script is the one step
that needs a tool (`rsvg-convert`, from librsvg) and it only has to run when a
layer's `symbol` or `color` changes.

Glyphs are Maki (https://github.com/mapbox/maki), CC0 1.0, kept verbatim in
build/icons/maki/. A layer's `symbol` is a Maki icon name, which is also what
CPS `marker-symbol` carries, so one name drives both the web and the ATAK
rendering.
"""
import json
import os
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
ICON_DIR = os.path.join(HERE, 'icons')
MAKI_DIR = os.path.join(ICON_DIR, 'maki')
SIZE = 48
GLYPH_FILL = '#141414'


def icon_path(symbol, color):
    return os.path.join(ICON_DIR, '%s-%s.png' % (symbol, color.lstrip('#').upper()))


def icon_name(symbol, color):
    return os.path.basename(icon_path(symbol, color))


def _glyph(symbol):
    """The Maki 15x15 path data, re-wrapped for embedding."""
    src = os.path.join(MAKI_DIR, symbol + '.svg')
    if not os.path.exists(src):
        raise SystemExit('no Maki glyph for symbol %r: expected %s' % (symbol, src))
    root = ET.parse(src).getroot()
    out = []
    for el in root:
        tag = el.tag.split('}')[-1]
        attrs = ' '.join('%s="%s"' % (k, v) for k, v in el.attrib.items()
                         if k not in ('id', 'fill'))
        out.append('<%s %s/>' % (tag, attrs))
    return ''.join(out)


def composite_svg(symbol, color):
    # 15px glyph scaled to fill ~60% of the disc, centred.
    scale = SIZE * 0.6 / 15.0
    off = (SIZE - 15 * scale) / 2.0
    r = SIZE / 2.0 - 1.5
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" '
            'viewBox="0 0 %d %d">'
            '<circle cx="%.1f" cy="%.1f" r="%.1f" fill="#%s" stroke="%s" stroke-width="2"/>'
            '<g transform="translate(%.3f %.3f) scale(%.4f)" fill="%s">%s</g>'
            '</svg>' % (SIZE, SIZE, SIZE, SIZE, SIZE / 2.0, SIZE / 2.0, r,
                        color.lstrip('#'), GLYPH_FILL, off, off, scale,
                        GLYPH_FILL, _glyph(symbol)))


def render_all(cfg):
    if not shutil.which('rsvg-convert'):
        raise SystemExit('rsvg-convert not found (brew install librsvg / apt install librsvg2-bin)')
    want = {}
    for name, spec in cfg['layers'].items():
        if spec.get('skip') or spec.get('geom') != 'point':
            continue
        want[(spec['symbol'], spec['color'])] = name
    os.makedirs(ICON_DIR, exist_ok=True)
    for (symbol, color), lname in sorted(want.items()):
        out = icon_path(symbol, color)
        svg = composite_svg(symbol, color)
        subprocess.run(['rsvg-convert', '-w', str(SIZE), '-h', str(SIZE),
                        '-o', out], input=svg.encode(), check=True)
        print('%-28s %6d B  (%s)' % (os.path.basename(out), os.path.getsize(out), lname))
    stale = sorted(set(os.listdir(ICON_DIR)) - {'maki'}
                   - {icon_name(s, c) for s, c in want})
    for fn in stale:
        print('! stale icon not referenced by any layer: %s' % fn)


if __name__ == '__main__':
    with open(os.path.join(os.path.dirname(HERE), 'datasets.json')) as fh:
        render_all(json.load(fh))
    sys.exit(0)
