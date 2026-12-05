#!/usr/bin/env python3
"""chi-data-atak packager: Socrata -> CPS GeoJSON -> ATAK artifacts.

Python 3 standard library only. The dev EC2 has no pip and should not get
one for this.

    python3 build/build.py fetch            # snapshot raw/ from the portal
    python3 build/build.py build            # raw/ -> dist/
    python3 build/build.py all --refresh    # both, re-pulling the portal

Snapshot-then-build is deliberate: a release artifact has to be rebuildable
byte-for-byte from committed inputs, which is impossible if every build hits
a live portal.
"""
import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import atak          # noqa: E402
import cps           # noqa: E402
import icons         # noqa: E402
import socrata       # noqa: E402

CONFIG = os.path.join(ROOT, 'datasets.json')
RAW = os.path.join(ROOT, 'raw')
DIST = os.path.join(ROOT, 'dist')
PORTAL = 'https://data.cityofchicago.org/d/%s'


def load():
    with open(CONFIG) as fh:
        return json.load(fh)


# --------------------------------------------------------------------------
# fetch

def cmd_fetch(args):
    cfg = load()
    token = os.environ.get('SOCRATA_APP_TOKEN')
    domain = cfg['domain']
    names = args.layer or sorted(cfg['layers'])
    for name in names:
        spec = cfg['layers'].get(name)
        if spec is None:
            raise SystemExit('no such layer: %s' % name)
        rid = spec['id']
        rows, pulled = socrata.fetch_cached(
            domain, rid, RAW, token=token, refresh=args.refresh)
        print('%-20s %-10s %6d rows %s'
              % (name, rid, len(rows), 'fetched' if pulled else 'cached'))
    print('\nraw/ is %d files' % len(os.listdir(RAW)))


# --------------------------------------------------------------------------
# build

def load_raw(rid):
    path = socrata.cache_path(RAW, rid)
    if not os.path.exists(path):
        raise SystemExit('missing %s - run: python3 build/build.py fetch' % path)
    with open(path) as fh:
        return json.load(fh)


def build_points(name, spec, source):
    """One layer of rows -> CPS features, plus a per-layer drop report."""
    rows = load_raw(spec['id'])
    use_centroid = spec.get('from') == 'centroid'
    feats, dropped, seen = [], 0, {}
    for row in rows:
        if use_centroid:
            lat, lon = cps.centroid(cps.polygon(row))
        else:
            lat, lon = cps.latlon(row)
        if lat is None:
            dropped += 1
            continue
        title = cps.render(spec.get('name', '{name}'), row)
        f = cps.feature(name, title, lat, lon, spec.get('symbol', 'marker'),
                        source)
        f['properties']['description'] = cps.remarks(row, spec.get('fields'))
        # Same uuid5 id means the same real-world place. Collapsing here is
        # what makes a 5,625-row rolling log into its handful of sites.
        if f['id'] in seen:
            continue
        seen[f['id']] = True
        feats.append(f)
    return feats, dropped, len(rows)


def build_polygons(name, spec):
    rows = load_raw(spec['id'])
    out, dropped = [], 0
    for row in rows:
        geom = cps.polygon(row)
        if geom is None:
            dropped += 1
            continue
        label = cps.render(spec.get('name', '{name}'), row)
        out.append((label, geom, cps.remarks(row, spec.get('fields'), limit=6)))
    return out, dropped, len(rows)


def layer_title(lname, spec):
    return spec.get('title', lname.replace('_', ' ').title())


