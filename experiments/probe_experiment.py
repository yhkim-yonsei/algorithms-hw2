"""Measure separate-chaining probe counts across hash-table load factors."""

from __future__ import annotations

import csv
import math
import random
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from xml.sax.saxutils import escape

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT))

from src.hash_table import HashTable


DEFAULT_CAPACITY = 4093
DEFAULT_SEED = 2026
TARGET_LOAD_FACTORS = (0.25, 0.5, 1, 2, 4)
RESULT_FIELDS = (
    "target_alpha",
    "actual_alpha",
    "capacity",
    "item_count",
    "successful_queries",
    "unsuccessful_queries",
    "measured_success",
    "theoretical_success",
    "measured_unsuccessful",
    "theoretical_unsuccessful",
    "seed",
)


def count_probes(table: HashTable, key: str) -> tuple[int, bool]:
    """Return chain nodes visited and whether the key was found."""
    index = table._index(key)
    node = table._buckets[index]
    probes = 0

    while node is not None:
        probes += 1
        if node.key == key:
            return probes, True
        node = node.next

    return probes, False


def item_count_for_alpha(target_alpha: float, capacity: int) -> int:
    """Return the nearest item count, rounding exact halves upward."""
    if not isinstance(capacity, int) or isinstance(capacity, bool):
        raise TypeError("capacity must be an integer")
    if capacity < 1:
        raise ValueError("capacity must be positive")
    if not isinstance(target_alpha, (int, float)) or isinstance(
        target_alpha, bool
    ):
        raise TypeError("target_alpha must be a number")
    if not math.isfinite(target_alpha) or target_alpha < 0:
        raise ValueError("target_alpha must be a non-negative finite number")

    return math.floor(target_alpha * capacity + 0.5)


def run_experiment(
    target_alpha: float,
    capacity: int = DEFAULT_CAPACITY,
    seed: int = DEFAULT_SEED,
    unsuccessful_trials: int | None = None,
) -> dict[str, int | float]:
    """Measure successful and unsuccessful search costs for one load factor."""
    table = HashTable(capacity=capacity, max_load=None)
    item_count = item_count_for_alpha(target_alpha, capacity)
    if item_count < 1:
        raise ValueError("target_alpha must produce at least one item")

    if unsuccessful_trials is None:
        unsuccessful_trials = capacity
    if (
        not isinstance(unsuccessful_trials, int)
        or isinstance(unsuccessful_trials, bool)
    ):
        raise TypeError("unsuccessful_trials must be an integer or None")
    if unsuccessful_trials < 1:
        raise ValueError("unsuccessful_trials must be positive")

    rng = random.Random(seed)
    successful_keys = [
        f"stored-{index}-{rng.getrandbits(64):016x}"
        for index in range(item_count)
    ]
    unsuccessful_keys = [
        f"missing-{index}-{rng.getrandbits(64):016x}"
        for index in range(unsuccessful_trials)
    ]

    for index, key in enumerate(successful_keys):
        table.put(key, index)

    successful_probes = 0
    for key in successful_keys:
        probes, found = count_probes(table, key)
        if not found:
            raise RuntimeError(f"inserted key was not found: {key}")
        successful_probes += probes

    unsuccessful_probes = 0
    for key in unsuccessful_keys:
        probes, found = count_probes(table, key)
        if found:
            raise RuntimeError(f"generated unsuccessful key was found: {key}")
        unsuccessful_probes += probes

    actual_alpha = table.size / table.capacity

    return {
        "target_alpha": target_alpha,
        "actual_alpha": actual_alpha,
        "capacity": table.capacity,
        "item_count": table.size,
        "successful_queries": len(successful_keys),
        "unsuccessful_queries": len(unsuccessful_keys),
        "measured_success": successful_probes / len(successful_keys),
        "theoretical_success": 1 + actual_alpha / 2,
        "measured_unsuccessful": unsuccessful_probes
        / len(unsuccessful_keys),
        "theoretical_unsuccessful": actual_alpha,
        "seed": seed,
    }


def write_results_csv(
    results: Sequence[Mapping[str, int | float]],
    output_path: str | Path,
) -> None:
    """Write experiment measurements and theoretical values as UTF-8 CSV."""
    with Path(output_path).open("w", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=RESULT_FIELDS)
        writer.writeheader()
        writer.writerows(results)


