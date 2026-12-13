import numpy as np

from inventory import level_from_cdf, simulate, fill_at


def test_enough_stock_serves_everything():
    demand = np.array([[2.0], [3.0], [1.0]])
    fill, _ = simulate(demand, np.full((3, 1), 10.0), lead=1)
    assert fill == 1.0


def test_missed_sales_are_lost_until_the_order_arrives():
    # Start with 2. Month 1 sells 2; the refill ordered in month 2 arrives in month 3.
    demand = np.array([[2.0], [2.0], [2.0]])
    fill, _ = simulate(demand, np.full((3, 1), 2.0), lead=1)
    assert fill == 4 / 6


def test_level_is_smallest_that_reaches_service():
    cdf = np.array([[0.2, 0.5, 0.9, 1.0]])
    assert level_from_cdf(cdf, 0.9)[0] == 2
    assert level_from_cdf(cdf, 0.91)[0] == 3


def test_fill_at_reads_between_points():
    assert fill_at([(0, 0.0, 0), (10, 0.5, 1)], 5) == 0.25
