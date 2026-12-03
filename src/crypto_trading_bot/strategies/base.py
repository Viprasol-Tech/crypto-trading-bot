"""Strategy interface for the crypto trading bot.

A strategy reacts to a new price and returns the orders it wants to place. The
runner executes them on the exchange. Keeping strategies pure (price in, orders
out) makes them trivial to unit-test and backtest.

Part of Crypto Trading Bot by Viprasol Tech Private Limited (https://viprasol.com).
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from crypto_trading_bot.exchanges.base import Exchange
from crypto_trading_bot.models import Order, Side


class Strategy(ABC):
    """Base class for crypto trading strategies."""

    name: str = "strategy"

    @abstractmethod
    def on_price(self, symbol: str, price: float, exchange: Exchange) -> list[Order]:
        """Return orders to place given the latest price."""
        raise NotImplementedError


class LongFlatTracker:
    """Long/flat state for a one-position strategy, confirmed by the exchange.

    The runner may reject an order (insufficient funds, exchange error), so the
    state must not flip when an order is *sent*. Call :meth:`sent` with the base
    balance when emitting an order and :meth:`confirm` with the base balance at
    the start of the next tick: a buy counts only if the balance rose, a sell
    only if it fell. Coins the account already held do not count as a position.
    """

    def __init__(self) -> None:
        self.holding = False
        self._sent: tuple[Side, float] | None = None

    def sent(self, side: Side, base_balance: float) -> None:
        """Record an order just emitted and the base balance before it."""
        self._sent = (side, base_balance)

    def confirm(self, base_balance: float) -> None:
        """Settle the last order from the exchange's base balance now."""
        if self._sent is None:
            return
        side, before = self._sent
        self.holding = base_balance > before if side is Side.BUY else base_balance >= before
        self._sent = None
