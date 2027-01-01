"""Plotly interactive visualizations and supplemental Matplotlib static figure (FR007, D7, D9)."""

from __future__ import annotations

import io
import textwrap
from html import escape
import math

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import networkx as nx
import numpy as np
import plotly.graph_objects as go
import plotly.io as pio

from app.services.models import ClusteringResult, MetricsResult, NetworkResult
from config import RANDOM_SEED, VISUAL_SIMPLIFICATION_EDGE_LIMIT

# Restrained academic color palette
_COLOR_CONNECTED = "#185782"
_COLOR_FILTERED = "#71939e"
_COLOR_ISOLATED = "#7965b0"
_COLOR_EDGE = "#5081a5"
_COLOR_SELF_LOOP = "#bc560d"
_COLOR_IN = "#185782"
_COLOR_OUT = "#078277"
_COLOR_CLUSTERS = ["#185782", "#078277", "#7965b0"]


def select_display_edges(
    graph: nx.DiGraph,
    edge_limit: int = VISUAL_SIMPLIFICATION_EDGE_LIMIT,
) -> tuple[list[tuple[str, str, int]], bool, int]:
    """Deterministically select edges for readability without altering the underlying graph (D7)."""
    all_edges = [
        (u, v, int(data["weight"]))
        for u, v, data in graph.edges(data=True)
    ]
    total_edges = len(all_edges)
    # Deterministic order: highest weight first, lexicographic tie-breaking
    all_edges.sort(key=lambda item: (-item[2], item[0], item[1]))
    if total_edges > edge_limit:
        return all_edges[:edge_limit], True, total_edges
    return all_edges, False, total_edges


def _layout_rows(pos):
    """Count distinct rows while ignoring small offsets on curved edges."""
    rows = 0
    last = float("-inf")
    for y in sorted(y for _, y in pos.values()):
        if y - last > 0.48:
            rows += 1
            last = y
    return rows


