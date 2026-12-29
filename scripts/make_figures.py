"""Generate deterministic EDA figures and a figure registry.

Figures are written as PNG files via matplotlib's Agg backend.  Titles and axis
labels use the original (usually English) column names to avoid missing-glyph
issues in Chinese fonts.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from qidi_io import now_iso, sha256_file, slugify, write_csv, write_json
from qidi_logging import get_logger

LOG = get_logger("qidi.figures")

MAX_FEATURE_PANELS = 12
OUTLIER_FLAG_SUFFIXES = ("_outlier_iqr", "_outlier_zscore")


def _numeric_names(frame: pd.DataFrame) -> list[str]:
    names = []
    for column in frame.columns:
        name = str(column)
        if any(name.endswith(s) for s in OUTLIER_FLAG_SUFFIXES):
            continue
        if pd.api.types.is_numeric_dtype(frame[column]) and not pd.api.types.is_bool_dtype(frame[column]):
            names.append(name)
    return names


def _save(fig: Any, path: Path) -> None:
    fig.savefig(path, dpi=150, bbox_inches="tight", facecolor="white")
    import matplotlib.pyplot as plt

    plt.close(fig)


def _grid(n_items: int, ncols: int = 3) -> tuple[int, int]:
    nrows = max(1, math.ceil(n_items / ncols))
    return nrows, ncols


def make_figures(
    frame: pd.DataFrame,
    *,
    dataset_id: str,
    out_dir: str | Path,
    target: str | None = None,
    group: str | None = None,
    source_sha256: str | None = None,
) -> dict[str, Any]:
    """Generate histograms, boxplots, correlation heatmap and target scatters."""

    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    out = Path(out_dir)
    fig_dir = out / "figures"
    fig_dir.mkdir(parents=True, exist_ok=True)
    numeric = _numeric_names(frame)
    warnings: list[str] = []
    figures: list[dict[str, Any]] = []
    if not numeric:
        warnings.append("no numeric columns; no figures generated")
        registry = {"schema_version": "1.0", "generated_at": now_iso(), "dataset_id": dataset_id, "figures": [], "warnings": warnings}
        write_json(out / "figures.json", registry)
        return registry

    plot_numeric = numeric[:MAX_FEATURE_PANELS]
    if len(numeric) > MAX_FEATURE_PANELS:
        warnings.append(f"only the first {MAX_FEATURE_PANELS} of {len(numeric)} numeric columns are plotted individually")
    plt.rcParams.update({"font.size": 9, "axes.titlesize": 10, "axes.labelsize": 9, "figure.titlesize": 12})

    # 1. Histograms
    nrows, ncols = _grid(len(plot_numeric))
    fig, axes = plt.subplots(nrows, ncols, figsize=(4.2 * ncols, 2.9 * nrows), squeeze=False)
    for ax in axes.flat:
        ax.set_visible(False)
    for ax, name in zip(axes.flat, plot_numeric):
        ax.set_visible(True)
        values = pd.to_numeric(frame[name], errors="coerce").dropna()
        if len(values):
            bins = int(max(8, min(40, round(math.sqrt(len(values)) * 1.5))))
            ax.hist(values, bins=bins, color="#4472C4", edgecolor="white", linewidth=0.5)
            if len(values) >= 2:
                ax.axvline(float(values.mean()), color="#C00000", linestyle="--", linewidth=1, label="mean")
                ax.axvline(float(values.median()), color="#ED7D31", linestyle=":", linewidth=1, label="median")
                ax.legend(fontsize=7, frameon=False)
            ax.set_title(f"{name}  (n={len(values)})")
            ax.set_ylabel("count")
        else:
            ax.text(0.5, 0.5, "no numeric observations", ha="center", va="center", transform=ax.transAxes)
            ax.set_title(name)
    fig.suptitle(f"{dataset_id}: distributions of numeric variables")
    fig.tight_layout(rect=(0, 0, 1, 0.96))
    hist_path = fig_dir / "distributions.png"
    _save(fig, hist_path)
    figures.append({"id": "fig_distributions", "type": "histograms", "path": "figures/distributions.png", "title": "Distributions of numeric variables", "numeric_columns": plot_numeric, "source_sha256": source_sha256})
    LOG.info("figure histograms path=%s panels=%d", hist_path, len(plot_numeric))

    # 2. Boxplots by group
    if group and group in frame.columns:
        levels = sorted([str(v) for v in frame[group].dropna().astype(str).unique()])
        if 2 <= len(levels) <= 12:
            nrows, ncols = _grid(len(plot_numeric))
            fig, axes = plt.subplots(nrows, ncols, figsize=(4.2 * ncols, 2.9 * nrows), squeeze=False)
            for ax in axes.flat:
                ax.set_visible(False)
            for ax, name in zip(axes.flat, plot_numeric):
                ax.set_visible(True)
                arrays = []
                labels = []
                for level in levels:
                    values = pd.to_numeric(frame.loc[frame[group].astype(str) == level, name], errors="coerce").dropna()
                    if len(values):
                        arrays.append(values.to_numpy(dtype=float))
                        labels.append(f"{level} (n={len(values)})")
                if arrays:
                    bp = ax.boxplot(arrays, patch_artist=True, showfliers=True, widths=0.6)
                    for patch in bp["boxes"]:
                        patch.set_facecolor("#9DC3E6")
                        patch.set_edgecolor("#2F5597")
                    ax.set_xticks(range(1, len(labels) + 1))
                    ax.set_xticklabels(labels, rotation=20, ha="right", fontsize=7)
                    ax.set_title(name)
                    ax.grid(axis="y", alpha=0.2)
                else:
                    ax.text(0.5, 0.5, "no data", ha="center", va="center", transform=ax.transAxes)
            fig.suptitle(f"{dataset_id}: distributions by {group}")
            fig.tight_layout(rect=(0, 0, 1, 0.96))
            box_path = fig_dir / f"boxplots_by_{slugify(group)}.png"
            _save(fig, box_path)
            figures.append({"id": "fig_boxplots_by_group", "type": "boxplots_by_group", "path": f"figures/{box_path.name}", "title": f"Numeric distributions by {group}", "group": group, "group_levels": levels, "numeric_columns": plot_numeric, "source_sha256": source_sha256})
            LOG.info("figure boxplots path=%s group=%s levels=%d", box_path, group, len(levels))
        else:
            warnings.append(f"group {group!r} has {len(levels)} levels; boxplots skipped (need 2..12)")

    # 3. Correlation heatmap
    corr_cols = numeric[: min(len(numeric), 20)]
    if len(corr_cols) >= 2:
        corr = frame[corr_cols].apply(pd.to_numeric, errors="coerce").corr(method="pearson")
        width = max(6.0, 0.55 * len(corr_cols) + 1.5)
        height = max(5.0, 0.48 * len(corr_cols) + 1.5)
        fig, ax = plt.subplots(figsize=(width, height))
        image = ax.imshow(corr.to_numpy(dtype=float), cmap="RdBu_r", vmin=-1, vmax=1)
        ax.set_xticks(range(len(corr_cols)))
        ax.set_yticks(range(len(corr_cols)))
        ax.set_xticklabels(corr_cols, rotation=60, ha="right", fontsize=7)
        ax.set_yticklabels(corr_cols, fontsize=7)
        if len(corr_cols) <= 15:
            for i in range(len(corr_cols)):
                for j in range(len(corr_cols)):
                    value = corr.iloc[i, j]
                    if pd.notna(value):
                        ax.text(j, i, f"{value:.2f}", ha="center", va="center", fontsize=6, color="black" if abs(value) < 0.6 else "white")
        fig.colorbar(image, ax=ax, fraction=0.046, pad=0.04, label="Pearson r")
        ax.set_title(f"{dataset_id}: Pearson correlation")
        fig.tight_layout()
        heat_path = fig_dir / "correlation_heatmap.png"
        _save(fig, heat_path)
        figures.append({"id": "fig_correlation_heatmap", "type": "correlation_heatmap", "path": "figures/correlation_heatmap.png", "title": "Pearson correlation heatmap", "numeric_columns": corr_cols, "source_sha256": source_sha256})
        LOG.info("figure heatmap path=%s columns=%d", heat_path, len(corr_cols))
    else:
        warnings.append("fewer than two numeric columns; correlation heatmap skipped")

    # 4. Target scatter (top absolute Pearson correlations with a numeric target)
    if target and target in frame.columns and pd.api.types.is_numeric_dtype(frame[target]):
        point_rows: list[dict[str, Any]] = []
        peers = [name for name in numeric if name != target]
        scored: list[tuple[str, float]] = []
        for name in peers:
            pair = frame[[name, target]].apply(pd.to_numeric, errors="coerce").dropna()
            if len(pair) >= 3:
                value = pair[name].corr(pair[target])
                if pd.notna(value):
                    scored.append((name, float(value)))
        scored.sort(key=lambda item: abs(item[1]), reverse=True)
        top = scored[:4]
        if top:
            nrows, ncols = _grid(len(top), 2)
            fig, axes = plt.subplots(nrows, ncols, figsize=(5.6 * ncols, 3.8 * nrows), squeeze=False)
            for ax in axes.flat:
                ax.set_visible(False)
            group_levels: list[str] = []
            if group and group in frame.columns:
                group_levels = sorted([str(v) for v in frame[group].dropna().astype(str).unique()])[:8]
            for ax, (name, r) in zip(axes.flat, top):
                ax.set_visible(True)
                pair = pd.DataFrame(
                    {
                        "analysis_row": pd.Series(np.arange(len(frame)) + 1, index=frame.index),
                        "x": pd.to_numeric(frame[name], errors="coerce"),
                        "y": pd.to_numeric(frame[target], errors="coerce"),
                        "g": frame[group].astype(str) if group and group in frame.columns else "all",
                    },
                    index=frame.index,
                ).dropna(subset=["x", "y"])
                for record in pair.itertuples(index=False):
                    point_rows.append(
                        {
                            "panel": name,
                            "feature": name,
                            "target": target,
                            "analysis_row": int(record.analysis_row),
                            "group": str(record.g),
                            "x": float(record.x),
                            "y": float(record.y),
                        }
                    )
                if group and group in frame.columns and len(group_levels) >= 2:
                    for level in group_levels:
                        subset = pair[pair["g"] == level]
                        if len(subset):
                            ax.scatter(subset["x"], subset["y"], s=14, alpha=0.65, label=level)
                    ax.legend(fontsize=6, frameon=False, title=group, title_fontsize=6)
                else:
                    ax.scatter(pair["x"], pair["y"], s=14, alpha=0.65, color="#4472C4")
                ax.set_xlabel(name)
                ax.set_ylabel(target)
                ax.set_title(f"{name} vs {target}  (r={r:.2f}, n={len(pair)})")
                ax.grid(alpha=0.2)
            fig.suptitle(f"{dataset_id}: target relationships (exploratory, not causal)")
            fig.tight_layout(rect=(0, 0, 1, 0.96))
            scatter_path = fig_dir / "target_scatter.png"
            _save(fig, scatter_path)
            points_path = fig_dir / "target_scatter_points.csv"
            write_csv(
                points_path,
                pd.DataFrame(point_rows, columns=["panel", "feature", "target", "analysis_row", "group", "x", "y"]),
            )
            figures.append(
                {
                    "id": "fig_target_scatter",
                    "type": "scatter_target",
                    "path": "figures/target_scatter.png",
                    "title": f"Target relationships with {target}",
                    "target": target,
                    "group": group,
                    "features": [name for name, _ in top],
                    "source_sha256": source_sha256,
                    "point_data": "figures/target_scatter_points.csv",
                    "point_count": len(point_rows),
                }
            )
            LOG.info("figure target scatter path=%s features=%s", scatter_path, [name for name, _ in top])
        else:
            warnings.append("no numeric feature with >=3 paired observations could be correlated with the target; scatter skipped")

    registry = {
        "schema_version": "1.0",
        "generated_at": now_iso(),
        "dataset_id": dataset_id,
        "figures": figures,
        "warnings": warnings,
        "note": "Figures are descriptive only; each PNG is reproducible from the recorded script and input SHA-256.",
    }
    write_json(out / "figures.json", registry)
    LOG.info("figures written dir=%s count=%d warnings=%d", fig_dir, len(figures), len(warnings))
    return registry


__all__ = ["make_figures"]
