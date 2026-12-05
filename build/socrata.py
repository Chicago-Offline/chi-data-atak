#!/usr/bin/env python3
"""Socrata fetch with paging. Standard library only.

The dev box has no pip. Everything here is urllib + json on purpose; do not
add requests.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

PAGE = 50000          # Socrata's own hard ceiling for $limit
UA = 'chi-data-atak/0.1 (+https://github.com/Chicago-Offline/chi-data-atak)'


def _get(url, token=None, tries=4):
    req = urllib.request.Request(url, headers={'User-Agent': UA})
    if token:
        req.add_header('X-App-Token', token)
    last = None
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=120) as fh:
                return json.load(fh)
        except urllib.error.HTTPError as exc:
            # 429 and 5xx are worth retrying; a 404 means a wrong four-by-four
            # and retrying it just wastes the operator's time.
            if exc.code not in (429, 500, 502, 503, 504):
                body = exc.read()[:400].decode('utf-8', 'replace')
                raise SystemExit('HTTP %d on %s\n%s' % (exc.code, url, body))
            last = exc
        except Exception as exc:           # noqa: BLE001 - network is network
            last = exc
        wait = 2 ** attempt
        print('  retry in %ds (%s)' % (wait, last), file=sys.stderr)
        time.sleep(wait)
    raise SystemExit('gave up on %s: %s' % (url, last))


def resource_url(domain, rid, **params):
    qs = urllib.parse.urlencode(params)
    return 'https://%s/resource/%s.json%s' % (domain, rid, '?' + qs if qs else '')


def count(domain, rid, token=None):
    rows = _get(resource_url(domain, rid, **{'$select': 'count(*) as n'}), token)
    return int(rows[0]['n']) if rows else 0


def newest(domain, rid, cursor, token=None):
    """max(cursor) - the only honest way to learn a dataset's real lag.

    A portal's 'last updated' timestamp tracks when the *file* was touched,
    not how old its newest record is. Those differ by days on several
    Chicago feeds.
    """
    sel = {'$select': 'max(%s) as m' % cursor}
    rows = _get(resource_url(domain, rid, **sel), token)
    return rows[0].get('m') if rows else None


def fetch_all(domain, rid, token=None, limit=None, order=':id'):
    """Page through a resource. Ordered by :id so paging is stable.

    Socrata paging without $order is not guaranteed consistent between
    pages, which silently drops and duplicates rows on big datasets.
    """
    out = []
    offset = 0
    while True:
        page = min(PAGE, (limit - len(out)) if limit else PAGE)
        if page <= 0:
            break
        params = {'$limit': page, '$offset': offset, '$order': order}
        rows = _get(resource_url(domain, rid, **params), token)
        out.extend(rows)
        if len(rows) < page:
            break
        offset += len(rows)
    return out


def cache_path(raw_dir, rid):
    return os.path.join(raw_dir, '%s.json' % rid)


def fetch_cached(domain, rid, raw_dir, token=None, refresh=False, limit=None):
    """Snapshot to raw/<id>.json and reuse it unless --refresh.

    Builds must be reproducible from a snapshot: re-running the packager
    against a live portal would produce a different artifact every time and
    make a release impossible to verify.
    """
    path = cache_path(raw_dir, rid)
    if os.path.exists(path) and not refresh:
        with open(path) as fh:
            return json.load(fh), False
    os.makedirs(raw_dir, exist_ok=True)
    rows = fetch_all(domain, rid, token=token, limit=limit)
    with open(path, 'w') as fh:
        json.dump(rows, fh)
    return rows, True
