"""Demo data: a fictional coffee site, "Bean & Leaf Coffee".

All data is clearly fictional (the domain is ``beanandleaf.example``)
and exists only so a new user can see the full workflow — dashboard,
measure, report — with realistic numbers on the first run. The numbers
below were chosen by hand so the demo produces a known verdict mix:

* #1 title on /beans:        120 -> 150 clicks (+25.0%), pos 8.2 -> 6.5  IMPROVED
* #2 meta on /brewing-guide: 200 -> 160 clicks (-20.0%), pos 5.1 -> 7.4  HURT
* #3 h1 on /espresso-machines: 80 -> 84 clicks (+5.0%), pos 4.0 -> 4.1   NO CLEAR CHANGE
* #4 content on /cold-brew (2026-11-25): no snapshot after the skip
  window, so there is nothing to compare against — NOT ENOUGH DATA
* #5 schema on /beans:       120 -> 150 clicks (+25.0%)                 IMPROVED
* #6 internal links on /blog: 300 -> 285 clicks (-5.0%)                 NO CLEAR CHANGE
* #7 redirect /old-menu:      50 -> 30 clicks (-40.0%)                  HURT
* #8 title on /gift-cards (2026-09-20): no snapshot before the change
  date — NOT ENOUGH DATA (and old enough to trigger the alert)

Snapshots are dated 2026-09-30, 2026-10-31 and 2026-11-30. Query
snapshots exist for /beans and /brewing-guide on the first two dates.
"""

from __future__ import annotations

from .models import PageMetrics, PageSnapshot, QuerySnapshot

SITE = "https://beanandleaf.example"

# Page -> {snapshot date: (clicks, impressions, ctr %, avg position)}
PAGE_DATA: dict[str, dict[str, tuple[int, int, float, float]]] = {
    SITE + "/beans": {
        "2026-09-30": (120, 4200, 2.9, 8.2),
        "2026-10-31": (150, 5100, 2.9, 6.5),
        "2026-11-30": (168, 5600, 3.0, 5.9),
    },
    SITE + "/brewing-guide": {
        "2026-09-30": (200, 9800, 2.0, 5.1),
        "2026-10-31": (160, 9400, 1.7, 7.4),
        "2026-11-30": (155, 9200, 1.7, 7.8),
    },
    SITE + "/espresso-machines": {
        "2026-09-30": (80, 3100, 2.6, 4.0),
        "2026-10-31": (84, 3300, 2.5, 4.1),
        "2026-11-30": (90, 3500, 2.6, 3.9),
    },
    SITE + "/cold-brew": {
        "2026-09-30": (60, 2400, 2.5, 9.5),
        "2026-10-31": (62, 2500, 2.5, 9.2),
        "2026-11-30": (70, 2700, 2.6, 8.8),
    },
    SITE + "/blog": {
        "2026-09-30": (300, 12000, 2.5, 3.2),
        "2026-10-31": (285, 11800, 2.4, 3.3),
        "2026-11-30": (290, 11900, 2.4, 3.2),
    },
    SITE + "/old-menu": {
        "2026-09-30": (50, 1800, 2.8, 11.0),
        "2026-10-31": (30, 1200, 2.5, 13.5),
        "2026-11-30": (12, 600, 2.0, 15.0),
    },
    SITE + "/gift-cards": {
        "2026-09-30": (40, 1500, 2.7, 14.0),
        "2026-10-31": (55, 1900, 2.9, 12.0),
        "2026-11-30": (58, 2000, 2.9, 11.5),
    },
    SITE + "/menu": {
        "2026-09-30": (95, 3600, 2.6, 6.8),
        "2026-10-31": (110, 4100, 2.7, 6.1),
        "2026-11-30": (118, 4300, 2.7, 5.8),
    },
}

SNAPSHOT_DATES = ["2026-09-30", "2026-10-31", "2026-11-30"]
SNAPSHOT_LABELS = {
    "2026-09-30": "Sep 2026",
    "2026-10-31": "Oct 2026",
    "2026-11-30": "Nov 2026",
}

# Page -> {snapshot date: {query: (clicks, impressions, ctr %, position)}}
QUERY_DATA: dict[str, dict[str, dict[str, tuple[int, int, float, float]]]] = {
    SITE + "/beans": {
        "2026-09-30": {
            "best coffee beans": (45, 1500, 3.0, 7.1),
            "arabica beans online": (30, 900, 3.3, 9.2),
            "fresh coffee beans": (25, 800, 3.1, 8.5),
        },
        "2026-10-31": {
            "best coffee beans": (60, 1900, 3.2, 5.8),
            "arabica beans online": (38, 1100, 3.5, 7.9),
            "fresh coffee beans": (28, 850, 3.3, 7.4),
            "single origin beans": (15, 500, 3.0, 10.2),
        },
    },
    SITE + "/brewing-guide": {
        "2026-09-30": {
            "how to brew coffee": (90, 4200, 2.1, 4.2),
            "pour over guide": (55, 2100, 2.6, 5.8),
            "french press tips": (35, 1300, 2.7, 6.1),
        },
        "2026-10-31": {
            "how to brew coffee": (70, 3900, 1.8, 6.5),
            "pour over guide": (48, 2000, 2.4, 7.2),
            "french press tips": (30, 1200, 2.5, 7.0),
        },
    },
}