def write_comparison_svg(
    results: Sequence[Mapping[str, int | float]],
    output_path: str | Path,
    seed: int = DEFAULT_SEED,
) -> None:
    """Write one SVG chart comparing measured and theoretical probe counts."""
    if not results:
        raise ValueError("results must contain at least one load factor")

    ordered_results = sorted(results, key=lambda result: result["actual_alpha"])
    series = (
        ("Measured success", "measured_success", "#1f77b4", ""),
        ("Theoretical success", "theoretical_success", "#1f77b4", "7 5"),
        ("Measured unsuccessful", "measured_unsuccessful", "#d62728", ""),
        (
            "Theoretical unsuccessful",
            "theoretical_unsuccessful",
            "#d62728",
            "7 5",
        ),
    )

    width = 1000
    height = 640
    left = 88
    top = 120
    plot_width = 630
    plot_height = 410
    right = left + plot_width
    bottom = top + plot_height

    actual_alphas = [float(result["actual_alpha"]) for result in ordered_results]
    values = [
        float(result[field])
        for result in ordered_results
        for _, field, _, _ in series
    ]
    x_max = max(max(actual_alphas) * 1.08, 1.0)
    y_max = max(max(values) * 1.15, 1.0)

    def x_position(alpha: float) -> float:
        return left + alpha / x_max * plot_width

    def y_position(value: float) -> float:
        return bottom - value / y_max * plot_height

    capacities = sorted({int(result["capacity"]) for result in ordered_results})
    capacity_text = ", ".join(str(value) for value in capacities)
    conditions = (
        f"Capacity M={capacity_text}; max_load=None; seed={seed}; "
        "cost unit: chain nodes visited"
    )
    theory = (
        "Theory: successful = 1 + alpha/2; "
        "unsuccessful = alpha (uniform hashing)"
    )

    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" '
            f'height="{height}" viewBox="0 0 {width} {height}">'
        ),
        "<title>Hash table probe counts by load factor</title>",
        f"<desc>{escape(conditions)}. {escape(theory)}.</desc>",
        f'<rect width="{width}" height="{height}" fill="white"/>',
        (
            f'<text x="{width / 2:g}" y="38" text-anchor="middle" '
            'font-family="sans-serif" font-size="22">'
            "Hash table probe counts by load factor</text>"
        ),
        (
            f'<text x="{left}" y="68" font-family="sans-serif" '
            f'font-size="13">{escape(conditions)}</text>'
        ),
        (
            f'<text x="{left}" y="91" font-family="sans-serif" '
            f'font-size="13">{escape(theory)}</text>'
        ),
    ]

    for tick in range(6):
        value = y_max * tick / 5
        y = y_position(value)
        lines.extend(
            (
                (
                    f'<line x1="{left}" y1="{y:.2f}" x2="{right}" '
                    f'y2="{y:.2f}" stroke="#dddddd"/>'
                ),
                (
                    f'<text x="{left - 12}" y="{y + 4:.2f}" '
                    'text-anchor="end" font-family="sans-serif" '
                    f'font-size="12">{value:.2g}</text>'
                ),
            )
        )

    x_ticks = sorted({0.0, *actual_alphas})
    for alpha in x_ticks:
        x = x_position(alpha)
        lines.extend(
            (
                (
                    f'<line x1="{x:.2f}" y1="{top}" x2="{x:.2f}" '
                    f'y2="{bottom}" stroke="#eeeeee"/>'
                ),
                (
                    f'<text x="{x:.2f}" y="{bottom + 22}" '
                    'text-anchor="middle" font-family="sans-serif" '
                    f'font-size="12">{alpha:.3g}</text>'
                ),
            )
        )

    lines.extend(
        (
            (
                f'<line x1="{left}" y1="{top}" x2="{left}" y2="{bottom}" '
                'stroke="#333333"/>'
            ),
            (
                f'<line x1="{left}" y1="{bottom}" x2="{right}" y2="{bottom}" '
                'stroke="#333333"/>'
            ),
            (
                f'<text x="{left + plot_width / 2:g}" y="{height - 28}" '
                'text-anchor="middle" font-family="sans-serif" '
                'font-size="14">Actual load factor (alpha)</text>'
            ),
            (
                f'<text x="24" y="{top + plot_height / 2:g}" '
                f'transform="rotate(-90 24 {top + plot_height / 2:g})" '
                'text-anchor="middle" font-family="sans-serif" '
                'font-size="14">Mean chain nodes visited</text>'
            ),
        )
    )

    for label, field, color, dash_array in series:
        points = " ".join(
            (
                f"{x_position(float(result['actual_alpha'])):.2f},"
                f"{y_position(float(result[field])):.2f}"
            )
            for result in ordered_results
        )
        dash = f' stroke-dasharray="{dash_array}"' if dash_array else ""
        lines.append(
            f'<polyline fill="none" stroke="{color}" stroke-width="2.5"'
            f'{dash} points="{points}"/>'
        )
        for result in ordered_results:
            x = x_position(float(result["actual_alpha"]))
            y = y_position(float(result[field]))
            lines.append(
                f'<circle cx="{x:.2f}" cy="{y:.2f}" r="4" fill="{color}"/>'
            )

    legend_x = 755
    legend_y = 150
    for index, (label, _, color, dash_array) in enumerate(series):
        y = legend_y + index * 30
        dash = f' stroke-dasharray="{dash_array}"' if dash_array else ""
        lines.extend(
            (
                (
                    f'<line x1="{legend_x}" y1="{y}" x2="{legend_x + 30}" '
                    f'y2="{y}" stroke="{color}" stroke-width="2.5"{dash}/>'
                ),
                (
                    f'<text x="{legend_x + 40}" y="{y + 4}" '
                    'font-family="sans-serif" font-size="13">'
                    f"{escape(label)}</text>"
                ),
            )
        )

    lines.append("</svg>")
    Path(output_path).write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    """Run all planned load factors and write the CSV and SVG results."""
    results = [
        run_experiment(target_alpha, seed=DEFAULT_SEED)
        for target_alpha in TARGET_LOAD_FACTORS
    ]
    output_directory = Path(__file__).resolve().parent
    write_results_csv(results, output_directory / "results.csv")
    write_comparison_svg(
        results, output_directory / "comparison.svg", seed=DEFAULT_SEED
    )

    for result in results:
        print(
            f"target alpha={result['target_alpha']}, "
            f"actual alpha={result['actual_alpha']:.6f}, "
            f"success={result['measured_success']:.4f} "
            f"(theory {result['theoretical_success']:.4f}), "
            f"unsuccessful={result['measured_unsuccessful']:.4f} "
            f"(theory {result['theoretical_unsuccessful']:.4f})"
        )
    print(f"Results written to {output_directory / 'results.csv'}")
    print(f"Comparison written to {output_directory / 'comparison.svg'}")


if __name__ == "__main__":
    main()
