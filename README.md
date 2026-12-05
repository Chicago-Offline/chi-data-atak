# chi-data-atak

Chicago open data → ATAK-ready collections.

Declarative pipeline: **Socrata resource id → Canonical Point Schema → ATAK Data Package
carrying a KMZ overlay**. Adding a dataset is a block in `datasets.json`, not a new script.

Built and maintained by [Chicago Offline](https://chicagooffline.com).

## Install

Grab the `.zip` data packages from
[Releases](https://github.com/Chicago-Offline/chi-data-atak/releases) and drop them in
`atak/tools/datapackage/` on the device — ATAK auto-imports anything that lands there —
or send them over, or use **Import Manager → Local SD**. Each package shows up as one
entry under **Overlay Manager → KML**, with a folder per layer, and persists across
restarts. A newer release replaces the previous overlay in place.

## v0.2.0 — what ships

| Artifact | Features | Layers |
|---|---|---|
| `chicago-enforcement-datapackage-0.2.0.zip` | 509 | red light cameras (300), speed cameras (209) |
| `chicago-civic-datapackage-0.2.0.zip` | 813 | police (23), fire (92), libraries (81), senior centers (21), affordable housing (595) |
| `chicago-mobility-datapackage-0.2.0.zip` | 1,237 | Divvy docks |
| `chicago-heritage-datapackage-0.2.0.zip` | 885 | designated landmarks (413), murals (472) |
| `chicago-boundaries-datapackage-0.2.0.zip` | 127 | wards, 2023– map (50); community areas (77) |

3,444 point features + 127 polygons, from a portal snapshot taken **2026-12-04**.

v0.2.0 switches points from CoT markers to KML features — see *Design notes*. If you
installed v0.1.0, delete its four packages from **Data Packages** (with contents) first;
those markers are not touched by the new overlays.

## Building

Python 3, standard library only. The dev box has no pip and does not need one.

```sh
python3 build/build.py fetch            # snapshot the portal into raw/
python3 build/build.py build            # raw/ -> dist/
python3 build/build.py probe            # a layer's real columns and geometry
python3 build/icons.py                  # re-render build/icons/ after a symbol/colour change
```

`build/icons.py` is the one step outside the standard library — it needs `rsvg-convert`
(librsvg) — and only runs when a layer's `symbol` or `color` changes. Its PNG output is
committed, so `build` itself is stdlib-only and byte-for-byte reproducible: zip entries
carry fixed timestamps, and two builds from the same `raw/` give identical hashes.

`raw/` **is committed**. A release has to be rebuildable byte-for-byte from pinned
inputs; a builder that re-hits a live portal produces a different artifact every run and
nobody can verify what shipped. `fetch --refresh` re-pulls.

Set `SOCRATA_APP_TOKEN` to get out of the shared throttle pool.

## Layout

```
datasets.json          source of truth: collections, layers, verified columns
build/build.py         CLI: fetch / build / probe
build/socrata.py       paged Socrata fetch + snapshot cache
build/cps.py           Canonical Point Schema: geometry resolution, stable ids
build/atak.py          Data Package writer (manifest + KMZ)
build/icons.py         renders build/icons/*.png: Maki glyph on a disc in the layer colour
build/icons/           committed layer icons; icons/maki/ holds the CC0 source glyphs
build/cps_validate.py  CPS validator (shared with chicago-emergency-pois)
raw/                   committed portal snapshot
dist/                  generated artifacts (not committed; see Releases)
docs/FEEDS.md          live incident feeds — see Scope
```

## Scope

This repo is the **static** side: curated Chicago datasets you side-load once.

Live incident feeds (crashes, 311, shootings, crimes) are a **CloudTAK ETL** and live in
[`Chicago-Offline/etl-socrata`](https://github.com/Chicago-Offline/etl-socrata) — a
generic Socrata connector, since that contract is identical across thousands of agency
portals. See [`docs/FEEDS.md`](docs/FEEDS.md) for why it is a separate repo.

## Design notes

**KML features, not CoT markers.** v0.1.0 shipped points as 3,444 individual CoT
markers. On a device that meant 3,444 persisted map items, every one a generic 2525
affiliation box in the Markers list, with no way to switch a layer off — and the
`<usericon>` hint never resolved, so a fire station and a Divvy dock were the same icon.
v0.2.0 ships each collection as one KMZ inside a Data Package: one Overlay Manager entry,
a folder per layer, a real icon per layer, toggled as a unit and rendered as a feature set.
Features are still tappable and searchable; what you give up is per-item edit/send as CoT,
which nobody needs for a speed camera. Packages went from 330–830 KB to 15–55 KB.

**The KMZ is wrapped in a Data Package** because ATAK's `datapackage/` watcher only
auto-imports `.zip`; a bare `.kmz` dropped there is silently ignored. The overlay file
inside is unversioned (`chicago-civic.kmz`) so a newer release lands on top of the old
one, while the package uid is salted with the version because ATAK skips re-import of a
manifest uid it has already seen.

**Icons are Maki glyphs on a coloured disc.** A layer's `symbol` in `datasets.json` is a
[Maki](https://github.com/mapbox/maki) name, which is also what CPS `marker-symbol`
carries, so one name drives both web and ATAK rendering. They are embedded in the KMZ;
KML `<href>`s to the network render as blank dots on a disconnected handheld.

**Ids are `uuid5(set|title|lon,lat)`**, in the same namespace as
[`chicago-emergency-pois`](https://github.com/Chicago-Offline/chicago-emergency-pois).
Rebuilding is deterministic, and the same real-world place from either set resolves to
one marker instead of two stacked on a doorway. It is also what collapses duplicate
rows: 598 affordable-housing rows are 595 buildings, 487 mural rows are 472 walls.

**Geometry is resolved, not configured.** Socrata publishes coordinates as flat
`latitude`/`longitude`, a `location` object, or a GeoJSON Point in `the_geom`,
`point` or `geocoded_column` — the choice varies per dataset, sometimes between
publishers on the same portal. `cps.latlon()` tries all of them and rejects
out-of-range and null-island coordinates.

**Landmarks are centroids.** The city publishes designated landmarks as building
*footprints*. A footprint is the wrong ATAK object, so they ship as area-weighted
centroids of the largest ring.

**KML colour is `AABBGGRR`**, byte-reversed from the `AARRGGBB` everyone expects, and
getting it wrong does not error — it renders cyan as orange. `kml_color()` in
`build/atak.py` is the one place that does the swap.

## Datasets that are not mappable

Probed 2026-12-04. Row counts alone do not tell you a dataset is a layer — all three of
these return 200 and a healthy count.

| Dataset | Rows | Problem |
|---|---|---|
| `ygr5-vcbg` towed vehicles | 5,616 | No geometry. Carries `towed_to_address` as free text; mapping it needs a geocoder. Revisit by hard-coding the ~6 pound coordinates. |
| `zidz-sdfj` landmark districts | 59 | No geometry. Only `district_name` and `designation_date`. |
| `bbvz-uum9` neighborhoods | 98 | Rows are **empty objects** — zero keys. |
| `dpt3-jri9` arrests | 756,069 | No geography at all: no lat/lon, no `location`, not even `beat` or `district`. Use the `arrest` flag on crimes `x2n5-8w5q` instead. |

Several portal field lists also advertise columns the extract does not carry — fire
stations have no battalion/truck/ambulance, libraries use `branch_` and
`service_hours`, landmarks use `name`/`valid_date`. `build.py probe` prints what is
actually there; `datasets.json` records it.

Ward boundaries: use the **2023–** map (`p293-wvbd`). The 2015 map is still on the
portal and is wrong for current use.

## Attribution

City of Chicago data via the [Chicago Data Portal](https://data.cityofchicago.org),
used under the portal's [Terms of Use](https://www.chicago.gov/city/en/narr/foia/data_disclaimer.html).
Packages are unofficial and not endorsed by the City of Chicago.
