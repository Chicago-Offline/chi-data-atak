# Moved

The CloudTAK ETL that was developed here now lives in its own repository:

**[`Chicago-Offline/etl-socrata`](https://github.com/Chicago-Offline/etl-socrata)**

Two reasons it had to move:

1. **infra-TAK requires it.** The ETL Runner validates a catalog entry's `source`
   against `^[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9._-]{1,100}$` — an `owner/repo`
   pair with no path component. An ETL in a subdirectory is not installable.
2. **It is not Chicago-specific.** Socrata exposes the same `/resource/<id>.json` + SoQL
   contract across thousands of agency portals, so the connector is generic with
   measured presets for Chicago's four incident feeds. Nothing comparable exists in
   `dfpc-coe`'s 44 ETLs or the infra-TAK catalog.

Split out with `git subtree split`, so the history came along.

This repo keeps what is genuinely Chicago: dataset selection, the static-POI packager,
and the polygon overlays.