def cmd_build(args):
    cfg = load()
    version = args.version
    os.makedirs(DIST, exist_ok=True)
    gj_dir = os.path.join(DIST, 'geojson')
    os.makedirs(gj_dir, exist_ok=True)
    artifacts, problems = [], []

    for cname, coll in cfg['collections'].items():
        layers = []
        for lname in coll['layers']:
            spec = cfg['layers'][lname]
            if spec.get('skip'):
                problems.append('%s: skipped (%s)'
                                % (lname, spec.get('_note', 'no reason given')))
                continue
            source = PORTAL % spec['id']
            if spec.get('geom') == 'polygon':
                rows, dropped, total = build_polygons(lname, spec)
                if not rows:
                    problems.append('%s: no polygon geometry in %d rows'
                                    % (lname, total))
                    continue
                if dropped:
                    problems.append('%s: %d/%d rows had no polygon'
                                    % (lname, dropped, total))
                layers.append({'title': layer_title(lname, spec), 'kind': 'polygon',
                               'color': spec.get('color', 'FFFFFF'), 'rows': rows})
                continue

            feats, dropped, total = build_points(lname, spec, source)
            if not feats:
                problems.append('%s: 0 mappable rows out of %d - check the '
                                'geometry columns on %s' % (lname, total, spec['id']))
                continue
            if dropped:
                pct = 100.0 * dropped / total
                msg = '%s: %d/%d rows (%.1f%%) had no usable coordinates' % (
                    lname, dropped, total, pct)
                problems.append(msg)
            collapsed = total - dropped - len(feats)
            if collapsed > 0:
                print('  %s: %d rows collapsed to %d distinct places'
                      % (lname, total - dropped, len(feats)))
            with open(os.path.join(gj_dir, '%s.geojson' % lname), 'w') as fh:
                json.dump({
                    'type': 'FeatureCollection',
                    'name': lname,
                    # Chicago's portal terms are an explicit public-domain
                    # dedication, so these sets are CC0 and nothing here is
                    # ever visibility:private. cps_validate treats an unset
                    # visibility as an error rather than defaulting to
                    # public, which is the behaviour you want the one time
                    # someone adds a sensitive set to this pipeline.
                    'visibility': 'public',
                    'dct:license': 'CC0-1.0',
                    'dct:source': source,
                    'features': feats,
                }, fh, indent=1)
            icon = icons.icon_path(spec['symbol'], spec.get('color', 'FFFFFF'))
            if not os.path.exists(icon):
                raise SystemExit('%s: icon %s missing - run: python3 build/icons.py'
                                 % (lname, os.path.basename(icon)))
            layers.append({'title': layer_title(lname, spec), 'kind': 'point',
                           'color': spec.get('color', 'FFFFFF'), 'icon': icon,
                           'rows': feats})

        if layers:
            # One package per collection, a folder per layer - an operator
            # imports 5 files, not 12, and toggles layers in Overlay Manager.
            path = os.path.join(DIST, 'chicago-%s-datapackage-%s.zip' % (cname, version))
            ids = ', '.join(cfg['layers'][l]['id'] for l in coll['layers']
                            if not cfg['layers'][l].get('skip'))
            n = atak.write_package(
                path, cname, coll['title'], version, layers,
                '%s Source: data.cityofchicago.org (%s). chi-data-atak %s.'
                % (coll.get('description', ''), ids, version))
            artifacts.append((os.path.basename(path), n, cname))

    print('\n=== artifacts ===')
    for fn, n, src in artifacts:
        size = os.path.getsize(os.path.join(DIST, fn))
        print('%-44s %5d features %8.1f KB' % (fn, n, size / 1024.0))
    if problems:
        print('\n=== needs attention ===')
        for p in problems:
            print('! ' + p)
    if args.validate:
        validate(gj_dir)
    return artifacts


def validate(gj_dir):
    paths = [os.path.join(gj_dir, f) for f in sorted(os.listdir(gj_dir))
             if f.endswith('.geojson')]
    if not paths:
        return
    print('\n=== cps_validate ===')
    rc = subprocess.call(
        [sys.executable, os.path.join(HERE, 'cps_validate.py'),
         '--target', 'public'] + paths)
    if rc != 0:
        print('! cps_validate exited %d' % rc)


def cmd_probe(args):
    """Print a layer's column names and freshness. Use before editing config."""
    cfg = load()
    token = os.environ.get('SOCRATA_APP_TOKEN')
    for name in (args.layer or sorted(cfg['layers'])):
        spec = cfg['layers'][name]
        rows = socrata.fetch_all(cfg['domain'], spec['id'], token=token, limit=1)
        if not rows:
            print('%s: EMPTY' % name)
            continue
        cols = sorted(rows[0].keys())
        lat, lon = cps.latlon(rows[0])
        print('\n%s (%s)  geom=%s' % (name, spec['id'],
                                      'ok %s,%s' % (lat, lon) if lat else 'NONE DETECTED'))
        print('  ' + ', '.join(cols))


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)

    f = sub.add_parser('fetch', help='snapshot the portal into raw/')
    f.add_argument('--refresh', action='store_true', help='re-pull cached resources')
    f.add_argument('--layer', action='append', help='limit to one layer (repeatable)')
    f.set_defaults(func=cmd_fetch)

    b = sub.add_parser('build', help='raw/ -> dist/')
    b.add_argument('--version', default='0.2.0')
    b.add_argument('--validate', action='store_true', default=True)
    b.add_argument('--no-validate', dest='validate', action='store_false')
    b.set_defaults(func=cmd_build)

    p = sub.add_parser('probe', help='show a layer\'s columns and geometry')
    p.add_argument('--layer', action='append')
    p.set_defaults(func=cmd_probe)

    a = sub.add_parser('all', help='fetch then build')
    a.add_argument('--refresh', action='store_true')
    a.add_argument('--version', default='0.2.0')
    a.add_argument('--validate', action='store_true', default=True)
    a.add_argument('--no-validate', dest='validate', action='store_false')
    a.add_argument('--layer', action='append')
    a.set_defaults(func=lambda ns: (cmd_fetch(ns), cmd_build(ns)))

    args = ap.parse_args()
    args.func(args)


if __name__ == '__main__':
    main()
