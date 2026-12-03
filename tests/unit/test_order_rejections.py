"""Regression tests: a rejected order must not desync a strategy's position.

Breakout and mean-reversion used to flip their long/flat flag when they *sent*
an order, so a rejected buy left them "holding" forever (they never traded
again) and a rejected sell left them "flat" while the coins were still held.
"""

from __future__ import annotations

from crypto_trading_bot.bot import TradingBot
from crypto_trading_bot.exchanges.simulated import InsufficientFunds, SimulatedExchange
from crypto_trading_bot.models import Fill, Order, Side
from crypto_trading_bot.strategies.breakout import BreakoutStrategy
from crypto_trading_bot.strategies.mean_reversion import MeanReversionStrategy


class RejectingExchange(SimulatedExchange):
    """Simulated exchange that rejects the first ``n`` orders on one side."""

    def __init__(self, reject_side: Side, n: int = 1) -> None:
        super().__init__(balances={"USDT": 100_000.0}, fee_rate=0.0)
        self.reject_side = reject_side
        self.rejects_left = n

    def execute(self, order: Order) -> Fill:
        if order.side is self.reject_side and self.rejects_left > 0:
            self.rejects_left -= 1
            raise InsufficientFunds("simulated rejection")
        return super().execute(order)


def _fills(bot: TradingBot) -> list[tuple[Side, float]]:
    return [(f.order.side, f.order.price) for f in bot.fills]


# RSI(5) falls below 35 during the drop and rises above 65 during the climb.
MR_PRICES = [float(p) for p in range(60, 20, -1)] + [float(p) for p in range(20, 80)]


def test_breakout_buys_again_after_a_rejected_buy() -> None:
    ex = RejectingExchange(Side.BUY)
    bot = TradingBot("BTC/USDT", BreakoutStrategy(entry_period=5, exit_period=3), ex)
    bot.run([100.0] * 6 + [101.0, 102.0, 103.0])  # every step up is a breakout
    assert bot.rejected == 1  # the 101 breakout buy
    assert _fills(bot) == [(Side.BUY, 102.0)]  # the next valid breakout buys
    assert ex.balance("BTC") == 1.0  # and only once


def test_breakout_sells_again_after_a_rejected_sell() -> None:
    ex = RejectingExchange(Side.SELL)
    bot = TradingBot("BTC/USDT", BreakoutStrategy(entry_period=5, exit_period=3), ex)
    bot.run([100.0] * 6 + [101.0, 102.0, 95.0, 94.0])  # buy 101, break down at 95 and 94
    assert bot.rejected == 1  # the 95 breakdown sell
    assert _fills(bot) == [(Side.BUY, 101.0), (Side.SELL, 94.0)]
    assert ex.balance("BTC") == 0.0


def test_breakout_rejected_sell_does_not_lead_to_a_second_buy() -> None:
    ex = RejectingExchange(Side.SELL, n=10)  # every sell is rejected
    bot = TradingBot("BTC/USDT", BreakoutStrategy(entry_period=3, exit_period=2), ex)
    bot.run([100.0] * 4 + [101.0, 95.0, 110.0, 120.0])  # buy, rejected exit, new highs
    assert [side for side, _ in _fills(bot)] == [Side.BUY]  # still long: no second buy
    assert ex.balance("BTC") == 1.0


def test_mean_reversion_buys_again_after_a_rejected_buy() -> None:
    ex = RejectingExchange(Side.BUY)
    strat = MeanReversionStrategy(period=5, oversold=35, overbought=65, quantity=1.0)
    bot = TradingBot("BTC/USDT", strat, ex)
    bot.run(MR_PRICES)
    assert bot.rejected == 1
    assert [side for side, _ in _fills(bot)] == [Side.BUY, Side.SELL]
    assert ex.balance("BTC") == 0.0


def test_mean_reversion_sells_again_after_a_rejected_sell() -> None:
    ex = RejectingExchange(Side.SELL)
    strat = MeanReversionStrategy(period=5, oversold=35, overbought=65, quantity=1.0)
    bot = TradingBot("BTC/USDT", strat, ex)
    bot.run(MR_PRICES)
    assert bot.rejected == 1
    assert [side for side, _ in _fills(bot)] == [Side.BUY, Side.SELL]
    assert ex.balance("BTC") == 0.0
