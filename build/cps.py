#!/usr/bin/env python3
"""Canonical Point Schema v1 emit helpers.

Schema and the uuid5 namespace are shared with Chicago-Offline/chicago-emergency-pois
on purpose: a record built here and the same record from that set must resolve
to the SAME id, or ATAK stacks two markers on one doorway.
"""
import re
import uuid

CPS_NS = uuid.uuid5(uuid.NAMESPACE_URL, 'https://github.com/emuehlstein/cps/v1')

# Columns Socrata adds or that carry geometry; never worth printing in remarks.
SYSTEM_COLS = {
    'the_geom', 'location', 'point', 'geocoded_column', 'latitude', 'longitude',
    'x_coordinate', 'y_coordinate', ':@computed_region', 'location_address',
    'location_city', 'location_state', 'location_zip',
}


def is_system(col):
    return col in SYSTEM_COLS or col.startswith(':@computed_region')


def latlon(row):
    """Resolve a row's coordinates across the four shapes Socrata publishes.

    Same detection as etl-socrata's resolveGeom(). Publishers inside a single
    portal disagree about this, so guessing one shape per portal does not work.
    """
    for key in ('the_geom', 'point', 'geocoded_column'):
        g = row.get(key)
        if isinstance(g, dict) and g.get('type') == 'Point':
            c = g.get('coordinates') or []
            if len(c) >= 2:
                return _check(float(c[1]), float(c[0]))
    loc = row.get('location')
    if isinstance(loc, dict):
        if loc.get('type') == 'Point' and loc.get('coordinates'):
            c = loc['coordinates']
            return _check(float(c[1]), float(c[0]))
        if loc.get('latitude') not in (None, ''):
            return _check(float(loc['latitude']), float(loc['longitude']))
    if row.get('latitude') not in (None, ''):
        try:
            return _check(float(row['latitude']), float(row['longitude']))
        except (TypeError, ValueError):
            return None, None
    return None, None


def _check(lat, lon):
    if not (-90 <= lat <= 90) or not (-180 <= lon <= 180):
        return None, None
    # Null Island is a geocoder failure, not a location in Chicago.
    if lat == 0 and lon == 0:
        return None, None
    return round(lat, 6), round(lon, 6)


def polygon(row):
    """Return a GeoJSON Polygon/MultiPolygon geometry, or None."""
    for key in ('the_geom', 'geocoded_column', 'multipolygon', 'polygon'):
        g = row.get(key)
        if isinstance(g, dict) and g.get('type') in ('Polygon', 'MultiPolygon'):
            return g
    return None


def centroid(geom):
    """Area-weighted centroid of the largest ring, for polygons shipped as points.

    Chicago publishes designated landmarks as building footprints, but a
    footprint is the wrong ATAK object: an operator wants a tappable marker
    they can navigate to, not an unselectable outline. Largest-ring rather
    than all-rings because a MultiPolygon landmark is usually one building
    plus slivers, and averaging them lands the pin in the street.
    """
    if not geom:
        return None, None
    rings = []
    if geom['type'] == 'Polygon':
        rings = [geom['coordinates'][0]] if geom['coordinates'] else []
    elif geom['type'] == 'MultiPolygon':
        rings = [p[0] for p in geom['coordinates'] if p]
    best, best_area = None, -1.0
    for ring in rings:
        a = abs(_shoelace(ring))
        if a > best_area:
            best, best_area = ring, a
    if not best:
        return None, None
    if best_area == 0:
        # Degenerate ring (a line or a single repeated vertex): the shoelace
        # centroid divides by zero, so fall back to the vertex mean.
        lon = sum(c[0] for c in best) / len(best)
        lat = sum(c[1] for c in best) / len(best)
        return _check(lat, lon)
    cx = cy = 0.0
    signed = _shoelace(best)
    for i in range(len(best) - 1):
        x0, y0 = best[i][0], best[i][1]
        x1, y1 = best[i + 1][0], best[i + 1][1]
        cross = x0 * y1 - x1 * y0
        cx += (x0 + x1) * cross
        cy += (y0 + y1) * cross
    return _check(cy / (6 * signed), cx / (6 * signed))


def _shoelace(ring):
    s = 0.0
    for i in range(len(ring) - 1):
        s += ring[i][0] * ring[i + 1][1] - ring[i + 1][0] * ring[i][1]
    return s / 2.0


_TMPL = re.compile(r'\{([a-zA-Z0-9_]+)\}')


def render(template, row, fallback='Unnamed'):
    """Fill a '{column}' template from a row. Missing column -> empty string."""
    def sub(m):
        v = row.get(m.group(1))
        return titlecase(str(v)) if v not in (None, '') else ''
    out = _TMPL.sub(sub, template).strip()
    out = re.sub(r'\s{2,}', ' ', out)
    return out or fallback


def titlecase(s):
    """Chicago publishes addresses in SHOUTING CASE. Only fix all-caps."""
    s = (s or '').strip()
    if not s or not s.isupper():
        return s
    return re.sub(r"\b([A-Za-z])([A-Za-z']*)",
                  lambda m: m.group(1).upper() + m.group(2).lower(), s)


def remarks(row, fields, limit=12):
    """Build the marker remarks block.

    An empty 'fields' list means 'pick sensible ones', not 'print nothing' -
    several Chicago datasets have useful columns and no curated field list yet.
    """
    cols = fields or [c for c in row if not is_system(c)][:limit]
    lines = []
    for c in cols:
        v = row.get(c)
        if v in (None, '', []):
            continue
        if isinstance(v, (dict, list)):
            continue
        lines.append('%s: %s' % (c.replace('_', ' ').strip().title(),
                                 titlecase(str(v))))
    return '\n'.join(lines)


def feature(set_name, title, lat, lon, symbol, source, props=None):
    """One CPS v1 Feature with a reproducible id.

    uuid5 over set|title|lon,lat: rebuilding produces byte-identical ids, so a
    re-released package updates markers in place instead of duplicating them.
    """
    key = '%s|%s|%s,%s' % (set_name, title, lon, lat)
    p = {'title': title, 'marker-symbol': symbol, 'dct:source': source,
         'visibility': 'public'}
    p.update(props or {})
    return {
        'type': 'Feature',
        'id': str(uuid.uuid5(CPS_NS, key)),
        'geometry': {'type': 'Point', 'coordinates': [lon, lat]},
        'properties': p,
    }
