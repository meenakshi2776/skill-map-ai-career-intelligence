"""Plotly figures. Each function takes prepared data and returns a figure."""

from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from scipy.spatial import ConvexHull

from .salary_analysis import format_money

INK, MUTED, GRID = "#16263A", "#566877", "#DDE6EB"
DATA, YOU, LAND = "#1F78B4", "#A3155A", "#E3EDF1"
# Checked for colour-blind separation. Magenta (YOU) is reserved for the user's own skills.
SERIES = ["#1F78B4", "#C9622B", "#5B4BA8", "#1E9E77"]
SEQUENTIAL = [[0, "#F3F8FB"], [0.25, "#C3DCEB"], [0.5, "#82B6D6"], [0.75, "#3C86B8"], [1, "#0F4C75"]]
FONT = "Overpass, sans-serif"


def _layout(figure: go.Figure, height: int, **options) -> go.Figure:
    settings = {
        "height": height, "margin": {"l": 8, "r": 16, "t": 8, "b": 8},
        "font": {"family": FONT, "size": 14, "color": INK},
        "paper_bgcolor": "rgba(0,0,0,0)", "plot_bgcolor": "rgba(0,0,0,0)",
        "hoverlabel": {"bgcolor": "#FFFFFF", "bordercolor": "#CBD8DF", "font": {"family": FONT, "color": INK, "size": 13}},
        "showlegend": False, "bargap": 0.34, "dragmode": False,
    }
    figure.update_layout(**{**settings, **options})
    figure.update_xaxes(gridcolor=GRID, zeroline=False, automargin=True, title_font_color=MUTED)
    figure.update_yaxes(gridcolor=GRID, zeroline=False, automargin=True, title_font_color=MUTED)
    return figure


def share_bars(table: pd.DataFrame, label: str, highlight=(), unit: str = "of postings") -> go.Figure:
    """Horizontal bars of ``share`` with direct labels. Highlighted rows use the "you" colour."""
    data = table.iloc[::-1]
    figure = go.Figure(go.Bar(
        x=data["share"], y=data[label], orientation="h", cliponaxis=False,
        marker={"color": [YOU if name in highlight else DATA for name in data[label]], "cornerradius": 3},
        text=[f"{v:.0%}" if v >= 0.0995 else f"{v:.1%}" for v in data["share"]], textposition="outside",
        textfont={"color": INK, "size": 13},
        customdata=np.column_stack([data["postings"]]),
        hovertemplate=f"<b>%{{y}}</b><br>%{{x:.1%}} {unit}<br>%{{customdata[0]:,}} postings<extra></extra>",
    ))
    figure.update_xaxes(visible=False, range=[0, (float(data["share"].max()) or 1) * 1.16 if len(data) else 1])
    figure.update_yaxes(showgrid=False, ticksuffix=" ")
    return _layout(figure, max(120, 28 * len(data) + 24))


def grouped_bars(matrix: pd.DataFrame, unit: str = "of postings") -> go.Figure:
    """One bar per column (role) for each row (skill)."""
    data = matrix.iloc[::-1]
    figure = go.Figure()
    columns = list(matrix.columns)
    # Plotly stacks groups upwards, so traces are added in reverse and the legend order is reversed back.
    for i in reversed(range(len(columns))):
        column = columns[i]
        figure.add_bar(
            x=data[column], y=data.index, name=column, orientation="h",
            marker={"color": SERIES[i % len(SERIES)], "cornerradius": 3},
            text=[f"{v:.0%}" if v >= 0.005 else "" for v in data[column]], textposition="outside",
            textfont={"color": INK, "size": 12}, cliponaxis=False,
            hovertemplate=f"<b>%{{y}}</b><br>{column}: %{{x:.1%}} {unit}<extra></extra>",
        )
    figure.update_xaxes(visible=False, range=[0, float(matrix.to_numpy().max()) * 1.14 if matrix.size else 1])
    figure.update_yaxes(showgrid=False, ticksuffix=" ")
    row = 14 + 17 * len(columns)
    return _layout(figure, max(170, row * len(data) + 60), barmode="group", bargap=0.28, bargroupgap=0.08, showlegend=True,
                   legend={"orientation": "h", "y": 1.0, "yanchor": "bottom", "x": 0, "traceorder": "reversed"},
                   margin={"l": 8, "r": 24, "t": 36, "b": 8})


