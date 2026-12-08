import io

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd

from pyWeastCoastBot.utils.consts import HexColors

# Set backend to Agg for headless environments
plt.switch_backend("Agg")


def generate_line_plot(
    df,
    x,
    y,
    xlabel=None,
    ylabel=None,
    legend_title=None,
    labels=None,
    show_markers=False,
    show_y_grid=False,
    date_format=None,
    convert_timezone=True,
    observed_time=False,
    extended_hours=None,
    y_start_at_zero=False,
):
    """
    Generates a matplotlib figure for a line plot.

    Args:
        df: DataFrame containing the data.
        x: Column name for x-axis or array-like data.
        y: Column name or list of column names for y-axis.
        xlabel: Label for x-axis.
        ylabel: Label for y-axis.
        legend_title: Title for the legend.
        labels: Dict for mapping column names to labels (compatibility with plotly).
        show_markers: Whether to mark each observed data point.
        show_y_grid: Whether to show subtle horizontal gridlines.
        date_format: Optional explicit date tick format.
        convert_timezone: Whether to convert datetime data to US Eastern time.
        observed_time: Whether to space datetime observations evenly, omitting time gaps.
        extended_hours: Optional boolean mask of observations outside regular stock sessions.
    """
    if labels is None:
        labels = {}

    # Resolve labels
    # If x is a string (column name), check labels
    if isinstance(x, str) and x in labels and not xlabel:
        xlabel = labels[x]

    # For y, if it's a single column
    if isinstance(y, str) and y in labels and not ylabel:
        ylabel = labels[y]

    fig, ax = plt.subplots(figsize=(10, 6))

    # Transparent background
    fig.patch.set_alpha(0.0)
    ax.patch.set_alpha(0.0)

    text_color = HexColors.WHITE

    # Prepare x data
    if isinstance(x, str) and x in df.columns:
        x_data = df[x]
    else:
        x_data = x

    # Try to convert to datetime if it looks like strings/object for better plotting
    try:
        # Check if x_data is pandas Series/Index to access dtype
        if hasattr(x_data, "dtype") and (x_data.dtype == "object" or x_data.dtype == "string"):
            x_data = pd.to_datetime(x_data)
    except Exception:
        # Fallback to original data if conversion fails
        pass

    # Convert to US Eastern timezone if datetime data
    if convert_timezone and hasattr(x_data, "dtype") and pd.api.types.is_datetime64_any_dtype(x_data):
        # If timezone-naive, assume UTC then convert
        try:
            if not hasattr(x_data.dtype, "tz") or x_data.dtype.tz is None:
                x_data = pd.DatetimeIndex(x_data).tz_localize("UTC")
            else:
                x_data = pd.DatetimeIndex(x_data)
            x_data = x_data.tz_convert("America/New_York")
        except Exception:
            # If timezone conversion fails, keep original data
            pass

    observed_dates = None
    if observed_time and hasattr(x_data, "dtype") and pd.api.types.is_datetime64_any_dtype(x_data):
        observed_dates = pd.DatetimeIndex(x_data)
        x_data = range(len(observed_dates))

    if observed_dates is not None and extended_hours is not None:
        shade_start = None
        for index, is_extended in enumerate([*extended_hours, False]):
            if is_extended and shade_start is None:
                shade_start = index
            elif not is_extended and shade_start is not None:
                ax.axvspan(shade_start - 0.5, index - 0.5, color=text_color, alpha=0.09, linewidth=0)
                shade_start = None
        if any(extended_hours):
            xlabel = f"{xlabel or 'Time'}"

    plot_options = {"linewidth": 2.5}
    if show_markers:
        plot_options.update(marker="o", markersize=4.5, markeredgewidth=0)

    # Plotting
    if isinstance(y, list):
        for col in y:
            # Get label from labels dict if available, else col name
            label = labels.get(col, col)
            ax.plot(x_data, df[col], label=label, **plot_options)
    else:
        label = labels.get(y, y)
        ax.plot(x_data, df[y], label=label, **plot_options)

    if y_start_at_zero:
        ax.set_ylim(bottom=0)

    # Styling
    for spine in ax.spines.values():
        spine.set_color(text_color)

    if show_y_grid:
        ax.set_axisbelow(True)
        ax.grid(axis="y", color=text_color, alpha=0.16, linewidth=0.8)

    ax.tick_params(axis="x", colors=text_color, labelcolor=text_color, labelsize=14)
    ax.tick_params(axis="y", colors=text_color, labelcolor=text_color, labelsize=14)

    if xlabel:
        ax.set_xlabel(xlabel, color=text_color, fontsize=18)
    if ylabel:
        ax.set_ylabel(ylabel, color=text_color, fontsize=18)

    # Legend
    if legend_title or (isinstance(y, list) and len(y) > 1):
        legend = ax.legend(title=legend_title, fontsize=14, title_fontsize=16)
        if legend:
            legend.get_frame().set_alpha(0.0)
            plt.setp(legend.get_texts(), color=text_color)
            if legend.get_title():
                plt.setp(legend.get_title(), color=text_color)

    # Auto-rotate date labels if applicable
    # fig.autofmt_xdate()

    # Use ConciseDateFormatter for better date/time labels
    if observed_dates is not None and len(observed_dates):
        day_starts = [
            index
            for index in range(1, len(observed_dates))
            if observed_dates[index].date() != observed_dates[index - 1].date()
        ]
        intraday = len(day_starts) < len(observed_dates) - 1
        if intraday:
            for index in day_starts:
                ax.axvline(index - 0.5, color=text_color, alpha=0.12, linewidth=0.8)
        tick_count = min(6, len(observed_dates))
        tick_positions = sorted(
            {round(index * (len(observed_dates) - 1) / max(tick_count - 1, 1)) for index in range(tick_count)}
        )
        if intraday and not day_starts:
            span_hours = (observed_dates[-1] - observed_dates[0]).total_seconds() / 3600
            hour_step = next(step for step in (1, 2, 3, 4, 6) if span_hours / step <= 8)
            whole_hours = [
                index
                for index, stamp in enumerate(observed_dates)
                if stamp.minute == 0 and stamp.second == 0 and stamp.hour % hour_step == 0
            ]
            if whole_hours:
                tick_positions = whole_hours
        tick_labels = []
        for index in tick_positions:
            stamp = observed_dates[index]
            time_label = stamp.strftime("%I:%M %p").lstrip("0")
            if not day_starts:
                tick_labels.append(time_label)
            elif intraday:
                tick_labels.append(f"{stamp:%b %d}\n{time_label}")
            else:
                tick_labels.append(stamp.strftime("%b %d\n%Y"))
        ax.set_xticks(tick_positions, tick_labels)
    elif hasattr(x_data, "dtype") and pd.api.types.is_datetime64_any_dtype(x_data):
        # Extract timezone from data if available
        tz = None
        if hasattr(x_data, "dtype") and hasattr(x_data.dtype, "tz"):
            tz = x_data.dtype.tz

        locator = mdates.DayLocator(interval=1, tz=tz) if date_format else mdates.AutoDateLocator(tz=tz)
        formatter = (
            mdates.DateFormatter(date_format, tz=tz) if date_format else mdates.ConciseDateFormatter(locator, tz=tz)
        )
        ax.xaxis.set_major_locator(locator)
        ax.xaxis.set_major_formatter(formatter)

    plt.tight_layout()
    return fig


def generate_line_plot_image(df, x, y, **kwargs):
    fig = generate_line_plot(df, x, y, **kwargs)
    return write_fig_to_tempfile(fig)


def write_fig_to_tempfile(fig):
    buf = io.BytesIO()
    fig.savefig(buf, format="png", transparent=True, dpi=100)
    plt.close(fig)
    buf.seek(0)
    return buf
