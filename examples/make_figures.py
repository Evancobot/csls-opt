"""Reproduce the three manuscript figures from measured benchmark data.

Run from the repository root with::

    python examples/make_figures.py

The script reads only the committed measurements in ``data/baseline.csv`` and
writes both a vector PDF and a 300-dpi PNG for each figure into ``paper/figures``.
No numerical values are invented: the plotted points are parsed from the CSV, and
the backlog labels in Figure 3 restate the values reported in manuscript Table 2.

Figure 1 is a structural architecture diagram and therefore contains no data.
"""

from __future__ import annotations

import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

# ---------------------------------------------------------------------------
# Paths and shared visual style
# ---------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parents[1]
CSV_PATH = ROOT / "data" / "baseline.csv"
OUT_DIR = ROOT / "paper" / "figures"

# Colour-blind-safe palette (Okabe-Ito subset).
C_SEQ = "#0072B2"   # sequential, blue
C_NO = "#E69F00"    # no-reuse, amber
C_FULL = "#009E73"  # full, green
C_GAP = "#D55E00"   # optimality gap line, vermilion
C_UTIL = "#0072B2"  # utilisation line, blue
BAND_COLORS = ["#E8F1FA", "#FBF3E2", "#E9F5F0"]
BAND_EDGES = ["#4C78A8", "#B8862F", "#3E8E6E"]

plt.rcParams.update(
    {
        "font.family": "DejaVu Sans",
        "font.size": 9,
        "axes.titlesize": 10,
        "axes.labelsize": 9.5,
        "axes.edgecolor": "#444444",
        "axes.linewidth": 0.8,
        "xtick.color": "#333333",
        "ytick.color": "#333333",
        "figure.dpi": 150,
        "savefig.dpi": 300,
        "savefig.bbox": "tight",
        # Embed editable TrueType fonts instead of Type3 outline fonts;
        # Type3 fonts are rejected or discouraged by journal submission systems.
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
        "axes.grid": True,
        "grid.color": "#DDDDDD",
        "grid.linewidth": 0.6,
    }
)


def _save(fig: plt.Figure, stem: str) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for suffix in ("pdf", "png"):
        target = OUT_DIR / f"{stem}.{suffix}"
        fig.savefig(target)
        print(f"wrote {target.relative_to(ROOT)}")
    plt.close(fig)


def _read_rows() -> list[dict[str, str]]:
    with CSV_PATH.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _to_float(value: str) -> float | None:
    value = value.strip()
    return float(value) if value else None


# ---------------------------------------------------------------------------
# Figure 1: three-layer architecture (no measured data)
# ---------------------------------------------------------------------------
def figure_architecture() -> None:
    fig, ax = plt.subplots(figsize=(7.6, 5.4))
    ax.set_xlim(0, 12)
    ax.set_ylim(0, 12)
    ax.axis("off")

    bands = [
        (8.15, "Solution layer", ["HiGHS backend", "Solver results", "Benchmark runner"]),
        (4.75, "Model layer", ["Pattern enumeration", "Remnant length classes", "Neutral MILP container"]),
        (1.35, "Instance layer", ["Pydantic model +\nJSON schema", "Canonical reader / writer", "Generator + data adapter"]),
    ]
    for (y, title, components), fill, edge in zip(bands, BAND_COLORS, BAND_EDGES):
        ax.add_patch(
            FancyBboxPatch(
                (0.4, y),
                11.2,
                2.7,
                boxstyle="round,pad=0.02,rounding_size=0.12",
                linewidth=1.1,
                edgecolor=edge,
                facecolor=fill,
            )
        )
        ax.text(0.7, y + 2.32, title, fontsize=10.5, fontweight="bold", color=edge, va="center")
        box_w = 3.35
        gap = 0.35
        total = 3 * box_w + 2 * gap
        x0 = (12 - total) / 2
        for j, label in enumerate(components):
            x = x0 + j * (box_w + gap)
            ax.add_patch(
                FancyBboxPatch(
                    (x, y + 0.35),
                    box_w,
                    1.35,
                    boxstyle="round,pad=0.02,rounding_size=0.08",
                    linewidth=0.9,
                    edgecolor="#555555",
                    facecolor="white",
                )
            )
            ax.text(x + box_w / 2, y + 1.02, label, ha="center", va="center", fontsize=8.7)

    # Bidirectional plain-data exchange between layers; instances/models flow up, results down.
    for y_arrow, label in (
        (7.8, "neutral model up · result records down (plain data)"),
        (4.4, "validated instance up (plain data)"),
    ):
        arrow = FancyArrowPatch(
            (1.6, y_arrow + 0.3),
            (1.6, y_arrow - 0.3),
            arrowstyle="<|-|>",
            mutation_scale=12,
            linewidth=1.1,
            color="#333333",
        )
        ax.add_patch(arrow)
        ax.text(1.9, y_arrow, label, ha="left", va="center", fontsize=8.2, color="#333333")

    _save(fig, "figure1_architecture")