def heatmap(matrix: pd.DataFrame) -> go.Figure:
    """Shares by skill and group on a single-hue scale, with values printed in the cells."""
    values = matrix.to_numpy(dtype=float)
    ceiling = max(float(values.max()), 0.01) if values.size else 1.0
    figure = go.Figure(go.Heatmap(
        z=values, x=list(matrix.columns), y=list(matrix.index), colorscale=SEQUENTIAL, zmin=0, zmax=ceiling,
        xgap=2, ygap=2, showscale=False,
        hovertemplate="<b>%{y}</b><br>%{x}: %{z:.1%} of postings<extra></extra>",
    ))
    # Setting all annotations at once is many times faster than add_annotation in a loop.
    figure.layout.annotations = [
        {"x": group, "y": name, "text": f"{values[row, column]:.0%}", "showarrow": False,
         "font": {"size": 12, "color": "#FFFFFF" if values[row, column] > 0.6 * ceiling else INK}}
        for row, name in enumerate(matrix.index) for column, group in enumerate(matrix.columns)
    ]
    wide = len(matrix.columns) > 5
    figure.update_yaxes(autorange="reversed", showgrid=False, ticksuffix=" ")
    figure.update_xaxes(side="top", showgrid=False, tickangle=-35 if wide else 0)
    return _layout(figure, 30 * len(matrix) + (130 if wide else 60))


def trend_lines(table: pd.DataFrame, x: str, y: str, series: str, percent: bool, baseline: float | None = None) -> go.Figure:
    """Lines with a shared hover and a legend."""
    figure = go.Figure()
    for i, name in enumerate(dict.fromkeys(table[series])):
        data = table[table[series] == name]
        colour = SERIES[i % len(SERIES)]
        figure.add_scatter(x=data[x], y=data[y], name=str(name), mode="lines", line={"color": colour, "width": 2},
                           hovertemplate=f"{name}: %{{y:{'.1%' if percent else '.0f'}}}<extra></extra>")
        figure.add_scatter(x=data[x].tail(1), y=data[y].tail(1), mode="markers", marker={"color": colour, "size": 8},
                           showlegend=False, hoverinfo="skip")
    if baseline is not None:
        figure.add_hline(y=baseline, line={"color": MUTED, "width": 1, "dash": "dot"})
    figure.update_yaxes(tickformat=".0%" if percent else None, rangemode="tozero")
    figure.update_xaxes(showgrid=False)
    return _layout(figure, 340, hovermode="x unified", showlegend=True,
                   legend={"orientation": "h", "y": 1.02, "yanchor": "bottom", "x": 0}, margin={"l": 8, "r": 16, "t": 40, "b": 8})


