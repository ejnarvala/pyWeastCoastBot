import logging
from zoneinfo import ZoneInfo

import attr
from discord import Colour, Embed, File, Option, slash_command
from discord.ext import commands

from pyWeastCoastBot.lib.stonk.stonk_intervals import StonkIntervals
from pyWeastCoastBot.lib.stonk.stonk_periods import StonkPeriods
from pyWeastCoastBot.lib.stonk.stonk_service import StonkService
from pyWeastCoastBot.utils.consts import STONKMAN_DOWN_URL, STONKMAN_UP_URL
from pyWeastCoastBot.utils.errors import NotFound
from pyWeastCoastBot.utils.string import format_money, format_percent

service = StonkService()


class Stonk(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @slash_command(description="Stock price summary for a given period")
    async def stonk(
        self,
        ctx,
        ticker: Option(str, "Ticker to look up"),
        period: Option(
            str,
            "Period",
            choices=[
                "1d",
                "5d",
                "1mo",
                "3mo",
                "6mo",
                "ytd",
                "1y",
                "5y",
                "max",
            ],
            default="1d",
        ),
        interval: Option(
            str,
            "Optional interval override; automatically selected when omitted",
            choices=["5m", "30m", "1h", "1d", "1wk", "1mo"],
            default=None,
        ),
    ):
        await ctx.defer()
        period = StonkPeriods(period)
        interval = service.resolve_interval(period, StonkIntervals(interval) if interval else None)
        logging.info(f"Fetching stonk data for {ticker}")
        stock_info = service.get_stock_info(ticker)
        stock_history = service.get_stock_history(ticker, period, interval)
        response = StonkResponse(stock_info, stock_history)
        await ctx.followup.send(embed=response.to_embed(), file=response.price_chart_file)

    @stonk.error
    async def stonk_error(self, ctx, error):
        logging.error(f"Stonk Error: {error}")
        message = f"Stonk Error: {error.original}"
        if isinstance(error.original, NotFound):
            message = ("Could not find stonk",)
        await ctx.respond(message, ephemeral=True)


@attr.s
class StonkResponse:
    stock_info = attr.ib()
    stock_history = attr.ib()

    @property
    def price_chart_file(self):
        return File(self.stock_history.price_graph_image, filename="image.png")

    @property
    def _dates(self):
        start = self.stock_history.start_date
        end = self.stock_history.end_date
        if start.tzinfo is not None:
            start = start.astimezone(ZoneInfo("America/New_York"))
        if end.tzinfo is not None:
            end = end.astimezone(ZoneInfo("America/New_York"))
        start_time = start.strftime("%I:%M%p").lstrip("0").lower()
        end_time = end.strftime("%I:%M%p").lstrip("0").lower()
        start_label = f"{start:%b} {start.day}, {start.year} {start_time}"
        if start.date() == end.date():
            return f"{start_label} - {end_time}"
        return f"{start_label} - {end:%b} {end.day}, {end.year} {end_time}"

    @property
    def _market_price(self):
        return format_money(self.stock_info.price_current)

    @property
    def _market_change(self):
        price_change = format_money(self.stock_history.market_change)
        percent_change = format_percent(self.stock_history.market_change_percentage)
        return f"{price_change} ({percent_change})"

    @property
    def _low(self):
        return format_money(self.stock_history.low)

    @property
    def _high(self):
        return format_money(self.stock_history.high)

    @property
    def _first_open(self):
        return format_money(self.stock_history.first_open)

    @property
    def _last_close(self):
        return format_money(self.stock_history.last_close)

    @property
    def _title(self):
        return f"{self.stock_info.name} (${self.stock_info.symbol})"

    @property
    def _url(self):
        return f"https://finance.yahoo.com/quote/{self.stock_info.symbol}"

    @property
    def _description(self):
        return self.stock_info.industry

    @property
    def _color(self):
        if self.stock_history.market_change < 0:
            return Colour.red()
        else:
            return Colour.green()

    @property
    def _thumbnail(self):
        if self.stock_history.market_change < 0:
            return STONKMAN_DOWN_URL
        else:
            return STONKMAN_UP_URL

    def to_embed(self):
        embed = Embed(
            title=self._title,
            url=self._url,
            description=self._description,
            color=self._color,
        )
        embed.set_image(url="attachment://image.png")
        embed.set_thumbnail(url=self._thumbnail)
        embed.add_field(name="Current Price", value=self._market_price, inline=True)
        embed.add_field(name="High", value=self._high, inline=True)
        embed.add_field(name="Low", value=self._low, inline=True)
        embed.add_field(name="Open", value=self._first_open, inline=True)
        embed.add_field(name="Close", value=self._last_close, inline=True)
        embed.add_field(name="Change", value=self._market_change, inline=True)
        embed.add_field(name="When", value=self._dates, inline=False)

        return embed


def setup(bot):
    bot.add_cog(Stonk(bot))