def _compute_layout(nodes: list[str], display_edges: list[tuple[str, str, int]]) -> dict[str, tuple[float, float]]:
    if not nodes:
        return {}
    if len(nodes) == 1:
        return {nodes[0]: (0.0, 0.0)}
    if len(nodes) > 9:
        # A force layout packs hubs tightly when most displayed edges share
        # endpoints. Allocate a slot to each label, with the hub near the centre.
        strength = dict.fromkeys(nodes, 0)
        for source, target, weight in display_edges:
            strength[source] += weight
            strength[target] += weight
        positions = {}
        # Place a dominant hub in the centre and keep linked neighbours
        # together on the perimeter. Fall back to rows for dense graphs.
        shown = [n for n in nodes if strength[n]]
        if 10 <= len(shown) <= 21:
            hub = max(shown, key=strength.get)
            neighbors = nx.Graph()
            neighbors.add_nodes_from(n for n in shown if n != hub)
            neighbors.add_edges_from((a, b) for a, b, _ in display_edges if hub not in (a, b))
            # Start chains at an endpoint to avoid long chords across the hub.
            order = []
            for component in nx.connected_components(neighbors):
                start = min(component, key=lambda n: (neighbors.degree[n], n))
                order.extend(nx.dfs_preorder_nodes(neighbors, source=start))
            positions[hub] = (0, -3)
            for j, name in enumerate(order):
                angle = math.tau * j / len(order)
                positions[name] = (4.5 * math.cos(angle), -3 + 3 * math.sin(angle))

        # Reserve space for a marker, up to three wrapped lines and a gap.
        pitch = 1.42 if positions else 1.0
        offset = 8.0 / pitch if positions else 0
        for connected in ((False,) if positions else (True, False)):
            group = [n for n in nodes if bool(strength[n]) == connected]
            if not group:
                continue
            columns = min(6, math.ceil(math.sqrt(len(group))))
            rows = math.ceil(len(group) / columns)
            slots = [(1.5 * (i % columns - (columns - 1) / 2), -(i // columns))
                     for i in range(len(group))]
            if connected:
                group.sort(key=lambda n: -strength[n])
                slots.sort(key=lambda xy: xy[0]**2 + (xy[1] + (rows-1)/2)**2)
            for name, (x, y) in zip(group, slots):
                positions[name] = (x, (y - offset) * pitch)
            offset += rows + 0.35
        return positions
    if not display_edges:
        pos = nx.circular_layout(nodes)
        return {n: (float(xy[0]), float(xy[1])) for n, xy in pos.items()}

    layout_graph = nx.DiGraph()
    layout_graph.add_nodes_from(nodes)
    for u, v, w in display_edges:
        if u != v:
            layout_graph.add_edge(u, v, weight=math.log1p(w))
    k_val = max(0.8, 1.8 / math.sqrt(len(nodes)))
    pos = nx.spring_layout(layout_graph, seed=RANDOM_SEED, k=k_val, iterations=80, weight="weight")
    return {n: (float(xy[0]), float(xy[1])) for n, xy in pos.items()}


def _curved_edge_points(
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    curvature: float,
    steps: int = 18,
) -> tuple[list[float], list[float], float, float]:
    """Quadratic Bezier points so bidirectional pairs remain visually distinct."""
    dx = x1 - x0
    dy = y1 - y0
    dist = math.hypot(dx, dy) or 1e-9
    nx_perp = -dy / dist
    ny_perp = dx / dist
    cx = (x0 + x1) / 2.0 + nx_perp * curvature * dist
    cy = (y0 + y1) / 2.0 + ny_perp * curvature * dist
    ts = [i / steps for i in range(steps + 1)]
    xs = [(1 - t) ** 2 * x0 + 2 * (1 - t) * t * cx + t**2 * x1 for t in ts]
    ys = [(1 - t) ** 2 * y0 + 2 * (1 - t) * t * cy + t**2 * y1 for t in ts]
    mid_x = 0.25 * x0 + 0.5 * cx + 0.25 * x1
    mid_y = 0.25 * y0 + 0.5 * cy + 0.25 * y1
    return xs, ys, mid_x, mid_y


def _self_loop_points(x: float, y: float, radius: float = 0.14, steps: int = 24) -> tuple[list[float], list[float]]:
    cx = x
    cy = y + radius * 1.15
    angles = np.linspace(-math.pi * 0.35, math.pi * 1.35, steps)
    xs = (cx + radius * np.cos(angles)).tolist()
    ys = (cy + radius * np.sin(angles)).tolist()
    return xs, ys


def _radial_label(x, y, loop):
    """Place labels beyond the perimeter, leaving room for loops above nodes."""
    if x == 0 and y == -3:
        return -0.36, y, "middle left"
    if abs(x) >= 2.85:
        side = "left" if x < 0 else "right"
        gap = 0.48 if loop else 0.22
        y += 0.36 if y > -1.4 else -0.42 if y < -4.6 else 0
        return x + math.copysign(gap, x), y, "middle " + side
    if y > -3:
        return x, y + (0.96 if loop else 0.23), "top center"
    return x, y - 0.36, "bottom center"


def _wrap_activity(name):
    return textwrap.wrap(name, 14, max_lines=3, placeholder="…")


def build_network_figure(
    network: NetworkResult,
    metrics: MetricsResult,
    edge_limit: int = VISUAL_SIMPLIFICATION_EDGE_LIMIT,
) -> tuple[go.Figure, bool, int, int]:
    """Build interactive Plotly directed weighted transition network graph (FR007, D7)."""
    display_edges, is_simplified, total_edges = select_display_edges(network.graph, edge_limit=edge_limit)
    pos = _compute_layout(network.activities, display_edges)
    by_act = {row.activity_name: row for row in metrics.activity_metrics}

    max_w = max((w for _, _, w in display_edges), default=1)
    edge_pair_set = {(u, v) for u, v, _ in display_edges}

    fig = go.Figure()
    annotations: list[dict] = []
    hover_x: list[float] = []
    hover_y: list[float] = []
    hover_text: list[str] = []

    has_regular_edge = False
    has_self_loop = False

    # Draw directed edges as weighted traces + directional arrowheads via annotations
    for u, v, w in display_edges:
        x0, y0 = pos[u]
        x1, y1 = pos[v]
        width = 1.17 + 4.23 * (math.log1p(w) / math.log1p(max_w)) if max_w > 0 else 1.5

        if u == v:
            has_self_loop = True
            xs, ys = _self_loop_points(x0, y0, radius=0.38 if len(pos) > 9 else 0.14)
            fig.add_trace(
                go.Scatter(
                    x=xs,
                    y=ys,
                    mode="lines", meta=[escape(u), escape(v)],
                    line=dict(color=_COLOR_SELF_LOOP, width=width),
                    hoverinfo="skip",
                    showlegend=False,
                )
            )
            annotations.append(
                dict(
                    x=xs[-3],
                    y=ys[-3],
                    ax=xs[-7],
                    ay=ys[-7],
                    xref="x",
                    yref="y",
                    axref="x",
                    ayref="y",
                    showarrow=True,
                    arrowhead=3,
                    arrowsize=1.06,
                    arrowwidth=3.4,
                    arrowcolor="#a74003",
                    text="",
                )
            )
            mx, my = xs[len(xs) // 2], ys[len(ys) // 2]
            hover_x.append(mx)
            hover_y.append(my)
            hover_text.append(f"Self-loop: {escape(u)} &rarr; {escape(v)}<br>Weight (frequency): {w:,}")
        else:
            has_regular_edge = True
            curvature = 0.13 if (v, u) in edge_pair_set else 0.055
            xs, ys, mx, my = _curved_edge_points(x0, y0, x1, y1, curvature=curvature)
            fig.add_trace(
                go.Scatter(
                    x=xs,
                    y=ys,
                    mode="lines", meta=[escape(u), escape(v)],
                    line=dict(color=_COLOR_EDGE, width=width),
                    opacity=0.79,
                    hoverinfo="skip",
                    showlegend=False,
                )
            )
            # Place arrowhead slightly before destination center so it stays visible
            tip_idx = 11 if (v, u) in edge_pair_set else 12
            if len(display_edges) <= 20:
                mx, my = xs[7], ys[7]
            annotations.append(
                dict(
                    x=xs[tip_idx],
                    y=ys[tip_idx],
                    ax=xs[tip_idx - 3],
                    ay=ys[tip_idx - 3],
                    xref="x",
                    yref="y",
                    axref="x",
                    ayref="y",
                    showarrow=True,
                    arrowhead=3,
                    arrowsize=1.06,
                    arrowwidth=3.4,
                    arrowcolor="#013d64",
                    text="",
                )
            )
            hover_x.append(mx)
            hover_y.append(my)
            hover_text.append(f"{escape(u)} &rarr; {escape(v)}<br>Weight (frequency): {w:,}")

    # Invisible midpoint markers carry edge hover info + weight label on small graphs
    if hover_x:
        show_edge_labels = len(display_edges) <= 20
        fig.add_trace(
            go.Scatter(
                x=hover_x,
                y=hover_y,
                mode="markers+text" if show_edge_labels else "markers",
                marker=dict(size=8, color="rgba(31,78,121,0.01)"),
                text=[str(w) for _, _, w in display_edges] if show_edge_labels else None,
                textposition="middle center",
                textfont=dict(size=13, color="#12334a"),
                hovertext=hover_text,
                hoverinfo="text",
                showlegend=False,
                name="Edge weights",
            )
        )

    # Legend entries for edge types
    if has_regular_edge:
        fig.add_trace(
            go.Scatter(
                x=[None],
                y=[None],
                mode="lines",
                line=dict(color=_COLOR_EDGE, width=2.2),
                name="Directed transition",
            )
        )
    if has_self_loop:
        fig.add_trace(
            go.Scatter(
                x=[None],
                y=[None],
                mode="lines",
                line=dict(color=_COLOR_SELF_LOOP, width=2.2),
                name="Self-loop transition",
            )
        )

    # Separate connected vs isolated nodes strictly using the COMPLETE graph metrics
    visible = {node for u, v, _ in display_edges for node in (u, v)}
    connected_nodes = [
        act for act in network.activities
        if by_act[act].unweighted_in_degree > 0 or by_act[act].unweighted_out_degree > 0
    ]
    isolated_nodes = [
        act for act in network.activities
        if by_act[act].unweighted_in_degree == 0 and by_act[act].unweighted_out_degree == 0
    ]
    max_deg = max(
        (r.weighted_in_degree + r.weighted_out_degree for r in metrics.activity_metrics),
        default=1,
    ) or 1

    radial = 10 <= len(visible) <= 21

    def _add_node_trace(subset: list[str], name: str, color: str) -> None:
        if not subset:
            return
        xs = [pos[a][0] for a in subset]
        ys = [pos[a][1] for a in subset]
        sizes = [
            16 + 27 * math.sqrt((by_act[a].weighted_in_degree + by_act[a].weighted_out_degree) / max_deg)
            for a in subset
        ]
        ring = radial and name == "Linked activity"
        labels = ["<br>".join(map(escape, _wrap_activity(a))) for a in subset]
        hovers = []
        for a in subset:
            r = by_act[a]
            in_c = f"{r.in_degree_centrality:.4f}" if r.in_degree_centrality is not None else "Undefined (N <= 1)"
            out_c = f"{r.out_degree_centrality:.4f}" if r.out_degree_centrality is not None else "Undefined (N <= 1)"
            hovers.append(
                f"<b>{escape(a)}</b><br>"
                f"Weighted in / out: {r.weighted_in_degree:,} / {r.weighted_out_degree:,}<br>"
                f"Unweighted in / out: {r.unweighted_in_degree} / {r.unweighted_out_degree}<br>"
                f"Self-loop weight: {r.self_loop_weight:,}<br>"
                f"In / out centrality (non-loop): {in_c} / {out_c}"
            )
        fig.add_trace(
            go.Scatter(
                x=xs,
                y=ys,
                mode="markers" if ring else "markers+text",
                marker=dict(size=sizes, color=color, line=dict(width=1.4, color="#ffffff")),
                text=None if ring else labels,
                textposition="bottom center", cliponaxis=False,
                textfont=dict(size=16 if len(pos) > 21 else 18, weight=700, color="#12334a"),
                hovertext=hovers,
                hoverinfo="text",
                name=name,
            )
        )

        if ring:
            # Data coordinates survive zoom, resize, offline export and re-render.
            slots = [_radial_label(*pos[a], (a, a) in edge_pair_set) for a in subset]
            lx, ly, anchors = zip(*slots)
            fig.add_trace(go.Scatter(
                x=lx, y=ly, mode="text", text=labels, textposition=anchors,
                textfont=dict(size=22, weight=700, color="#12334a"),
                hoverinfo="skip", showlegend=False, cliponaxis=False,
                name="Activity labels",
            ))

    _add_node_trace([n for n in connected_nodes if n in visible], "Linked activity", _COLOR_CONNECTED)
    _add_node_trace([n for n in connected_nodes if n not in visible], "Links outside top edges", _COLOR_FILTERED)
    _add_node_trace(isolated_nodes, "Isolated activity", _COLOR_ISOLATED)

    title_suffix = (
        f" (Display simplified: top {len(display_edges)} of {total_edges} edges by weight)"
        if is_simplified
        else f" ({total_edges} directed edge{'s' if total_edges != 1 else ''})"
    )
    rows = _layout_rows(pos)
    height = max(560, 200 + 120 * rows) if len(pos) > 9 else 560
    if radial:
        height = max(900, int((2.1 - min(y for _, y in pos.values()) + 1.45) * 78) + 170)
    fig.update_layout(
        font=dict(family="Segoe UI, Arial, sans-serif", color="#22405a"),
        title=dict(text=f"Directed Weighted Transition Network{title_suffix}", x=0.02, font=dict(size=15, color="#185782")),
        annotations=annotations,
        showlegend=True,
        legend=dict(font=dict(size=18), orientation="h", yanchor="middle", y=-65/(height-167), xanchor="center", x=0.5),
        hovermode="closest",
        xaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
        yaxis=dict(showgrid=False, zeroline=False, showticklabels=False, automargin=True),
        margin=dict(l=128, r=128, t=52, b=115),
        height=height,
        plot_bgcolor="#f7fafc",
        paper_bgcolor="#ffffff",
    )
    if radial:
        fig.update_layout(margin=dict(l=165, r=165),
                          xaxis_range=[-5.25, 5.25],
                          yaxis_range=[min(y for _, y in pos.values()) - 1.45, 2.1])
    return fig, is_simplified, len(display_edges), total_edges


def build_transition_matrix_figure(network: NetworkResult) -> go.Figure:
    """Build Plotly heatmap for the aggregate transition frequency matrix (rows=source, cols=target)."""
    mat = network.transition_matrix
    activities = [escape(name) for name in mat.index]
    z_vals = mat.to_numpy()
    show_text = len(activities) <= 15
    # Compress only the colour spacing. Counts stay literal in z, hover and exports.
    peak = max(1, int(z_vals.max()) if z_vals.size else 1)
    stops = [0, 1, 10, 100, 1000, 10000]
    palette = ["#f3f7fa", "#b9e9df", "#62cbba", "#139689", "#176695", "#323d85"]
    scale = [(v / peak, col) for v, col in zip(stops, palette) if v < peak]
    scale.append((1, "#172c56"))

    fig = go.Figure(
        data=go.Heatmap(
            z=z_vals,
            x=activities,
            y=activities,
            colorscale=scale, zmin=0, zmax=peak,
            showscale=False,
            text=z_vals if show_text else None,
            texttemplate="%{text}" if show_text else None,
            hovertemplate="From: %{y}<br>To: %{x}<br>Frequency: %{z:,}<extra></extra>",
        )
    )
    # Show evenly spaced reference swatches for the nonlinear colour stops.
    for i, (fraction, colour) in enumerate(scale):
        fig.add_annotation(x=i/(len(scale)-1), y=1, yshift=32, xref="paper", yref="paper",
                           text=f"{round(fraction * peak):,}", showarrow=False,
                           bgcolor=colour, borderpad=4, xanchor="center",
                           font=dict(size=12, color="#102f44" if i < 3 and fraction < 1 else "white"))
    height = max(430, min(1900, 300 + 21 * len(activities)))
    fig.update_layout(
        font=dict(family="Segoe UI, Arial, sans-serif", color="#22405a"),
        title=dict(text="Transitions · nonlinear scale · hover for exact counts", x=0.02, font=dict(size=15, color="#185782")),
        xaxis=dict(type="category", automargin=True, title="Target Activity (To)", tickangle=-40, tickfont=dict(size=13)),
        yaxis=dict(type="category", automargin=True, title="Source Activity (From)", autorange="reversed", tickfont=dict(size=13)),
        margin=dict(l=140, r=45, t=86, b=130),
        height=height,
        paper_bgcolor="#ffffff",
    )
    return fig


def build_activity_degree_figure(metrics: MetricsResult, top_n: int = 15) -> go.Figure:
    """Build grouped bar chart of weighted in-degree and out-degree for top activities."""
    ordered = sorted(
        metrics.activity_metrics,
        key=lambda r: (-(r.weighted_in_degree + r.weighted_out_degree), r.activity_name),
    )[:top_n]
    names = [escape(r.activity_name) for r in ordered][::-1]
    w_in = [r.weighted_in_degree for r in ordered][::-1]
    w_out = [r.weighted_out_degree for r in ordered][::-1]

    fig = go.Figure()
    fig.add_trace(go.Bar(name="Weighted In-Degree", y=names, x=w_in, orientation="h", texttemplate="%{x:,}", textposition="outside", textfont=dict(size=13), cliponaxis=False, marker_color=_COLOR_IN))
    fig.add_trace(go.Bar(name="Weighted Out-Degree", y=names, x=w_out, orientation="h", texttemplate="%{x:,}", textposition="outside", textfont=dict(size=13), cliponaxis=False, marker_color=_COLOR_OUT))

    subtitle = f"Top {len(ordered)} of {metrics.node_count} Activities" if metrics.node_count > top_n else "All Activities"
    fig.update_layout(
        font=dict(family="Segoe UI, Arial, sans-serif", color="#22405a"),
        title=dict(text=f"Activity Weighted Degrees ({subtitle})", x=0.02, font=dict(size=15, color="#185782")),
        barmode="group", bargap=0.18,
        xaxis=dict(title="Observed Transition Frequency (incl. self-loops)", gridcolor="#dce8ee"),
        yaxis=dict(type="category", automargin=True, tickfont=dict(size=13)),
        legend=dict(orientation="h", yanchor="bottom", y=-0.22, xanchor="center", x=0.5),
        margin=dict(l=165, r=72, t=50, b=75),
        height=max(360, 165 + 43 * len(ordered)),
        paper_bgcolor="#ffffff",
        plot_bgcolor="#f7fafc",
    )
    return fig


def build_cluster_distribution_figure(clustering: ClusteringResult) -> go.Figure | None:
    """Build bar chart of student counts per descriptive cluster (no WCSS/silhouette per D6)."""
    if not clustering.available or not clustering.cluster_summaries:
        return None
    labels = [cs.behavior_label for cs in clustering.cluster_summaries]
    counts = [cs.student_count for cs in clustering.cluster_summaries]
    pcts = [f"{cs.student_count} ({cs.proportion * 100:.1f}%)" for cs in clustering.cluster_summaries]
    colors = [_COLOR_CLUSTERS[i % len(_COLOR_CLUSTERS)] for i in range(len(labels))]

    fig = go.Figure(
        data=go.Bar(
            x=labels,
            y=counts,
            text=pcts,
            textposition="outside",
            marker_color=colors,
            hovertemplate="%{x}<br>Students: %{y}<extra></extra>",
        )
    )
    fig.update_layout(
        font=dict(family="Segoe UI, Arial, sans-serif", color="#22405a"),
        title=dict(text="Student Distribution Across Behavior Clusters (K = 3)", x=0.02, font=dict(size=15, color="#185782")),
        xaxis=dict(title="Descriptive Cluster", tickangle=0, tickfont=dict(size=13)),
        yaxis=dict(title="Number of Students", range=[0, max(counts)*1.2]),
        bargap=0.43,
        margin=dict(l=60, r=30, t=55, b=95),
        height=390,
        paper_bgcolor="#ffffff",
        plot_bgcolor="#f7fafc",
    )
    return fig


def figure_to_div(fig: go.Figure) -> str:
    """Render Plotly figure as an HTML fragment expecting shared local /assets/plotly.js."""
    return pio.to_html(
        fig,
        full_html=False,
        include_plotlyjs=False,
        config={"responsive": True, "displaylogo": False, "toImageButtonOptions": {"scale": 2}},
    )


def figure_to_standalone_html(fig: go.Figure) -> str:
    """Render self-contained offline HTML Plotly figure (D9, zero CDN script dependencies)."""
    # Keep the network legible on narrow screens without resizing other exports.
    network = any(t.name == "Linked activity" for t in fig.data)
    html = pio.to_html(
        fig,
        full_html=True,
        include_plotlyjs=True,
        config={"responsive": True, "displaylogo": False, "toImageButtonOptions": {"scale": 2}},
    )
    if network:
        css = "<style>.plotly-graph-div{min-width:1200px}.textpoint text{paint-order:stroke;stroke:white;stroke-width:4px}</style>"
        html = html.replace("</head>", css + "</head>", 1)
    return html


def build_static_network_png(
    network: NetworkResult,
    metrics: MetricsResult,
    edge_limit: int = VISUAL_SIMPLIFICATION_EDGE_LIMIT,
) -> bytes:
    """Supplemental static Matplotlib overview image for the printable analytical report."""
    display_edges, is_simplified, total_edges = select_display_edges(network.graph, edge_limit=edge_limit)
    pos = _compute_layout(network.activities, display_edges)
    sub_graph = nx.DiGraph()
    sub_graph.add_nodes_from(network.activities)
    for u, v, w in display_edges:
        sub_graph.add_edge(u, v, weight=w)

    rows = _layout_rows(pos)
    fig, ax = plt.subplots(figsize=(14, max(7, min(20, rows * 1.02))), dpi=175)
    by_act = {r.activity_name: r for r in metrics.activity_metrics}
    visible = {node for u, v, _ in display_edges for node in (u, v)}
    node_colors = [
        _COLOR_CONNECTED if n in visible else
        _COLOR_FILTERED if (by_act[n].unweighted_in_degree > 0 or by_act[n].unweighted_out_degree > 0) else _COLOR_ISOLATED
        for n in network.activities
    ]
    max_w = max((w for _, _, w in display_edges), default=1)
    edge_widths = [0.7 + 2.6 * (math.log1p(w) / math.log1p(max_w)) for _, _, w in display_edges]

    peak = max((r.weighted_in_degree + r.weighted_out_degree for r in by_act.values()), default=1) or 1
    sizes = [(8 + 13 * math.sqrt((by_act[n].weighted_in_degree + by_act[n].weighted_out_degree) / peak))**2
             for n in network.activities]
    pairs = {(u, v) for u, v, _ in display_edges}
    for (u, v, _), width in zip(display_edges, edge_widths):
        if u == v:
            xs, ys = _self_loop_points(*pos[u], radius=0.38 if len(pos) > 9 else 0.14)
            color = _COLOR_SELF_LOOP
        else:
            xs, ys, _, _ = _curved_edge_points(*pos[u], *pos[v], 0.13 if (v, u) in pairs else 0.055)
            color = _COLOR_EDGE
        ax.plot(xs, ys, linewidth=width * 1.12, color=color, alpha=0.8, zorder=1)
        k = int(len(xs) * 0.66)
        ax.annotate("", (xs[k], ys[k]), (xs[k-3], ys[k-3]),
                    arrowprops=dict(arrowstyle="-|>", mutation_scale=19, lw=1.9,
                                    color=color if u == v else "#013d64", shrinkA=0, shrinkB=0))
    nx.draw_networkx_nodes(sub_graph, pos, node_color=node_colors, node_size=sizes, alpha=0.95, ax=ax)
    with matplotlib.rc_context({"text.parse_math": False}):
        for name, (x, y) in pos.items():
            ring = 10 <= len(visible) <= 21 and name in visible
            lx, ly, anchor = (_radial_label(x, y, (name, name) in pairs) if ring
                              else (x, y - 0.20, "bottom center"))
            vertical, horizontal = anchor.split()
            ax.text(lx, ly, "\n".join(_wrap_activity(name)), fontsize=11 if ring else 9,
                    weight="bold", color="#12334a", zorder=4,
                    ha={"left": "right", "right": "left"}.get(horizontal, "center"),
                    va={"top": "bottom", "bottom": "top"}.get(vertical, "center"),
                    bbox=dict(facecolor="white", edgecolor="none", alpha=0.88, pad=0.3))
    ax.margins(x=0.19, y=0.10 if len(pos) > 9 else 0.25)

    title = "Transition Network Overview"
    if is_simplified:
        title += f" (simplified: top {len(display_edges)} of {total_edges} edges by weight)"
    if is_simplified:
        title += "  ·  Teal-grey nodes have links outside this view"
    ax.set_title(title, fontsize=11, color="#175275", pad=10)
    ax.axis("off")
    fig.tight_layout()

    buf = io.BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight")
    plt.close(fig)
    return buf.getvalue()
