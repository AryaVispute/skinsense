"""Response times through the full app stack (TestClient, in-process).

Run with -s to see the table:  pytest backend/tests/test_api_timing.py -s
"""
import statistics
import time

import pytest

from conftest import BHA, RETINOL

CALLS = [
    ("GET", "/health", None),
    ("GET", "/meta", None),
    ("GET", "/products?q=vitamin%20c&category=Treatments&sort=rating&limit=20", None),
    (f"GET", f"/products/{BHA}", None),
    ("GET", f"/products/{RETINOL}/similar?k=10&skin_type=dry", None),
    ("GET", f"/products/{BHA}/dupes", None),
    ("POST", "/recommend", {"skin_type": "oily", "concerns": ["acne", "dark_spots", "sensitivity"],
                            "max_price": 50, "avoid_ingredients": ["fragrance", "alcohol"], "k": 10}),
    ("POST", "/analyze-ingredients", {"ingredients": "Water, Glycerin, Niacinamide, Salicylic Acid, "
                                                     "Sodium Hyaluronate, Fragrance", "k": 10}),
    ("GET", "/clusters", None),
    ("GET", "/clusters/map", None),
    ("GET", "/clusters/3", None),
    ("GET", "/insights", None),
]
REPEATS = 20
BUDGET_MS = 200


def test_response_times(client):
    rows = []
    for method, url, body in CALLS:
        client.request(method, url, json=body)            # warm-up
        times = []
        for _ in range(REPEATS):
            t0 = time.perf_counter()
            r = client.request(method, url, json=body)
            times.append((time.perf_counter() - t0) * 1000)
            assert r.status_code == 200, (url, r.text[:200])
        rows.append((f"{method} {url.split('?')[0]}", statistics.median(times), max(times)))
    print(f"\n{'endpoint':42s} {'median ms':>10s} {'max ms':>8s}")
    for name, med, mx in rows:
        print(f"{name:42s} {med:10.1f} {mx:8.1f}")
    slow = [(n, m) for n, m, _ in rows if m > BUDGET_MS]
    assert not slow, slow
