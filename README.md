# chi-data-atak

Chicago open data → ATAK-ready collections.

Declarative pipeline: **Socrata resource id → Canonical Point Schema → ATAK Data Package
or KMZ overlay**. Adding a dataset is a block in `datasets.json`, not a new script.

Built and maintained by [Chicago Offline](https://chicagooffline.com).

## Install

Grab the artifacts from [Releases](https://github.com/Chicago-Offline/chi-data-atak/releases),
drop them in `atak/tools/datapackage/` on the device (or send them over), and import from
**Import Manager → Local SD**. Packages are archived, so the markers survive a restart;
re-importing a newer release updates markers in place rather than duplicating them.

## v0.1.0 — what ships

| Artifact | Features | Contents |
|---|---|---|
| `chicago-enforcement-0.1.0.zip` | 509 | red light cameras (300), speed cameras (209) |
| `chicago-civic-0.1.0.zip` | 813 | police (23), fire (92), libraries (81), senior centers (21), affordable housing (595) |
| `chicago-mobility-0.1.0.zip` | 1,237 | Divvy docks |
| `chicago-heritage-0.1.0.zip` | 885 | designated landmarks (413), murals (472) |
| `chicago-wards-0.1.0.kmz` | 50 | ward boundaries, 2023– map |
| `chicago-community-areas-0.1.0.kmz` | 77 | community areas |

3,444 point features + 127 polygons, from a portal snapshot taken **2026-12-04**.

## Building

Python 3, standard library only. The dev box has no pip and does not need one.

```sh
python3 build/build.py fetch            # snapshot the portal into raw/
python3 build/build.py build            # raw/ -> dist/
python3 build/build.py probe            # a layer's real columns and geometry
```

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
build/atak.py          Data Package and KMZ writers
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

**Two emitters, because ATAK treats them differently.** Points become CoT markers in a
Data Package: searchable, tappable, navigable. Polygons become a KMZ overlay that
toggles as one layer. Shipping 77 community areas as 77 CoT objects would bury the
object list in shapes nobody can select.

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

**ATAK colour encoding has two different byte orders** and neither errors when you get
it wrong, it just renders the wrong colour. CoT `<color argb>` is a *signed* 32-bit int
(an opaque colour always sets the high bit, so the value is always negative and
`Integer.parseInt` rejects the unsigned form). KML is `AABBGGRR`, byte-reversed from
`AARRGGBB`. Both live in `build/atak.py`.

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
