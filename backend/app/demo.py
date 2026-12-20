"""Reproducible *simulated* invoices for offline demonstrations and tests."""

from datetime import datetime, timedelta

import numpy as np
import pandas as pd

COLUMNS = [
    "InvoiceNo", "StockCode", "Description", "Quantity", "InvoiceDate",
    "UnitPrice", "CustomerID", "Country",
]

# Groups of complementary products give the basket model something to discover.
# The analysis code does not know which products belong to which group.
CATALOG = (
    ("Stoneware coffee mug", 8.50), ("Pour-over coffee dripper", 16.00),
    ("Coffee filters, pack of 50", 4.25), ("Bamboo coaster set", 6.99),
    ("Cedarwood candle", 12.95), ("Reed diffuser", 18.50),
    ("Amber glass vase", 21.00), ("Fragrance oil", 6.75),
    ("Linen notebook", 9.99), ("Brass pen", 11.25),
    ("Paper clips, box of 40", 2.95), ("Desk organiser", 24.95),
    ("Enamel lunch box", 15.50), ("Insulated water bottle", 19.95),
    ("Canvas market tote", 7.85), ("Travel cutlery kit", 5.95),
    ("Herb planter", 10.25), ("Seed collection", 4.50),
    ("Garden gloves", 12.00), ("Copper watering can", 28.75),
    ("Woven throw", 34.00), ("Cotton cushion", 14.99),
    ("Linen tea towel", 5.25), ("Rattan storage basket", 25.75),
)


def generate_demo(seed: int = 73, days: int = 426) -> pd.DataFrame:
    """Build a dataset in UCI's format. No network, wall clock or global RNG."""
    if days < 1:
        raise ValueError("days must be positive")
    rng = np.random.default_rng(seed)
    start = datetime(2025, 12, 31) - timedelta(days=days - 1)
    size = 800
    countries = rng.choice(
        ["United Kingdom", "Germany", "France", "Ireland", "Spain", "Portugal"],
        size, p=[0.55, 0.14, 0.12, 0.08, 0.06, 0.05],
    )
    # Vary enrollment, attrition and purchase frequency independently.
    first = rng.integers(0, days, size)
    first[:size // 3] = 0
    last = np.where(rng.random(size) < 0.35, first + rng.integers(21, 160, size), days)
    weight = rng.lognormal(0, 0.9, size)
    weight[:10], last[:10] = 4, days  # established wholesale accounts
    sku_weights = np.array([5.0, 2.9, 1.8, 1.1] * 6) * np.repeat([2.5, 2, 1.5, 1, 1, 1], 4)
    rows = []
    number = 100000
    for d in range(days):
        day = start + timedelta(days=d)
        weekday = [0.8, 0.9, 1.0, 1.0, 1.1, 1.6, 0.65][day.weekday()]
        holiday = 1.45 if day.month in (11, 12) else 1
        orders = max(4, rng.poisson((15 + 6 * d / days) * weekday * holiday))
        available = weight * (first <= d) * (last >= d)
        visitors = rng.choice(size, orders, p=available / available.sum())
        for i, c in enumerate(visitors):
            number += 1
            timestamp = day + timedelta(minutes=int(rng.integers(7 * 60, 22 * 60)))
            customer = str(15000 + c) if rng.random() >= 0.035 else None
            sku = int(rng.choice(len(CATALOG), p=sku_weights / sku_weights.sum()))
            basket = {sku}
            if rng.random() < 0.7:
                basket.add(sku // 4 * 4 + (sku + 1) % 4)
            basket.update(int(p) for p in rng.integers(len(CATALOG), size=rng.poisson(1.35)))
            for j, product in enumerate(sorted(basket)):
                label, price = CATALOG[product]
                count = int(1 + rng.poisson(8 if c < 10 else 2))
                # Occasional bulk orders and concentrated credits exercise anomaly review.
                if d % 93 == 31 and i == 0 and j == 0:
                    count *= 80
                item = (f"R{product + 1:03d}", label)
                fields = (price, customer, str(countries[c]))
                rows.append((str(number), *item, count, timestamp, *fields))
                if rng.random() < (0.38 if d % 117 == 100 else 0.025):
                    code = "C" if rng.random() < 0.6 else "R"
                    credit = f"{code}{number}-{j}"
                    rows.append((credit, *item, -count, timestamp + timedelta(minutes=20), *fields))
    return pd.DataFrame(rows, columns=COLUMNS)