def salary_ranges(table: pd.DataFrame, label: str, currency: str) -> go.Figure:
    """Middle half of salaries as a bar with a marker at the median."""
    data = table.iloc[::-1]
    names = [f"{n} (n={c}) " for n, c in zip(data[label], data["postings"])]
    scale, title = (100_000, "\u20b9 lakh per year") if currency == "INR" else (1000, f"{currency} thousand per year")
    hover = [f"<b>{n}</b><br>Median {format_money(r.median, currency)}<br>Middle half {format_money(r.p25, currency)} to "
             f"{format_money(r.p75, currency)}<br>{r.postings} postings" for n, r in zip(data[label], data.itertuples())]
    figure = go.Figure()
    figure.add_bar(x=(data["p75"] - data["p25"]) / scale, base=data["p25"] / scale, y=names, orientation="h",
                   marker={"color": "#A9CDE2", "cornerradius": 3}, customdata=hover, width=0.36,
                   hovertemplate="%{customdata}<extra></extra>")
    figure.add_scatter(x=data["median"] / scale, y=names, mode="markers",
                       marker={"color": DATA, "size": 12, "line": {"color": "#FFFFFF", "width": 2}},
                       customdata=hover, hovertemplate="%{customdata}<extra></extra>")
    figure.layout.annotations = [
        {"x": high / scale, "y": name, "text": format_money(median, currency), "showarrow": False, "xanchor": "left", "xshift": 8,
         "font": {"size": 13, "color": INK}} for name, high, median in zip(names, data["p75"], data["median"])
    ]
    figure.update_xaxes(title=title, range=[0, float(data["p75"].max()) / scale * 1.16])
    figure.update_yaxes(showgrid=False)
    return _layout(figure, max(150, 34 * len(data) + 60))


def _territory(points: np.ndarray, radius: float) -> tuple[np.ndarray, np.ndarray]:
    """Rounded outline around a group of points."""
    around = np.linspace(0, 2 * np.pi, 14, endpoint=False)
    cloud = np.vstack([p + radius * np.column_stack([np.cos(around), np.sin(around)]) for p in points])
    hull = cloud[ConvexHull(cloud).vertices]
    return np.append(hull[:, 0], hull[0, 0]), np.append(hull[:, 1], hull[0, 1])


def place_labels(table: pd.DataFrame, order: list[str], reserved=(), on_dot=(), width: float = 1020, character: float = 6.7, line: float = 15) -> dict[str, tuple[float, float]]:
    """Greedy label placement. Each label tries eight positions around its dot and is dropped if all of them collide.

    Names in ``on_dot`` may fall back to the centre of their own dot, so the largest skills are always named.
    Coordinates are in pixels at the reference map width. Hovering still names every dot.
    """
    dots = {r.skill: (r.x, r.y, r.size / 2) for r in table.itertuples()}
    xs, ys, radii = (np.array(column) for column in zip(*dots.values()))
    names = np.array(list(dots))
    boxes, placed = list(reserved), {}
    for name in order:
        x, y, r = dots[name]
        half, up = (character * len(name) + 4) / 2, r + line / 2
        spots = [(x, y + up), (x, y - up), (x + r + half + 1, y), (x - r - half - 1, y)]
        spots += [(x + sx * (half + 0.5 * r), y + sy * (0.8 * up)) for sx in (1, -1) for sy in (1, -1)]
        spots += [(x, y)] if name in on_dot else []
        for cx, cy in spots:
            box = (cx - half, cy - line / 2, cx + half, cy + line / 2)
            if box[0] < 0 or box[2] > width:
                continue
            hits_label = any(box[0] < b[2] and b[0] < box[2] and box[1] < b[3] and b[1] < box[3] for b in boxes)
            gap = np.hypot(np.maximum(np.maximum(box[0] - xs, xs - box[2]), 0), np.maximum(np.maximum(box[1] - ys, ys - box[3]), 0))
            hits_dot = bool(((gap < 0.8 * radii) & (names != name)).any())
            if not hits_label and (not hits_dot or (cx, cy) == (x, y)):
                boxes.append(box)
                placed[name] = (cx, cy)
                break
    return placed


