import time
import zoneinfo

import pytest

from vedic import tzlookup

# City coordinates -- public geographic facts, never a person's birthplace
# (CLAUDE.md rule 7). Expected zones cross-checked against the reference
# `@photostructure/tz-lookup` v11.6.0 JS implementation itself (via Node),
# not guessed -- see the module docstring in vedic/tzlookup.py for how this
# port was validated (3000 random points + a ~2.5-degree global raster,
# zero mismatches against the JS reference).
KNOWN_CITIES = [
    # name, latitude, longitude, expected IANA zone
    ("New York", 40.7128, -74.0060, "America/New_York"),  # N hemisphere, negative longitude
    ("New Delhi", 28.6139, 77.2090, "Asia/Kolkata"),
    ("Sydney", -33.8688, 151.2093, "Australia/Sydney"),  # S hemisphere
    ("London", 51.5074, -0.1278, "Europe/London"),  # negative longitude
    ("Sao Paulo", -23.5505, -46.6333, "America/Sao_Paulo"),  # S hemisphere + negative longitude
    ("Tokyo", 35.6762, 139.6503, "Asia/Tokyo"),
    ("Cape Town", -33.9249, 18.4241, "Africa/Johannesburg"),  # S hemisphere
]


@pytest.mark.parametrize("name,lat,lon,expected", KNOWN_CITIES)
def test_known_cities_resolve_to_expected_zone(name, lat, lon, expected):
    assert tzlookup.lookup(lat, lon) == expected


def test_every_dataset_zone_constructs_under_zoneinfo():
    """Highest-value test in this module (per the task spec): a dataset zone
    name that `tzdata` does not recognise would fail silently at chart time,
    for one unlucky user, in a way no other test here would catch."""
    zones = tzlookup.available_zones()
    assert len(zones) > 100  # sanity: the dataset actually loaded
    for zone_name in zones:
        zoneinfo.ZoneInfo(zone_name)  # raises if unknown to tzdata


def test_ocean_coordinates_return_none_not_a_guess():
    # Mid-Atlantic, nowhere near any coastline -- a genuine ocean/gap cell in
    # the simplified dataset, not a real IANA zone's territory.
    assert tzlookup.lookup(0.0, -30.0) is None


def test_exact_north_pole_returns_none():
    # Upstream's own special case: latitude >= 90 short-circuits to an
    # ocean-fallback zone, which this module treats as unknown too.
    assert tzlookup.lookup(90.0, 0.0) is None


def test_south_pole_resolves_to_a_real_zone():
    # Unlike the north pole, the south pole is not special-cased upstream --
    # it falls out of the ordinary quadtree walk onto a real IANA zone.
    zone = tzlookup.lookup(-90.0, 0.0)
    assert zone is not None
    zoneinfo.ZoneInfo(zone)


@pytest.mark.parametrize(
    "lat,lon",
    [
        (90.0001, 0.0),
        (-90.0001, 0.0),
        (0.0, 180.0001),
        (0.0, -180.0001),
        (120.0, 0.0),
        (0.0, 200.0),
    ],
)
def test_out_of_range_inputs_raise(lat, lon):
    with pytest.raises(ValueError):
        tzlookup.lookup(lat, lon)


def test_transposed_arguments_fail_loudly_when_detectable():
    """Swapped lat/long is a classic error (per the module docstring). It is
    detectable whenever the swap pushes a value out of range for its
    position -- Tokyo's longitude (139.65) is not a valid latitude."""
    _name, lat, lon, _expected = next(c for c in KNOWN_CITIES if c[0] == "Tokyo")
    tzlookup.lookup(lat, lon)  # correct order: fine
    with pytest.raises(ValueError):
        tzlookup.lookup(lon, lat)  # transposed: longitude used as latitude


def test_boundary_values_are_accepted_not_rejected():
    # -90/90/-180/180 are the inclusive edges of valid input, not violations.
    tzlookup.lookup(90.0, 0.0)
    tzlookup.lookup(-90.0, 0.0)
    tzlookup.lookup(0.0, 180.0)
    tzlookup.lookup(0.0, -180.0)


def test_lookup_is_fast():
    """Feel-instant requirement (task spec): a browser-under-Pyodide caller
    should not notice this as a pause. Warm up the module-level dataset
    cache first, then time repeated lookups."""
    tzlookup.lookup(40.7128, -74.0060)  # warm the cache
    iterations = 2000
    start = time.perf_counter()
    for _ in range(iterations):
        tzlookup.lookup(40.7128, -74.0060)
    elapsed = time.perf_counter() - start
    avg_ms = elapsed / iterations * 1000
    assert avg_ms < 5.0  # generous ceiling; measured well under 0.01ms locally
