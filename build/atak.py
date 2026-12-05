#!/usr/bin/env python3
"""ATAK artifact writer: one Data Package per collection, carrying one KMZ.

Points and polygons both go out as KML features, not CoT markers. A CoT
marker is a first-class map item - editable, sendable, in the Markers list -
and 3,444 of them turned the emulator into a wall of 2525 affiliation boxes
with no way to switch a layer off. A KMZ is one Overlay Manager entry per
collection with a folder per layer, each with its own icon, toggled as a
unit and rendered as a feature set rather than 3,444 persisted items.

The KMZ is wrapped in a Data Package because ATAK's datapackage/ directory
watcher only auto-imports .zip; a bare .kmz dropped there is ignored.
"""
import os
import uuid
import xml.sax.saxutils as sx
import zipfile

PKG_NS = uuid.uuid5(uuid.NAMESPACE_URL, 'https://chicagooffline.com/atak/pkg/v1')

# Overlay file name inside the package. Deliberately unversioned: ATAK keys
# the imported feature set on this name, so a newer release lands on top of
# the old overlay instead of beside it.
OVERLAY = 'chicago-%s.kmz'


def kml_color(hex_rgb, alpha='ff'):
    """KML is AABBGGRR, not AARRGGBB. Reversing the bytes is mandatory.

    Getting this wrong does not error - it just renders cyan as orange, which
    is why it survives review so often.
    """
    h = hex_rgb.lstrip('#').lower()
    return '%s%s%s%s' % (alpha, h[4:6], h[2:4], h[0:2])


def _ring(coords):
    return ' '.join('%.6f,%.6f,0' % (c[0], c[1]) for c in coords)


def _polygon_body(geom):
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
        return None
    return parts[0] if len(parts) == 1 else '<MultiGeometry>%s</MultiGeometry>' % ''.join(parts)


def _placemark(name, body, style_id, description=''):
    return ('<Placemark><name>%s</name><description>%s</description>'
            '<styleUrl>#%s</styleUrl>%s</Placemark>'
            % (sx.escape(name), sx.escape(description), style_id, body))


def _point_style(sid, icon_href):
    return ('<Style id="%s"><IconStyle><scale>1.0</scale>'
            '<Icon><href>%s</href></Icon></IconStyle>'
            '<LabelStyle><scale>0.8</scale></LabelStyle></Style>' % (sid, icon_href))


def _polygon_style(sid, color):
    # Fill alpha is deliberately low: a boundary overlay that obscures the
    # basemap is a boundary overlay an operator turns off and never turns on.
    return ('<Style id="%s"><LineStyle><color>%s</color><width>2.5</width></LineStyle>'
            '<PolyStyle><color>%s</color><fill>1</fill><outline>1</outline></PolyStyle>'
            '</Style>' % (sid, kml_color(color, 'ff'), kml_color(color, '26')))


def build_kml(name, description, layers):
    """One Document, one Folder per layer.

    layers: [{'title', 'color', 'kind': 'point'|'polygon',
              'icon': path-to-png (points), 'rows': [...]}]
      point rows   = CPS features
      polygon rows = (label, geojson_geometry, description)
    Returns (kml_text, {zip_name: png_bytes}, feature_count).
    """
    styles, folders, icons, n = [], [], {}, 0
    for i, layer in enumerate(layers):
        sid = 'l%d' % i
        body = []
        if layer['kind'] == 'polygon':
            styles.append(_polygon_style(sid, layer['color']))
            for label, geom, desc in layer['rows']:
                pb = _polygon_body(geom)
                if pb:
                    body.append(_placemark(label, pb, sid, desc))
        else:
            href = 'icons/' + os.path.basename(layer['icon'])
            if href not in icons:
                with open(layer['icon'], 'rb') as fh:
                    icons[href] = fh.read()
            styles.append(_point_style(sid, href))
            for f in layer['rows']:
                lon, lat = f['geometry']['coordinates']
                p = f['properties']
                body.append(_placemark(
                    p['title'],
                    '<Point><coordinates>%.6f,%.6f,0</coordinates></Point>' % (lon, lat),
                    sid, p.get('description', '')))
        n += len(body)
        folders.append('<Folder><name>%s</name><open>0</open>%s</Folder>'
                       % (sx.escape(layer['title']), ''.join(body)))
    kml = ('<?xml version="1.0" encoding="UTF-8"?>\n'
           '<kml xmlns="http://www.opengis.net/kml/2.2"><Document>'
           '<name>%s</name><description>%s</description>%s%s'
           '</Document></kml>\n'
           % (sx.escape(name), sx.escape(description), ''.join(styles), '\n'.join(folders)))
    return kml, icons, n


def write_package(path, slug, name, version, layers, description=''):
    """Data Package zip: MANIFEST/manifest.xml + chicago-<slug>.kmz.

    The package uid is salted with the version. ATAK skips re-import of a
    manifest uid it has already seen, even if the bytes changed, so a stable
    uid would make every release after the first a no-op on the device.
    """
    kml, icons, n = build_kml(name, description, layers)
    overlay = OVERLAY % slug
    pkg_uid = str(uuid.uuid5(PKG_NS, '%s|%s' % (slug, version)))
    manifest = '\n'.join([
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<MissionPackageManifest version="2">',
        '  <Configuration>',
        '    <Parameter name="uid" value="%s"/>' % pkg_uid,
        '    <Parameter name="name" value="%s"/>' % sx.escape('%s %s' % (name, version)),
        '    <Parameter name="onReceiveDelete" value="false"/>',
        '    <Parameter name="remarks" value="%s"/>' % sx.escape(description),
        '  </Configuration>',
        '  <Contents>',
        '    <Content ignore="false" zipEntry="%s">' % overlay,
        '      <Parameter name="contentType" value="KML"/>',
        '      <Parameter name="name" value="%s"/>' % sx.escape(name),
        '    </Content>',
        '  </Contents>',
        '</MissionPackageManifest>', ''])
    os.makedirs(os.path.dirname(path), exist_ok=True)
    # Fixed timestamps so the same inputs give the same bytes.
    epoch = (1980, 1, 1, 0, 0, 0)
    kmz_path = path + '.kmz.tmp'
    with zipfile.ZipFile(kmz_path, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr(zipfile.ZipInfo('doc.kml', epoch), kml, zipfile.ZIP_DEFLATED)
        for href, blob in sorted(icons.items()):
            z.writestr(zipfile.ZipInfo(href, epoch), blob, zipfile.ZIP_STORED)
    with open(kmz_path, 'rb') as fh:
        kmz = fh.read()
    os.remove(kmz_path)
    with zipfile.ZipFile(path, 'w') as z:
        z.writestr(zipfile.ZipInfo('MANIFEST/manifest.xml', epoch), manifest, zipfile.ZIP_DEFLATED)
        # Already compressed; storing it keeps the outer zip cheap to unpack on device.
        z.writestr(zipfile.ZipInfo(overlay, epoch), kmz, zipfile.ZIP_STORED)
    return n
