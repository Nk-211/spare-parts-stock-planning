# Spare-parts stock planning

**[Open the live demo](https://nk-211.github.io/spare-parts-stock-planning/)**

**Fill more orders without holding more stock.**

On a test year of real car spare-part sales, giving recent months more weight raised the share of units served from **74.2% to 81.8%**, with the same average stock.

![Stock held against units served](results/stock_vs_service.png)

## The problem

A parts business keeps thousands of items, and about three in four part-months have no sale at all. Too little stock loses sales. Too much ties up money and space.

A common rule is "keep N months of average sales". This project asks: **can another rule serve more orders with the same stock?**

## Data

- `carparts`: real monthly sales of car spare parts over 51 months, from the R package [expsmooth](https://github.com/robjhyndman/expsmooth) (GPL-3).
- 2,509 parts with a full history are used. 165 parts with missing months are left out.
- The data is not stored in this repository. `get_data.py` downloads it.

## How I tested it

1. Each month, a rule sees only earlier sales and sets a target stock level for every part.
2. A simulation replays real demand: stock is reviewed monthly, orders arrive 1 or 2 months later, and missed sales are lost.
3. Rules are compared **at the same average stock**, so none wins just by holding more.
4. The method is chosen on months 28 to 39 and reported on months 40 to 51.

## Results

Test year, orders arrive after 1 month:

| Rule | Units served with the same stock | Stock units needed to serve 70% |
|---|---|---|
| Months of average sales (usual rule) | 74.2% | 4,810 |
| Months of **recent-weighted** sales | **81.8%** | 3,699 |
| Poisson service level | 81.5% | 3,649 |
| Negative binomial service level | 81.6% | 3,629 |
| Past windows (no formula) | 74.4% | 4,849 |

With a 2-month lead time, the usual rule serves 76.2% and the recent-weighted rule 84.9%.

## What I learned

The probability rules (Poisson and negative binomial) looked like the answer. To check, I added a **control**: the usual rule, but using the recent-weighted average. It did just as well.

So the gain comes from **following changes in demand**, not from the probability model. Average monthly sales fell from about 1,553 units in the first year to 1,046 in the test year, so an all-history average was out of date.

**Recommendation:** give recent months more weight. It is simple enough to do in Excel.

## Limits

- Part prices are not in the data, so every unit is treated as costing the same.
- Lead times of 1 and 2 months are assumed.
- Real sales data may understate demand if stock ran out.
- There is only one test year, from one business.
- I added the recent-weighted control after seeing the first test results. On the validation year it also beat the usual rule (77.2% against 71.9%), and recency weights from 0.1 to 0.3 gave similar results (76.6% to 77.2%).

## Project files

| File | What it does |
|---|---|
| `get_data.py` | Downloads the dataset |
| `inventory.py` | Stock rules, simulation, comparison and chart |
| `test_inventory.py` | 4 tests for the simulation and helper functions |
| `results/` | Chart and summary numbers |

## Run it

Needs Python 3.10 or newer.

```bash
pip install -r requirements.txt
python get_data.py
python inventory.py
python -m pytest
```

**Tools:** Python, NumPy, SciPy, Matplotlib, pytest