# ---------------------------------------------------------------------------
# Figure 2: measured material utilisation across the three strategies
# ---------------------------------------------------------------------------
def figure_utilisation(rows: list[dict[str, str]]) -> None:
    groups = [("tiny", "tiny"), ("standard (30 s budget)", "standard_tl30s")]
    strategies = [("sequential", "Sequential", C_SEQ),
                  ("no_reuse", "No-reuse", C_NO),
                  ("full", "Full", C_FULL)]
    lookup = {(r["instance"], r["strategy"]): _to_float(r["material_utilization"]) for r in rows}

    fig, ax = plt.subplots(figsize=(7.2, 4.4))
    n = len(strategies)
    width = 0.25
    x = range(len(groups))
    for j, (key, label, color) in enumerate(strategies):
        offsets = [xi + (j - (n - 1) / 2) * width for xi in x]
        values = [lookup[(instance, key)] for _, instance in groups]
        bars = ax.bar(offsets, values, width=width, label=label, color=color, edgecolor="#333333", linewidth=0.6)
        for rect, value in zip(bars, values):
            ax.text(
                rect.get_x() + rect.get_width() / 2,
                value + 0.012,
                f"{value:.4f}",
                ha="center",
                va="bottom",
                fontsize=8,
            )

    ax.set_xticks(list(x))
    ax.set_xticklabels([name for name, _ in groups])
    ax.set_ylabel("Measured material utilisation")
    ax.set_ylim(0, 1.08)
    ax.set_axisbelow(True)
    ax.legend(frameon=False, ncol=3, loc="upper left", fontsize=8.8)
    ax.text(
        0.0,
        -0.16,
        "Standard/full terminates as a feasible solution with gap 0.0614 within the 30 s budget;\n"
        "all other bars are proven optimal. Values are parsed from data/baseline.csv.",
        transform=ax.transAxes,
        fontsize=7.6,
        color="#555555",
        va="top",
    )
    _save(fig, "figure2_utilisation")


# ---------------------------------------------------------------------------
# Figure 3: stress time/gap convergence with utilisation and backlog
# ---------------------------------------------------------------------------
def figure_stress(rows: list[dict[str, str]]) -> None:
    # Backlog counts restate manuscript Table 2 (no backlog column exists in the CSV).
    backlog = {5: 60, 15: 60, 30: 0, 60: 0}
    points = []
    for r in rows:
        if r["instance"].startswith("stress_tl") and r["strategy"] == "no_reuse":
            limit = int(r["instance"].removeprefix("stress_tl").removesuffix("s"))
            points.append(
                {
                    "limit": limit,
                    "gap": _to_float(r["gap"]),
                    "util": _to_float(r["material_utilization"]),
                }
            )
    points.sort(key=lambda item: item["limit"])
    limits = [p["limit"] for p in points]
    gaps = [p["gap"] for p in points]
    utils = [p["util"] for p in points]

    fig, ax_gap = plt.subplots(figsize=(7.4, 4.6))
    ax_util = ax_gap.twinx()

    line_gap, = ax_gap.plot(
        limits, gaps, marker="o", color=C_GAP, linewidth=1.6, markersize=6, label="Optimality gap (left)"
    )
    line_util, = ax_util.plot(
        limits, utils, marker="s", color=C_UTIL, linewidth=1.6, markersize=6, label="Material utilisation (right)"
    )

    ax_gap.set_xlabel("Time limit (s)")
    ax_gap.set_xticks(limits)
    ax_gap.set_ylabel("Optimality gap", color=C_GAP)
    ax_gap.tick_params(axis="y", labelcolor=C_GAP)
    ax_gap.set_ylim(0, 1.08)
    ax_util.set_ylabel("Material utilisation", color=C_UTIL)
    ax_util.tick_params(axis="y", labelcolor=C_UTIL)
    ax_util.set_ylim(0, 1.08)
    ax_gap.grid(True, axis="y")
    ax_util.grid(False)

    for p in points:
        ax_gap.annotate(
            f"gap {p['gap']:.4f}",
            (p["limit"], p["gap"]),
            textcoords="offset points",
            xytext=(0, 8),
            ha="center",
            fontsize=7.8,
            color=C_GAP,
        )

    # Backlog transition (values from Table 2).
    ax_gap.annotate(
        "backlog 60 units",
        (10, 0.86),
        ha="center",
        fontsize=8,
        color="#666666",
        bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="#999999", linewidth=0.6),
    )
    ax_gap.annotate(
        "backlog 0",
        (45, 0.20),
        ha="center",
        fontsize=8,
        color="#666666",
        bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="#999999", linewidth=0.6),
    )

    ax_gap.legend(
        handles=[line_gap, line_util],
        loc="center right",
        frameon=True,
        framealpha=0.92,
        edgecolor="#CCCCCC",
        fontsize=8.6,
    )
    ax_gap.text(
        0.0,
        -0.17,
        "No-reuse strategy on the 8 x 6 x 3 stress instance. The full remnant-reuse model finds no\n"
        "incumbent even at 60 s and therefore has no plottable point (see Table 2).",
        transform=ax_gap.transAxes,
        fontsize=7.6,
        color="#555555",
        va="top",
    )
    _save(fig, "figure3_stress_gap")


def main() -> None:
    rows = _read_rows()
    figure_architecture()
    figure_utilisation(rows)
    figure_stress(rows)
    print("all figures regenerated from", CSV_PATH.relative_to(ROOT))


if __name__ == "__main__":
    main()
