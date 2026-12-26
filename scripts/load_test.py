#!/usr/bin/env python3
"""
A small load test: many signed-in people reading at once.

    LOAD_EMAIL=... LOAD_PASSWORD=... python3 scripts/load_test.py [--api http://localhost:8000] [--users 20] [--seconds 20]

Signs in once with the account given in the environment (use a throwaway
one), then has `--users` threads read the screens people open most (the
dashboard, projects, submissions, regulations, the subscription) for
`--seconds`. Prints, per route, how many requests were answered, how many
failed, and the median and 95th-percentile time.

It only reads. It needs nothing but Python. What it measures is the API and
the database under concurrent reads; analyses are background work with their
own queue and are not exercised here.
"""
import argparse
import json
import os
import statistics
import sys
import threading
import time
import urllib.error
import urllib.request

ROUTES = [
    "/api/v1/dashboard/stats",
    "/api/v1/projects",
    "/api/v1/submissions",
    "/api/v1/kb/sources",
    "/api/v1/billing/subscription",
    "/api/v1/organizations",
    "/api/v1/auth/me",
]


def call(api, path, token=None, body=None):
    request = urllib.request.Request(
        api + path, data=json.dumps(body).encode() if body is not None else None,
        headers={"Content-Type": "application/json", **({"Authorization": f"Bearer {token}"} if token else {})},
    )
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            payload = response.read()
            return response.status, time.perf_counter() - started, payload
    except urllib.error.HTTPError as e:
        return e.code, time.perf_counter() - started, b""
    except Exception:
        return 0, time.perf_counter() - started, b""


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--api", default="http://localhost:8000")
    parser.add_argument("--users", type=int, default=20)
    parser.add_argument("--seconds", type=int, default=20)
    args = parser.parse_args()
    email, password = os.environ.get("LOAD_EMAIL"), os.environ.get("LOAD_PASSWORD")
    if not email or not password:
        sys.exit("Set LOAD_EMAIL and LOAD_PASSWORD to a throwaway account's sign-in details.")

    status, _, payload = call(args.api, "/api/v1/auth/login", body={"email": email, "password": password})
    if status != 200:
        sys.exit(f"Sign-in failed with {status}.")
    token = json.loads(payload)["access_token"]

    results = {route: [] for route in ROUTES}
    lock = threading.Lock()
    stop = time.time() + args.seconds

    def person(offset):
        i = offset
        while time.time() < stop:
            route = ROUTES[i % len(ROUTES)]
            status, seconds, _ = call(args.api, route, token)
            with lock:
                results[route].append((status, seconds))
            i += 1

    threads = [threading.Thread(target=person, args=(n,)) for n in range(args.users)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    total = sum(len(rows) for rows in results.values())
    print(f"{args.users} people for {args.seconds}s: {total} requests, {total / args.seconds:.0f} a second\n")
    print(f"{'route':34} {'ok':>6} {'failed':>7} {'median':>9} {'p95':>9}")
    failed_any = False
    for route, rows in results.items():
        times = sorted(seconds for status, seconds in rows if status == 200)
        failed = sum(1 for status, _ in rows if status != 200)
        failed_any = failed_any or failed > 0
        if times:
            p95 = times[min(len(times) - 1, int(len(times) * 0.95))]
            print(f"{route:34} {len(times):>6} {failed:>7} {statistics.median(times) * 1000:>7.0f}ms {p95 * 1000:>7.0f}ms")
        else:
            statuses = sorted({status for status, _ in rows})
            print(f"{route:34} {0:>6} {failed:>7}   (answers: {statuses})")
    sys.exit(1 if failed_any else 0)


if __name__ == "__main__":
    main()
