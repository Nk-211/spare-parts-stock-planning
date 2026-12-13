"""Spare-parts stock planning: serve more orders without holding more stock.

The rule many teams use is "keep N months of average sales" for every part.
This script tests that rule against rules based on the chance of demand, on
real monthly sales, and picks the winner on one year before testing it on the next.
"""
import json
import warnings
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import rdata
from scipy import stats

HERE = Path(__file__).parent
RESULTS = HERE / "results"
VALIDATION = range(27, 39)  # months 28-39: used to choose the method
TEST = range(39, 51)        # months 40-51: used once, to report the result
COVER = [0.25, 0.5, 0.75, 1, 1.25, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10]
SERVICE = [0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.85, 0.9, 0.925, 0.95, 0.97, 0.98, 0.99, 0.995, 0.999]
MAX_STOCK = 200


def load() -> tuple[np.ndarray, int]:
    """Return a (months x parts) array, keeping only parts with a full history."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = rdata.parser.parse_file(HERE / "data" / "carparts.rda")
        keep = lambda obj, attrs: obj
        data = rdata.conversion.convert(parsed, constructor_dict={"ts": keep, "mts": keep})
    sales = np.asarray(data["carparts"], dtype=float)
    complete = ~np.isnan(sales).any(axis=0)
    return sales[:, complete], int((~complete).sum())


# ---------- how much stock should each part be raised to? ----------

def recent_mean(history: np.ndarray, alpha: float = 0.1) -> np.ndarray:
    """Average monthly demand, giving newer months more weight."""
    weights = (1 - alpha) ** np.arange(len(history))[::-1]
    return weights @ history / weights.sum()


def level_from_cdf(cdf: np.ndarray, service: float) -> np.ndarray:
    """Smallest stock level whose chance of covering demand reaches `service`."""
    return (cdf < service - 1e-12).sum(axis=1)


# Each rule reads the history once and returns a function: setting -> stock levels.

def cover_months(history, horizon):
    mean = history.mean(axis=0)
    return lambda k: np.ceil(mean * horizon * k - 1e-9)


def recent_cover_months(history, horizon):
    """Control: months of cover, but using the same recent-weighted mean as the
    probability rules. It separates "newer data" from "better rule"."""
    mean = recent_mean(history)
    return lambda k: np.ceil(mean * horizon * k - 1e-9)


def poisson_rule(history, horizon):
    s = np.arange(MAX_STOCK)
    cdf = stats.poisson.cdf(s[None, :], (recent_mean(history) * horizon)[:, None])
    return lambda service: level_from_cdf(cdf, service)


def negbin_rule(history, horizon):
    """Allows demand to be lumpier than Poisson when the history shows it."""
    mean, var = history.mean(axis=0), history.var(axis=0, ddof=1)
    ratio = np.where(mean > 0, np.maximum(var / np.where(mean > 0, mean, 1), 1.0001), 1.0001)
    p = 1 / ratio
    r = np.maximum(recent_mean(history) * horizon * p / (1 - p), 1e-9)
    s = np.arange(MAX_STOCK)
    cdf = stats.nbinom.cdf(s[None, :], r[:, None], p[:, None])
    return lambda service: level_from_cdf(cdf, service)


def past_windows_rule(history, horizon):
    """No formula: use how often each total actually happened in past windows."""
    windows = sum(history[i: len(history) - horizon + 1 + i] for i in range(horizon))
    s = np.arange(MAX_STOCK, dtype=np.float32)
    cdf = (windows.astype(np.float32)[:, :, None] <= s).mean(axis=0)
    return lambda service: level_from_cdf(cdf, service)


METHODS = {
    "months_of_cover": (cover_months, COVER),
    "recent_months_of_cover": (recent_cover_months, COVER),
    "poisson": (poisson_rule, SERVICE),
    "negative_binomial": (negbin_rule, SERVICE),
    "past_windows": (past_windows_rule, SERVICE),
}


# ---------- what happens if we follow the rule month by month? ----------

def simulate(demand: np.ndarray, levels: np.ndarray, lead: int):
    """Monthly review, orders arrive `lead` months later, missed sales are lost.

    demand, levels: (months x parts). Returns (share of units served, average stock).
    """
    months, parts = demand.shape
    on_hand = levels[0].astype(float).copy()
    arriving = np.zeros((months + lead + 1, parts))
    served = stock = 0.0
    for t in range(months):
        on_hand += arriving[t]
        on_order = arriving[t + 1:].sum(axis=0)
        order = np.maximum(levels[t] - on_hand - on_order, 0)
        if lead == 0:
            on_hand += order
        else:
            arriving[t + lead] += order
        start = on_hand.sum()
        sold = np.minimum(on_hand, demand[t])
        on_hand -= sold
        served += sold.sum()
        stock += (start + on_hand.sum()) / 2
    return served / demand.sum(), stock / months


def trade_off(sales, months, method, lead):
    """Stock held and share served, for every setting of one method."""
    rule, settings = METHODS[method]
    # Each month's rule sees only the sales before that month.
    rules = [rule(sales[:t], lead + 1) for t in months]
    points = []
    for setting in settings:
        levels = np.array([level_for(setting) for level_for in rules])
        fill, stock = simulate(sales[list(months)], levels, lead)
        points.append((float(stock), float(fill), setting))
    return sorted(points)


def fill_at(points, stock):
    """Share served at a given stock level (straight line between tested settings)."""
    x, y = [p[0] for p in points], [p[1] for p in points]
    if not x[0] <= stock <= x[-1]:
        raise ValueError("stock level is outside the tested range")
    return float(np.interp(stock, x, y))


def stock_for(points, fill):
    """Stock needed to serve a given share of units, or None if never reached."""
    x, y = [p[0] for p in points], np.maximum.accumulate([p[1] for p in points])
    return float(np.interp(fill, y, x)) if fill <= y[-1] else None


def evaluate(sales, lead):
    out = {}
    for name, months in (("validation", VALIDATION), ("test", TEST)):
        curves = {m: trade_off(sales, months, m, lead) for m in METHODS}
        # Same stock for everyone: what the usual rule holds with 2 months of cover.
        budget = next(p[0] for p in curves["months_of_cover"] if p[2] == 2)
        out[name] = {
            "curves": curves,
            "stock_budget_units": round(budget),
            "units_served_pct_at_budget": {m: round(100 * fill_at(c, budget), 1) for m, c in curves.items()},
            "stock_needed_for_70pct": {m: (None if stock_for(c, 0.70) is None else round(stock_for(c, 0.70)))
                                       for m, c in curves.items()},
        }
    scores = out["validation"]["units_served_pct_at_budget"]
    out["chosen_on_validation"] = max(scores, key=scores.get)
    return out


def why_it_works(sales):
    """An all-history average is only right if demand stays the same. Did it?"""
    total = sales.sum(axis=1)
    earlier, later = sales[:27].mean(axis=0), sales[27:39].mean(axis=0)
    return {
        "units_sold_per_month_first_year": round(float(total[:12].mean())),
        "units_sold_per_month_test_year": round(float(total[list(TEST)].mean())),
        "parts_whose_demand_fell_by_half_or_more_pct": round(100 * float(((later <= earlier / 2) & (earlier > 0)).mean()), 1),
        "parts_whose_demand_rose_by_half_or_more_pct": round(100 * float(((later >= earlier * 1.5) & (later > 0)).mean()), 1),
    }


def recency_check(sales, lead=1):
    """Is the recency weight a lucky choice? Compare a few, on validation only."""
    global recent_mean
    original, out = recent_mean, {}
    budget = next(p[0] for p in trade_off(sales, VALIDATION, "months_of_cover", lead) if p[2] == 2)
    try:
        for alpha in (0.02, 0.05, 0.1, 0.2, 0.3):
            recent_mean = lambda h, alpha=alpha: original(h, alpha)
            curve = trade_off(sales, VALIDATION, "recent_months_of_cover", lead)
            out[str(alpha)] = round(100 * fill_at(curve, budget), 1)
    finally:
        recent_mean = original
    return out


def main():
    RESULTS.mkdir(exist_ok=True)
    sales, dropped = load()
    summary = {
        "parts_used": sales.shape[1],
        "parts_dropped_missing_history": dropped,
        "share_of_part_months_with_zero_sales_pct": round(100 * float((sales == 0).mean()), 1),
    }
    for lead in (1, 2):
        result = evaluate(sales, lead)
        if lead == 1:
            fig, ax = plt.subplots(figsize=(8, 4.8))
            for m, c in result["test"]["curves"].items():
                ax.plot([p[0] for p in c], [100 * p[1] for p in c], marker="o", ms=3, label=m.replace("_", " "))
            ax.axvline(result["test"]["stock_budget_units"], color="grey", ls=":", label="same stock budget")
            ax.set_xlim(0, result["test"]["stock_budget_units"] * 2)
            ax.set_xlabel("Average units held in stock")
            ax.set_ylabel("Units served from stock (%)")
            ax.set_title("Test year: more orders served for the same stock is better")
            ax.legend()
            fig.tight_layout()
            fig.savefig(RESULTS / "stock_vs_service.png", dpi=140)
        for split in ("validation", "test"):
            del result[split]["curves"]
        summary[f"lead_time_{lead}_months"] = result
    summary["why_it_works"] = why_it_works(sales)
    summary["validation_served_pct_by_recency_weight"] = recency_check(sales)
    (RESULTS / "summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
