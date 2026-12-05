#!/usr/bin/env python3
"""ATAK artifact writers: Data Package (points) and KMZ (polygon overlays).

Two formats because ATAK treats them differently. CoT markers in a Data
Package are first-class map objects - searchable, tappable, routable-to.
A polygon shipped as CoT would be 77 unselectable shapes cluttering the
object list, so boundaries go out as a KMZ overlay that toggles as one layer.
"""
import os
import uuid
import xml.sax.saxutils as sx
import zipfile
from datetime import datetime, timedelta, timezone

COT_NS = uuid.uuid5(uuid.NAMESPACE_URL, 'https://chicagooffline.com/atak/cot/v1')


def _ts(dt):
    return dt.strftime('%Y-%m-%dT%H:%M:%S.000Z')


def argb(hex_rgb):
    """'FFB300' -> the signed 32-bit int ATAK's <color argb=""> wants.

    ATAK parses this with Integer.parseInt, which rejects anything above
    2^31-1. An opaque colour always sets the high bit, so the value is always
    negative and an unsigned int here is silently dropped.
    """
    v = 0xFF000000 | int(hex_rgb.lstrip('#'), 16)
    return v - (1 << 32) if v >= (1 << 31) else v


def kml_color(hex_rgb, alpha='ff'):
    """KML is AABBGGRR, not AARRGGBB. Reversing the bytes is mandatory.

    Getting this wrong does not error - it just renders cyan as orange, which
    is why it survives review so often.
    """
    h = hex_rgb.lstrip('#').lower()
    return '%s%s%s%s' % (alpha, h[4:6], h[2:4], h[0:2])


def cot_event(uid, cot_type, lat, lon, callsign, remarks='', color='FFFFFF',
              symbol=None, stale_days=3650, produced=None):
    produced = produced or datetime.now(timezone.utc)
    stale = produced + timedelta(days=stale_days)
    icon = ''
    if symbol:
        # Maki names are not a 2525B iconset path. Carry the symbol as a
        # usericon hint and let ATAK fall back to the CoT type's own affil
        # icon if the iconset is not installed.
        icon = '<usericon iconsetpath="%s"/>' % sx.quoteattr(
            'COT_MAPPING_2525B/%s/%s' % (cot_type[:3], cot_type))[1:-1]
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<event version="2.0" uid="%s" type="%s" how="h-g-i-g-o" '
        'time="%s" start="%s" stale="%s">\n'
        '  <point lat="%.6f" lon="%.6f" hae="9999999.0" ce="9999999.0" le="9999999.0"/>\n'
        '  <detail>\n'
        '    <contact callsign="%s"/>\n'
        '    <remarks>%s</remarks>\n'
        '    <color argb="%d"/>\n'
        '    <archive/>\n'
        '    <status readiness="true"/>\n'
        '    %s\n'
        '  </detail>\n'
        '</event>\n'
    ) % (uid, cot_type, _ts(produced), _ts(produced), _ts(stale),
         lat, lon, sx.escape(callsign), sx.escape(remarks), argb(color), icon)


def write_data_package(path, name, features, cot_type, color, source,
                       symbol=None, stale_days=3650):
    """Write an ATAK Data Package: a zip with MANIFEST/manifest.xml.

    One CoT file per marker. ATAK imports the package, the markers persist
    because of <archive/>, and the uid is the CPS uuid so a re-released
    package updates in place rather than duplicating.
    """
    pkg_uid = str(uuid.uuid5(COT_NS, name))
    contents = []
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        for f in features:
            uid = f['id']
            lon, lat = f['geometry']['coordinates']
            p = f['properties']
            entry = '%s/%s.cot' % (pkg_uid, uid)
            z.writestr(entry, cot_event(
                uid, cot_type, lat, lon, p['title'],
                p.get('description', ''), color,
                symbol or p.get('marker-symbol'), stale_days))
            contents.append((entry, uid))
        man = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
               '<MissionPackageManifest version="2">',
               '  <Configuration>',
               '    <Parameter name="uid" value="%s"/>' % pkg_uid,
               '    <Parameter name="name" value="%s"/>' % sx.escape(name),
               '    <Parameter name="onReceiveDelete" value="false"/>',
               '    <Parameter name="remarks" value="%s"/>' % sx.escape(source),
               '  </Configuration>',
               '  <Contents>']
        for entry, uid in contents:
            man.append('    <Content ignore="false" zipEntry="%s">' % entry)
            man.append('      <Parameter name="uid" value="%s"/>' % uid)
            man.append('    </Content>')
        man += ['  </Contents>', '</MissionPackageManifest>', '']
        z.writestr('MANIFEST/manifest.xml', '\n'.join(man))
    return len(contents)


def _ring(coords):
    return ' '.join('%.6f,%.6f,0' % (c[0], c[1]) for c in coords)


def _placemark(name, geom, style_id, description=''):
    polys = []
    if geom['type'] == 'Polygon':
        polys = [geom['coordinates']]
    elif geom['type'] == 'MultiPolygon':
        polys = geom['coordinates']
    parts = []
    for rings in polys:
        if not rings:
            continue
        inner = ''.join(
            '<innerBoundaryIs><LinearRing><coordinates>%s</coordinates>'
            '</LinearRing></innerBoundaryIs>' % _ring(r) for r in rings[1:])
        parts.append(
            '<Polygon><tessellate>1</tessellate>'
            '<outerBoundaryIs><LinearRing><coordinates>%s</coordinates>'
            '</LinearRing></outerBoundaryIs>%s</Polygon>' % (_ring(rings[0]), inner))
    if not parts:
        return ''
    body = parts[0] if len(parts) == 1 else '<MultiGeometry>%s</MultiGeometry>' % ''.join(parts)
    return ('<Placemark><name>%s</name><description>%s</description>'
            '<styleUrl>#%s</styleUrl>%s</Placemark>'
            % (sx.escape(name), sx.escape(description), style_id, body))


def write_kmz(path, name, rows, color, description=''):
    """Polygon overlay. rows is [(label, geojson_geometry, description)].

    Fill alpha is deliberately low: a boundary overlay that obscures the
    basemap is a boundary overlay an operator turns off and never turns on.
    """
    os.makedirs(os.path.dirname(path), exist_ok=True)
    doc = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<kml xmlns="http://www.opengis.net/kml/2.2"><Document>',
           '<name>%s</name>' % sx.escape(name),
           '<description>%s</description>' % sx.escape(description),
           '<Style id="co"><LineStyle><color>%s</color><width>2.5</width></LineStyle>'
           '<PolyStyle><color>%s</color><fill>1</fill><outline>1</outline></PolyStyle>'
           '</Style>' % (kml_color(color, 'ff'), kml_color(color, '26'))]
    n = 0
    for label, geom, desc in rows:
        pm = _placemark(label, geom, 'co', desc)
        if pm:
            doc.append(pm)
            n += 1
    doc += ['</Document></kml>', '']
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('doc.kml', '\n'.join(doc))
    return n