def skill_map(table: pd.DataFrame, have=(), target=()) -> go.Figure:
    """Map of technical skills, with skills that are requested together in the same region.

    Solid magenta marks are skills the user has; hollow magenta marks are gaps for the target role.
    """
    have, target = set(have), set(target)
    figure = go.Figure()
    width, height = float(table.attrs["width"]), float(table.attrs["height"])
    reserved, annotations = [], []
    for region, members in table.groupby("region_name"):
        points = members[["x", "y"]].to_numpy()
        for radius, colour in ((34, "#F2F6F9"), (22, LAND)):
            x, y = _territory(points, radius)
            figure.add_scatter(x=x, y=y, mode="lines", fill="toself", fillcolor=colour, hoverinfo="skip", showlegend=False,
                               line={"color": "#C5D6DF", "width": 1, "shape": "spline", "smoothing": 0.7})
        cx, cy = (points[:, 0].min() + points[:, 0].max()) / 2, points[:, 1].max() + 42
        reserved.append((cx - 4.4 * len(region), cy - 11, cx + 4.4 * len(region), cy + 11))
        annotations.append({"x": cx, "y": cy, "text": f"<b>{region}</b>", "showarrow": False, "font": {"size": 16, "color": "#2C4A5E"}})
    outline = {"color": "#FFFFFF", "width": 1}
    groups = (
        (table[~table["skill"].isin(have | target)], "Skill in demand", {"color": "#6FA9CB", "line": outline}),
        (table[table["skill"].isin(target - have)], "Gap for your target role", {"color": "#FFFFFF", "line": {"color": YOU, "width": 2.5}}),
        (table[table["skill"].isin(have)], "Skill you have", {"color": YOU, "line": outline}),
    )
    for data, name, marker in groups:
        if data.empty:
            continue
        figure.add_scatter(
            x=data["x"], y=data["y"], mode="markers", name=name, showlegend=bool(have or target),
            marker={**marker, "size": data["size"], "opacity": 1},
            customdata=np.column_stack([data["skill"], data["share"], data["postings"], data["region_name"]]),
            hovertemplate="<b>%{customdata[0]}</b><br>%{customdata[1]:.1%} of postings (%{customdata[2]:,})"
                          "<br>%{customdata[3]}<extra></extra>",
        )
    centres = dict(zip(table["skill"], zip(table["x"], table["y"])))
    ranked = table.sort_values("postings", ascending=False)["skill"].tolist()
    order = sorted(ranked, key=lambda s: 0 if s in have else 1 if s in target else 2)
    for name, (x, y) in place_labels(table, order, reserved, on_dot=set(ranked[:45]) - have, width=width).items():
        mine = name in have or name in target or (x, y) == centres[name]
        annotations.append({"x": x, "y": y, "text": name, "showarrow": False, "borderpad": 0,
                            "font": {"size": 12, "color": INK if mine else MUTED}})
    figure.layout.annotations = annotations
    figure.update_xaxes(visible=False, range=[0, width])
    figure.update_yaxes(visible=False, range=[-6, height + 6])
    return _layout(figure, int(height) + 40, showlegend=bool(have or target), margin={"l": 0, "r": 0, "t": 4, "b": 36},
                   legend={"orientation": "h", "y": 0, "yanchor": "top", "x": 0, "itemsizing": "constant"})


def confusion(labels: list[str], rows: list[list[int]]) -> go.Figure:
    """Confusion matrix with rows normalised to recall."""
    counts = np.array(rows, dtype=float)
    share = counts / np.maximum(counts.sum(axis=1, keepdims=True), 1)
    figure = go.Figure(go.Heatmap(
        z=share, x=labels, y=labels, colorscale=SEQUENTIAL, zmin=0, zmax=1, showscale=False, xgap=1, ygap=1, customdata=counts,
        text=[[f"{v:.0%}" if v >= 0.05 else "" for v in row] for row in share], texttemplate="%{text}", textfont={"size": 11},
        hovertemplate="Actual: %{y}<br>Predicted: %{x}<br>%{customdata:.0f} postings (%{z:.0%})<extra></extra>",
    ))
    figure.update_yaxes(autorange="reversed", title="Actual role (title rule)", showgrid=False)
    figure.update_xaxes(title="Predicted role", tickangle=-40, showgrid=False)
    return _layout(figure, 680)