# (url path, type, old value, new value, hypothesis, date, owner)
DEMO_CHANGES: list[tuple[str, str, str, str, str, str, str]] = [
    (
        "/beans", "title",
        "Bean & Leaf Coffee | Fresh Coffee Beans Online",
        "Best Coffee Beans Online — Freshly Roasted | Bean & Leaf",
        "Adding 'Best' and 'Freshly Roasted' to the title will lift clicks "
        "from bean-buying searches.",
        "2026-10-05", "Maya",
    ),
    (
        "/brewing-guide", "meta-description",
        "Learn how to brew great coffee at home with our step-by-step guide.",
        "Brew cafe-quality coffee at home in 5 minutes — pour over, French "
        "press & more. Start brewing today!",
        "A benefit-led meta with a time promise will raise CTR.",
        "2026-10-10", "Maya",
    ),
    (
        "/espresso-machines", "h1",
        "Espresso Machines",
        "Espresso Machines for Home Baristas",
        "Matching the H1 to the 'home barista' search intent will improve "
        "relevance and clicks.",
        "2026-10-15", "Maya",
    ),
    (
        "/cold-brew", "content-refresh",
        "Short 400-word cold brew overview, last updated 2024.",
        "Full 1,200-word cold brew guide with ratios, grind chart and FAQ.",
        "A complete, up-to-date guide will win more cold brew traffic.",
        "2026-11-25", "Maya",
    ),
    (
        "/beans", "schema",
        "No structured data on the page.",
        "Product schema with price, availability and aggregate rating.",
        "Rich results will lift CTR on product searches.",
        "2026-10-08", "Sam",
    ),
    (
        "/blog", "internal-links",
        "Blog posts had no links to product pages.",
        "Added contextual links from 12 blog posts to /beans and /menu.",
        "Internal links will pass authority to money pages and lift clicks.",
        "2026-10-12", "Sam",
    ),
    (
        "/old-menu", "redirect",
        "/old-menu served the 2024 menu with outdated prices.",
        "301 redirect /old-menu -> /menu.",
        "Consolidating the old menu URL will pass its traffic to /menu.",
        "2026-10-20", "Sam",
    ),
    (
        "/gift-cards", "title",
        "Gift Cards | Bean & Leaf Coffee",
        "Coffee Gift Cards — The Perfect Gift for Coffee Lovers",
        "A gift-focused title will catch seasonal gift searches.",
        "2026-09-20", "Maya",
    ),
]

# Expected verdicts for the demo, used by the test suite.
EXPECTED_VERDICTS = {
    1: "IMPROVED",
    2: "HURT",
    3: "NO CLEAR CHANGE",
    4: "NOT ENOUGH DATA",
    5: "IMPROVED",
    6: "NO CLEAR CHANGE",
    7: "HURT",
    8: "NOT ENOUGH DATA",
}


def build_page_snapshots() -> list[PageSnapshot]:
    """Build the three demo Pages snapshots from PAGE_DATA."""
    snapshots = []
    for snapshot_date in SNAPSHOT_DATES:
        pages = {}
        for url, by_date in PAGE_DATA.items():
            clicks, impressions, ctr, position = by_date[snapshot_date]
            pages[url] = PageMetrics(
                clicks=clicks, impressions=impressions, ctr=ctr, position=position
            )
        snapshots.append(
            PageSnapshot(
                date=snapshot_date,
                label=SNAPSHOT_LABELS[snapshot_date],
                pages=pages,
            )
        )
    return snapshots


def build_query_snapshots() -> list[QuerySnapshot]:
    """Build the demo Queries snapshots from QUERY_DATA."""
    snapshots = []
    for page, by_date in QUERY_DATA.items():
        for snapshot_date, queries in by_date.items():
            snapshots.append(
                QuerySnapshot(
                    date=snapshot_date,
                    page=page,
                    label=SNAPSHOT_LABELS[snapshot_date],
                    queries={
                        q: PageMetrics(
                            clicks=c, impressions=i, ctr=ctr, position=p
                        )
                        for q, (c, i, ctr, p) in queries.items()
                    },
                )
            )
    return snapshots


def seed_store(store) -> None:
    """Seed an empty store with the demo site, changes and snapshots.

    Raises ValueError if the store already holds changes or snapshots,
    so demo data can never silently overwrite real work.
    """
    if store.changes or store.page_snapshots:
        raise ValueError(
            "Store is not empty — demo data can only be seeded into a fresh store."
        )
    store.config["site"] = SITE
    from .models import Change

    for path, change_type, old, new, hypothesis, change_date, owner in DEMO_CHANGES:
        store.changes.append(
            Change(
                id=store.next_change_id(),
                url=SITE + path,
                change_type=change_type,
                old_value=old,
                new_value=new,
                hypothesis=hypothesis,
                date=change_date,
                owner=owner,
            )
        )
    store.page_snapshots = build_page_snapshots()
    store.query_snapshots = build_query_snapshots()
    store.save()
