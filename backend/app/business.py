"""Explain changes in the same two filtered periods used by the sales dashboard."""
from typing import Literal

from pydantic import BaseModel


class Insight(BaseModel):
    metric: Literal["revenue", "units", "repeat", "retention"]
    before: float | None
    after: float | None
    change: float | None  # Relative change for sales, percentage points for buyer rates.
    highlight: bool
    explanation: str


def bridge(now, prior, field):
    """Split a change in orders x average size, sharing their interaction equally."""
    n, p = now.orders, prior.orders
    total, old = getattr(now, field), getattr(prior, field)
    if not n or not p:
        return total - old, 0.0
    volume = (n - p) * (total / n + old / p) / 2
    return volume, total - old - volume


def format_effect(value, money):
    rounded = round(value, 2 if money else 1) or 0
    sign = "−" if rounded < 0 else "+" if rounded > 0 else ""
    amount = f"£{abs(rounded):,.2f}" if money else f"{abs(rounded):,.1f} units"
    return sign + amount


def business_insights(now, prior, comparable, earlier_buyers=None):
    if not comparable or not (now.orders or prior.orders):
        return []

    results = []
    for metric, size in (("revenue", "average order value"), ("units", "units per order")):
        current = getattr(now, metric)
        previous = getattr(prior, metric)
        change = current / previous - 1 if previous else None
        if not previous:
            text = f"Sales began in this comparison with {now.orders:,} orders. There is no prior sales base."
        elif not now.orders:
            text = f"No matching sales orders this period, down from {prior.orders:,}."
        else:
            volume, mix = bridge(now, prior, metric)
            money = metric == "revenue"
            text = (f"Order count ({prior.orders:,} → {now.orders:,}) contributed "
                    f"{format_effect(volume, money)}. The change in {size} contributed "
                    f"{format_effect(mix, money)}.")
        results.append(Insight(metric=metric, before=round(previous, 2), after=round(current, 2),
                               change=change, highlight=change is not None and abs(change) >= .1 - 1e-10,
                               explanation=text))

    # A buyer with 2+ orders in a period is distinct from a buyer active in both.
    previous_rate = prior.metrics().returning_rate
    current_rate = now.metrics().returning_rate
    delta = ((current_rate - previous_rate) * 100
             if current_rate is not None and previous_rate is not None else None)
    if delta is None:
        text = "Both periods need identified buyers to compare repeat rates."
    else:
        repeats = sum(n > 1 for n in now.buyers.values())
        prior_repeats = sum(n > 1 for n in prior.buyers.values())
        text = (f"{repeats:,} of {len(now.buyers):,} identified buyers ordered at least twice. "
                f"Previously, {prior_repeats:,} of {len(prior.buyers):,} did.")
        if min(len(now.buyers), len(prior.buyers)) < 20:
            text += " Small sample."
    results.append(Insight(metric="repeat", before=previous_rate, after=current_rate, change=delta,
                           highlight=delta is not None and abs(delta) >= 5 - 1e-10, explanation=text))
    if prior.buyers and not earlier_buyers:
        retained = len(prior.buyers.keys() & now.buyers.keys())
        results.append(Insight(
            metric="retention", before=None, after=retained / len(prior.buyers),
            change=None, highlight=False,
            explanation=(f"{retained:,} of {len(prior.buyers):,} prior buyers returned. "
                         "A prior retention rate needs an earlier group of identified buyers.")))
    elif earlier_buyers and prior.buyers:
        retained_then = len(earlier_buyers & prior.buyers.keys())
        retained_now = len(prior.buyers.keys() & now.buyers.keys())
        before = retained_then / len(earlier_buyers)
        after = retained_now / len(prior.buyers)
        shift = 100 * (after - before)
        note = (f"{retained_now:,} of {len(prior.buyers):,} prior buyers returned, compared with "
                f"{retained_then:,} of {len(earlier_buyers):,} in the previous transition.")
        single = {buyer for buyer, count in prior.buyers.items() if count == 1}
        repeat = prior.buyers.keys() - single
        groups = [len(prior.buyers), len(earlier_buyers)]
        if single and repeat:
            groups.extend([len(single), len(repeat)])
            note += (f" Return rates by prior orders were "
                     f"{len(single & now.buyers.keys()) / len(single):.1%} for one order and "
                     f"{len(repeat & now.buyers.keys()) / len(repeat):.1%} for two or more.")
        if min(groups) < 20:
            note += " Small sample."
        results.append(Insight(metric="retention", before=before, after=after, change=shift,
                               highlight=abs(shift) >= 5 - 1e-10, explanation=note))
    return results
