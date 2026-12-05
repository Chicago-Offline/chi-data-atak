# Time-series feeds

Crashes, crimes and 311 are **not** data-package material. A `.dpk` is a static
snapshot a user side-loads once; these datasets change hourly to daily. Shipping them
as packages means a stale map and no way to expire markers.

## Observed freshness (probed 2026-12-04)

Measured 2026-12-04 ~21:45 CST by `max(<cursor>)` on each resource.

| Dataset | ID | Cursor column | Newest row | Observed lag |
|---|---|---|---|---|
| 311 Service Requests | `v6vf-nfxy` | `created_date` | `2026-12-04T20:14:50` | **~1.5 h** |
| Traffic Crashes | `85ca-t3if` | `crash_date` | `2026-12-04T01:42` | **same day** |
| Violence Reduction – Victims | `gumc-mgzr` | `date` | `2026-12-01T12:56` | **~3 days** |
| Crimes, 1 year | `x2n5-8w5q` | `date_of_occurrence` | `2026-11-26T00:00` | **~8 days** |

The lag column decides the product:

- **311 and crashes are genuinely live.** Worth a real feed with a short window.
- **Shootings lag ~3 days.** Useful as a weekly situational layer, not an alert.
- **Crimes lag ~8 days and the timestamps are date-only** (`T00:00`), so there is no
  intraday resolution to render. A "live crime feed" would be a lie. Ship it as a
  **weekly digest** stamped with the data's own date, never as current tactical
  information, or leave it out.

## Three delivery options

### 1. CoT push to TAK Server (richest)

A poller holds a cursor, queries `?$where=<cursor> > 'last_seen'`, converts each row to
a CoT event, and pushes to TAK Server as a bot client over TLS.

- Markers carry a real `stale` time, so ATAK **expires them automatically** — a crash
  marker vanishes 24h after the crash with no cleanup job.
- Clients get the layer with zero side-loading.
- Cost: a TAK Server cert for the bot, a long-running process, and the feed is only
  visible to that server's users.

### 2. CloudTAK ETL task (best fit for our stack)

Eric already runs CloudTAK. Its ETL framework exists for exactly this: a task polls an
upstream API on a schedule and writes features into a CloudTAK layer, which fans out to
TAK. Gets scheduling, retries, secrets and a UI for free instead of us writing a daemon.

**Recommended path for crashes and 311.**

### 3. Rolling GeoJSON/KML network link (simplest, works without TAK Server)

Build regenerates `https://chicagooffline.com/feeds/chi-crashes-24h.kml` every N minutes;
ATAK pulls it as a network KML link.

- No server-side push, no certs, no daemon — just a cron and a static file.
- Works for people who are not on our TAK Server.
- Cost: pull interval latency, and KML network links have no per-feature stale time, so
  the window has to be enforced at build time (`$where` on the cursor column).

## Decision (2026-12-04)

Going with **option 2, the CloudTAK ETL**.

It shipped as **[`Chicago-Offline/etl-socrata`](https://github.com/Chicago-Offline/etl-socrata)**,
not as a subdirectory here. Two reasons:

- infra-TAK's ETL Runner validates a catalog `source` as `owner/repo` with no path
  component, so an ETL nested in this repo could never be installed.
- The task is not Chicago-specific. Every Socrata portal exposes the same
  `/resource/<id>.json` + SoQL contract, and `dfpc-coe` already ships platform-generic
  `etl-geojson` and `etl-arcgis` as precedent. One Socrata connector beats one repo per
  city — and no Socrata connector existed anywhere.

It carries the four feeds above as named presets with their measured windows, plus a
`Custom…` mode for any resource on any portal. Two Socrata-specific behaviors that a
plain GeoJSON fetch does not handle: geometry auto-detection across the four shapes
Socrata publishes, and a `max(<cursor>)` probe on an empty run so a too-short window is
reported rather than looking like a broken task.

Compiles against `@tak-ps/etl` v11. See that repo's `README.md` for environment fields
and `TESTING.md` for running it against the steintak box.

## Original recommendation

Do **3 first** — it is a cron job and a `$where` clause, reuses the same emitter as the
static packages, and serves everyone. Add **2** for crashes once the ETL is worth the
setup. Skip **1**; CloudTAK already owns that connection.

## Rejected: Arrests

`dpt3-jri9`, 756,069 rows, newest `2026-11-30T23:57` (~4 day lag). The lag is fine.
The problem is that **the public Arrests dataset has no geography at all** — no
latitude/longitude, no `location`, not even `beat`, `district` or `ward`. A record is
`cb_no`, `arrest_date`, `race` and the charge columns. There is nothing to place on a map.

Use the `arrest` Y/N flag on **Crimes** `x2n5-8w5q` instead — that one has lat/lon, so
arrest-associated incidents are mappable, subject to the same ~8 day crime lag.

A more-detailed Arrests extract is available to media on request
(`dataportal@cityofchicago.org`, subject "Arrests Access Request"). Whether it includes
geography is unverified.

## Configuration

Window and expiry per feed live in `datasets.json` under `feeds` (`window_hours`,
`stale_minutes`). Set the window from the measured lag — a 24 h window on an 8-day-lagged
dataset returns zero rows and looks like a broken feed.
