import unittest
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import patch

import pandas as pd
from discord import Bot

from pyWeastCoastBot.bot.cogs.stonk import Stonk, StonkResponse
from pyWeastCoastBot.lib.stonk.stock import StockHistory, StockInfo
from pyWeastCoastBot.lib.stonk.stonk_intervals import StonkIntervals
from pyWeastCoastBot.lib.stonk.stonk_periods import StonkPeriods
from pyWeastCoastBot.lib.stonk.stonk_service import StonkService
from pyWeastCoastBot.utils.math import get_percent_change


class StonkIntervalTests(unittest.TestCase):
    def test_summary_math_and_plotted_closes(self):
        history = pd.DataFrame(
            {"Open": [100, 110], "High": [120, 115], "Low": [95, 85], "Close": [110, 90]},
            index=pd.DatetimeIndex(["2026-11-12", "2026-12-13"], tz="America/New_York"),
        )
        stock = StockHistory.from_yf_ticker_history(history)
        self.assertEqual((stock.high, stock.low, stock.first_open, stock.last_close), (120, 85, 100, 90))
        self.assertEqual((stock.market_change, stock.market_change_percentage), (-10, -10))
        response = StonkResponse(SimpleNamespace(price_current=92), stock)
        self.assertEqual(response._market_change, "-$10.00 (-10.00%)")
        self.assertEqual(response._dates, "Nov 12, 2026 12:00am - Dec 13, 2026 12:00am")
        with patch("pyWeastCoastBot.lib.stonk.stock.generate_line_plot_image") as plot:
            stock.price_graph_image
            self.assertEqual(list(plot.call_args.args[0]["price"]), [110, 90])

    def test_percentage_direction_and_unchanged_prices(self):
        for current, expected in ((110, 10), (90, -10), (100, 0)):
            with self.subTest(current=current):
                self.assertEqual(get_percent_change(current, 100), expected)
        self.assertEqual(get_percent_change(10, 0), 0)

    def test_quote_high_low_fallbacks(self):
        info = StockInfo.from_yf_ticker_info(
            {
                "symbol": "TEST",
                "currentPrice": 90,
                "regularMarketOpen": 100,
                "regularMarketDayLow": 85,
                "regularMarketDayHigh": 120,
            }
        )
        self.assertEqual((info.price_last_low, info.price_last_high), (85, 120))

    def test_all_period_interval_pairs(self):
        allowed_periods = {
            "1m": {"1d", "5d"},
            "2m": {"1d", "5d", "1mo"},
            "5m": {"1d", "5d", "1mo"},
            "15m": {"1d", "5d", "1mo"},
            "30m": {"1d", "5d", "1mo"},
            "90m": {"1d", "5d", "1mo"},
            "60m": {"1d", "5d", "1mo", "3mo", "6mo", "1y", "2y", "ytd"},
            "1h": {"1d", "5d", "1mo", "3mo", "6mo", "1y", "2y", "ytd"},
        }
        with patch("pyWeastCoastBot.lib.stonk.stonk_service.datetime") as clock:
            clock.now.return_value = datetime(2026, 12, 7)
            for period in StonkPeriods:
                for interval in StonkIntervals:
                    with self.subTest(period=period.value, interval=interval.value):
                        allowed = allowed_periods.get(interval.value)
                        if allowed is None or period.value in allowed:
                            self.assertEqual(StonkService.resolve_interval(period, interval), interval)
                        else:
                            with self.assertRaisesRegex(ValueError, "Use:"):
                                StonkService.resolve_interval(period, interval)

    def test_defaults_are_valid_for_every_period(self):
        for period in StonkPeriods:
            with self.subTest(period=period.value):
                interval = StonkService.resolve_interval(period)
                self.assertIn(interval, StonkService.valid_intervals(period))
        self.assertEqual(StonkService.resolve_interval(StonkPeriods.one_day), StonkIntervals.five_minute)
        self.assertEqual(StonkService.resolve_interval(StonkPeriods.five_day), StonkIntervals.thirty_minute)
        self.assertEqual(StonkService.resolve_interval(StonkPeriods.one_month), StonkIntervals.one_hour)
        self.assertEqual(StonkService.resolve_interval(StonkPeriods.three_month), StonkIntervals.one_day)
        self.assertEqual(StonkService.resolve_interval(StonkPeriods.five_year), StonkIntervals.one_week)
        self.assertEqual(StonkService.resolve_interval(StonkPeriods.max_period), StonkIntervals.one_month)

    def test_year_to_date_retention_boundaries(self):
        with patch("pyWeastCoastBot.lib.stonk.stonk_service.datetime") as clock:
            for month, day, minute_allowed, short_allowed in (
                (1, 8, True, True),
                (1, 9, False, True),
                (3, 1, False, True),
                (3, 2, False, False),
            ):
                with self.subTest(month=month, day=day):
                    clock.now.return_value = datetime(2026, month, day)
                    valid = StonkService.valid_intervals(StonkPeriods.year_to_date)
                    self.assertEqual(StonkIntervals.one_minute in valid, minute_allowed)
                    self.assertEqual(StonkIntervals.ninety_minute in valid, short_allowed)

    def test_invalid_pair_does_not_make_network_request(self):
        with patch("pyWeastCoastBot.lib.stonk.stonk_service.yf.Ticker") as ticker:
            with self.assertRaisesRegex(ValueError, "unavailable"):
                StonkService().get_stock_history("NVDA", StonkPeriods.max_period, StonkIntervals.one_minute)
            ticker.assert_not_called()

    def test_empty_history_has_actionable_error(self):
        with patch("pyWeastCoastBot.lib.stonk.stonk_service.yf.Ticker") as ticker:
            ticker.return_value.history.return_value = pd.DataFrame()
            with self.assertRaisesRegex(ValueError, "No price data returned"):
                StonkService().get_stock_history("EMPTY", StonkPeriods.one_day)

    def test_dividend_only_rows_are_excluded(self):
        stamps = pd.DatetimeIndex(["2026-12-01 19:30", "2026-12-02 00:00", "2026-12-02 04:00"], tz="America/New_York")
        history = pd.DataFrame(
            {column: [150.0, float("nan"), 153.0] for column in ("Open", "High", "Low", "Close")}, index=stamps
        )
        history["Dividends"] = [0, 0.25, 0]
        with patch("pyWeastCoastBot.lib.stonk.stonk_service.yf.Ticker") as ticker:
            ticker.return_value.history.return_value = history
            ticker.return_value.get_history_metadata.return_value = {}
            result = StonkService().get_stock_history("NVDA", StonkPeriods.five_day)
        self.assertEqual(list(result._data.index), [stamps[0], stamps[2]])
        self.assertEqual(result.first_open, 150)
        self.assertEqual(result.last_close, 153)

    def test_slash_options_have_curated_periods_and_optional_intervals(self):
        bot = Bot()
        cog = Stonk(bot)
        bot.add_cog(cog)
        self.assertEqual([option.name for option in cog.stonk.options], ["ticker", "period", "interval"])
        option = next(option for option in cog.stonk.options if option.name == "period")
        self.assertEqual(
            [choice.value for choice in option.choices],
            ["1d", "5d", "1mo", "3mo", "6mo", "ytd", "1y", "5y", "max"],
        )
        interval = next(option for option in cog.stonk.options if option.name == "interval")
        self.assertEqual([choice.value for choice in interval.choices], ["5m", "30m", "1h", "1d", "1wk", "1mo"])
        self.assertFalse(interval.required)
        self.assertIsNone(interval.default)
