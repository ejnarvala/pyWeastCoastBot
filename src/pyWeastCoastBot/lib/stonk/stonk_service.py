import logging
import time
from datetime import datetime
from functools import lru_cache
from zoneinfo import ZoneInfo

import pandas as pd
import yfinance as yf

from pyWeastCoastBot.lib.stonk.stock import StockHistory, StockInfo
from pyWeastCoastBot.lib.stonk.stonk_intervals import StonkIntervals


class StonkService:
    @staticmethod
    def valid_intervals(period):
        today = datetime.now(ZoneInfo("America/New_York")).date()
        period_days = {
            "1d": 1,
            "5d": 7,
            "1mo": 31,
            "3mo": 93,
            "6mo": 186,
            "1y": 366,
            "2y": 730,
            "5y": 1827,
            "10y": 3654,
            "ytd": today.timetuple().tm_yday,
            "max": float("inf"),
        }[period.value]
        limits = {"1m": 8, "2m": 60, "5m": 60, "15m": 60, "30m": 60, "90m": 60, "60m": 730, "1h": 730}
        return [interval for interval in StonkIntervals if period_days <= limits.get(interval.value, float("inf"))]

    @classmethod
    def resolve_interval(cls, period, interval=None):
        valid = cls.valid_intervals(period)
        if interval is None:
            return {
                "1d": StonkIntervals.five_minute,
                "5d": StonkIntervals.thirty_minute,
                "1mo": StonkIntervals.one_hour,
                "3mo": StonkIntervals.one_day,
                "6mo": StonkIntervals.one_day,
                "ytd": StonkIntervals.one_day,
                "1y": StonkIntervals.one_day,
                "2y": StonkIntervals.one_week,
                "5y": StonkIntervals.one_week,
                "10y": StonkIntervals.one_week,
                "max": StonkIntervals.one_month,
            }[period.value]
        if interval not in valid:
            choices = ", ".join(candidate.value for candidate in valid)
            raise ValueError(f"Interval {interval.value} is unavailable for period {period.value}. Use: {choices}.")
        return interval

    @classmethod
    @lru_cache
    def _get_cached_history(cls, ticker, ttl_hash, **params):
        del ttl_hash
        history = ticker.history(**params)
        if not history.empty:
            history = history.dropna(subset=["Open", "High", "Low", "Close"])
        if (
            not history.empty
            and params.get("period") in ("1d", "5d")
            and params.get("interval", "").endswith(("m", "h"))
        ):
            periods = ticker.get_history_metadata().get("tradingPeriods")
            if isinstance(periods, pd.DataFrame) and {"start", "end"}.issubset(periods.columns):
                extended = pd.Series(False, index=history.index)
                for session in periods.itertuples():
                    start, end = session.start, session.end
                    if pd.isna(start) or pd.isna(end):
                        continue
                    same_day = history.index.normalize() == start.normalize()
                    extended |= same_day & ((history.index < start) | (history.index >= end))
                history.attrs["extended_hours"] = extended.to_list()
        return history

    @classmethod
    @lru_cache
    def _get_cached_info(cls, ticker, ttl_hash):
        return ticker.info

    @staticmethod
    def ttl_hash(seconds=1):
        return round(time.time() / seconds)

    def get_stock_info(self, ticker):
        ticker = yf.Ticker(ticker)
        ticker_info = self._get_cached_info(ticker, ttl_hash=self.ttl_hash())
        logging.info(f"got ticker info: {ticker_info}")
        return StockInfo.from_yf_ticker_info(ticker_info)

    def get_stock_history(self, ticker, period, interval=None):
        interval = self.resolve_interval(period, interval)
        ticker = yf.Ticker(ticker)
        history = self._get_cached_history(
            ticker, period=period.value, interval=interval.value, prepost=True, ttl_hash=self.ttl_hash()
        )
        if history.empty:
            raise ValueError(
                f"No price data returned for {period.value} at {interval.value}. Try another ticker or range."
            )
        return StockHistory.from_yf_ticker_history(history)
