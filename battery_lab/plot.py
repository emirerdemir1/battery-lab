"""Dependency-free SVG line charts for battery results.

The charts are plain SVG strings built with the standard library only; no
plotting package is used.  :func:`line_chart` draws one or more stacked panels
sharing a common x-axis and returns the SVG markup, optionally writing it to a
file.  Three convenience wrappers target the discharge curve, the CC/CV profile
and the SOC estimates.
"""

from __future__ import annotations

from pathlib import Path

__all__ = ["line_chart", "discharge_svg", "cccv_svg", "soc_svg"]

#: Series colours, in order.
PALETTE = [
    "#1f77b4",
    "#d62728",
    "#2ca02c",
    "#9467bd",
    "#ff7f0e",
    "#17becf",
]


def _nice_range(lo, hi, pad=0.05):
    """Return ``(lo, hi)`` widened by ``pad`` and guarded against zero width."""
    if hi <= lo:
        hi = lo + 1.0
    span = hi - lo
    return lo - pad * span, hi + pad * span


def _series_minmax(panels):
    x_lo = None
    x_hi = None
    for panel in panels:
        for series in panel["series"]:
            for x in series["x"]:
                if x_lo is None or x < x_lo:
                    x_lo = x
                if x_hi is None or x > x_hi:
                    x_hi = x
    if x_lo is None:
        x_lo, x_hi = 0.0, 1.0
    return _nice_range(x_lo, x_hi, 0.0)


def _fmt(value):
    return ("%g" % value)


def line_chart(
    panels,
    path=None,
    title="",
    xlabel="time (s)",
    width=760,
    panel_height=220,
    margin=70,
    top=50,
):
    """Render stacked line-chart ``panels`` and return the SVG string.

    Each panel is a dict ``{"ylabel": str, "series": [series, ...]}`` where a
    series is ``{"label": str, "x": [...], "y": [...], "color": optional}``.
    When ``path`` is given the SVG is written there.
    """
    x_lo, x_hi = _series_minmax(panels)
    n_panels = max(len(panels), 1)
    height = top + n_panels * panel_height + margin

    parts = []
    parts.append(
        '<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" '
        'viewBox="0 0 %d %d" font-family="monospace" font-size="12">'
        % (width, height, width, height)
    )
    parts.append('<rect width="%d" height="%d" fill="#ffffff"/>' % (width, height))
    if title:
        parts.append(
            '<text x="%d" y="28" font-size="16" font-weight="bold">%s</text>'
            % (margin // 2, title)
        )

    plot_left = margin
    plot_right = width - margin
    plot_width = plot_right - plot_left

    for p_index, panel in enumerate(panels):
        panel_top = top + p_index * panel_height
        plot_top = panel_top
        plot_bottom = panel_top + panel_height - 30
        plot_height = plot_bottom - plot_top

        series_list = panel.get("series", [])
        y_lo = None
        y_hi = None
        for series in series_list:
            for y in series["y"]:
                if y_lo is None or y < y_lo:
                    y_lo = y
                if y_hi is None or y > y_hi:
                    y_hi = y
        if y_lo is None:
            y_lo, y_hi = 0.0, 1.0
        y_lo, y_hi = _nice_range(y_lo, y_hi)

        def x_px(x):
            return plot_left + (x - x_lo) / (x_hi - x_lo) * plot_width

        def y_px(y):
            return plot_bottom - (y - y_lo) / (y_hi - y_lo) * plot_height

        parts.append(
            '<rect x="%d" y="%d" width="%d" height="%d" fill="none" '
            'stroke="#333333"/>' % (plot_left, plot_top, plot_width, plot_height)
        )

        for g in range(5):
            gy = plot_top + plot_height * g / 4.0
            value = y_hi - (y_hi - y_lo) * g / 4.0
            parts.append(
                '<line x1="%d" y1="%.2f" x2="%d" y2="%.2f" stroke="#e0e0e0"/>'
                % (plot_left, gy, plot_right, gy)
            )
            parts.append(
                '<text x="%d" y="%.2f" text-anchor="end">%s</text>'
                % (plot_left - 6, gy + 4, _fmt(value))
            )

        parts.append(
            '<text x="%d" y="%d" font-weight="bold">%s</text>'
            % (plot_left + 6, plot_top + 16, panel.get("ylabel", ""))
        )

        for s_index, series in enumerate(series_list):
            color = series.get("color") or PALETTE[s_index % len(PALETTE)]
            points = " ".join(
                "%.2f,%.2f" % (x_px(x), y_px(y))
                for x, y in zip(series["x"], series["y"])
            )
            parts.append(
                '<polyline fill="none" stroke="%s" stroke-width="1.6" '
                'points="%s"/>' % (color, points)
            )
            legend_x = plot_left + 12 + s_index * 150
            legend_y = plot_top + 34
            parts.append(
                '<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="%s" '
                'stroke-width="2"/>'
                % (legend_x, legend_y - 4, legend_x + 22, legend_y - 4, color)
            )
            parts.append(
                '<text x="%d" y="%d">%s</text>'
                % (legend_x + 28, legend_y, series["label"])
            )

    axis_y = top + n_panels * panel_height - 30 + 18
    parts.append(
        '<text x="%d" y="%d" text-anchor="middle">%s</text>'
        % ((plot_left + plot_right) // 2, axis_y, xlabel)
    )
    parts.append("</svg>")
    svg = "\n".join(parts)
    if path is not None:
        Path(path).write_text(svg, encoding="utf-8")
    return svg


def discharge_svg(simulation, path=None, title="Discharge curve"):
    """Return an SVG of a discharge: terminal voltage and OCV against time."""
    panel = {
        "ylabel": "voltage (V)",
        "series": [
            {"label": "terminal", "x": simulation.time, "y": simulation.voltage},
            {"label": "OCV", "x": simulation.time, "y": simulation.ocv},
        ],
    }
    return line_chart([panel], path=path, title=title)


def cccv_svg(result, path=None, title="CC/CV charge profile"):
    """Return an SVG of a CC/CV charge: voltage panel over current panel."""
    voltage_panel = {
        "ylabel": "voltage (V)",
        "series": [
            {"label": "terminal", "x": result.time, "y": result.voltage},
        ],
    }
    current_panel = {
        "ylabel": "current (A)",
        "series": [
            {"label": "charge current", "x": result.time, "y": result.current},
        ],
    }
    return line_chart([voltage_panel, current_panel], path=path, title=title)


def soc_svg(time, estimates, path=None, title="State-of-charge estimates"):
    """Return an SVG comparing SOC estimates.

    ``estimates`` maps a label to a SOC list (for example ``{"true": ...,
    "coulomb": ..., "OCV": ..., "EKF": ...}``).
    """
    series = []
    for label, values in estimates.items():
        series.append({"label": label, "x": list(time), "y": list(values)})
    panel = {"ylabel": "SOC", "series": series}
    return line_chart([panel], path=path, title=title)
