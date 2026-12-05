# chi-data-atak

Chicago open data → ATAK-ready collections.

Declarative pipeline: **Socrata dataset ID → Canonical Point Schema → CoT KML / KMZ overlay → ATAK data package (`.dpk`)**.
Adding a dataset is a block in `datasets.json`, not a new script.

Built and maintained by [Chicago Offline](https://chicagooffline.com).

## Why

We kept building one-off packages. [`chicago-emergency-pois`](https://github.com/Chicago-Offline/chicago-emergency-pois)
is a good package but a frozen snapshot with no refresh path — its data is pinned at
`FETCHED=2026-11-16`. This repo is the generic version of that builder: same Canonical
Point Schema, same validator, but every source is config and every collection rebuilds
on a schedule.

## Layout

```
datasets.json          source of truth: collections, layers, feeds
build/                 builder (Python 3, stdlib only — no pip install)
docs/FEEDS.md          design for time-series layers (crashes, crimes, 311)
dist/                  generated .dpk / .kmz artifacts (not committed)
```

## Scope

This repo is the **static** side: curated Chicago datasets → `.dpk` / `.kmz` you
side-load once.

Live incident feeds (crashes, 311, shootings, crimes) are a **CloudTAK ETL** and live in
[`Chicago-Offline/etl-socrata`](https://github.com/Chicago-Offline/etl-socrata) — a
generic Socrata connector, since that contract is identical across thousands of agency
portals. See [`docs/FEEDS.md`](docs/FEEDS.md) for why it is a separate repo.

## Collections

| Collection | Layers | Geometry |
|---|---|---|
| `enforcement` | red light cameras (300), speed cameras (209) | point |
| `civic` | police (23), fire (92), libraries (82), senior centers (21), affordable housing (598) | point |
| `mobility` | Divvy docks (1,237), auto pounds | point |
| `heritage` | individual landmarks, landmark districts, mural registry | point + polygon |
| `boundaries` | wards (2023–), 77 community areas, 98 neighborhoods | polygon |

Row counts probed live against `data.cityofchicago.org` on **2026-12-04**.

## Geometry split

Two emitters, because ATAK treats them differently:

- **Point layers** → CoT placemarks in KML, one file per layer, bundled into a `.dpk`.
  These are map markers; they show in Overlay Manager and are individually selectable.
- **Polygon layers** (wards, community areas, neighborhoods, landmark districts) → KMZ
  vector overlays, same pattern as `atak-usda-hardiness-zones` and `atak-tectonic-plates`.
  Never emit 77 community areas as 77 markers.

## Data cautions

- `towed_vehicles` (5,625 rows) is a rolling 90-day log pointing at ~6 auto pounds.
  Aggregate to pound locations; do not ship 5,625 markers.
- `neighborhoods` (98) are informal marketing boundaries from 2012 and overlap the
  community areas. Ship them labeled as such, or not at all.
- `landmark_districts` last changed on the portal in 2011. Verify before publishing.
- Ward boundaries: use the **2023–** map (`p293-wvbd`). The 2015 map is still on the
  portal and is wrong for current use.

## Attribution

City of Chicago data via the [Chicago Data Portal](https://data.cityofchicago.org),
used under the portal's [Terms of Use](https://www.chicago.gov/city/en/narr/foia/data_disclaimer.html).
Packages are unofficial and not endorsed by the City of Chicago.

## Status

v0 scaffold — `datasets.json` is populated and verified; builder in progress.
