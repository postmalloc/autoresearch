"""Execute GDAL CLI benchmarks across multiple versions and summarize results.

Supports two modes:
- Docker (default): pulls `osgeo/gdal:alpine-small-<version>` images and mounts the local data and artifacts.
- Local: runs the host GDAL binaries found on PATH or at a version-specific bin directory template.
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import subprocess
import time
from dataclasses import dataclass
from typing import Iterable
import platform
import re

ROOT = pathlib.Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
ARTIFACTS_DIR = ROOT / "artifacts"
RESULTS_PATH = ROOT / "results.json"

DEFAULT_VERSIONS = ["3.9.0", "3.8.5", "3.7.3"]
DEFAULT_IMAGE_PREFIX = "osgeo/gdal:alpine-small-"
DEFAULT_CHART_DIR = ARTIFACTS_DIR / "charts"
DEFAULT_LOCAL_BIN_TEMPLATE = str((ROOT / ".venv-{version}" / "bin").resolve())
MODE_CHOICES = ("docker", "local")

TASKS = {
    "raster_translate": [
        "gdal_translate",
        "{data}/cea.tif",
        "{outputs}/cea_large_lzw.tif",
        "-outsize",
        "8192",
        "8192",
        "-co",
        "COMPRESS=LZW",
    ],
    "raster_warp": [
        "gdalwarp",
        "-t_srs",
        "EPSG:3857",
        "-r",
        "bilinear",
        "{data}/cea.tif",
        "-ts",
        "8192",
        "8192",
        "{outputs}/cea_warped.tif",
    ],
    "raster_resample": [
        "gdal_translate",
        "-r",
        "cubic",
        "-outsize",
        "1600%",
        "1600%",
        "{data}/cea.tif",
        "{outputs}/cea_resampled.tif",
    ],
    "raster_stats": [
        "gdalinfo",
        "-stats",
        "{data}/cea.tif",
    ],
    "vector_reproject": [
        "ogr2ogr",
        "-t_srs",
        "EPSG:3857",
        "{outputs}/countries.gpkg",
        "{data}/land/simplified-land-polygons-complete-3857/simplified_land_polygons.shp",
    ],
    "vector_filter_africa": [
        "ogr2ogr",
        "{outputs}/countries_africa.gpkg",
        "{data}/land/simplified-land-polygons-complete-3857/simplified_land_polygons.shp",
        "-spat",
        "-2500000",
        "-4500000",
        "5000000",
        "5000000",
    ],
    "vector_to_geojson": [
        "ogr2ogr",
        "{outputs}/countries.geojson",
        "{data}/land/simplified-land-polygons-complete-3857/simplified_land_polygons.shp",
    ],
}


@dataclass
class TaskResult:
    name: str
    success: bool
    elapsed_s: float
    return_code: int
    stdout: str
    stderr: str

    @classmethod
    def from_serialized(cls, name: str, payload: dict[str, object]) -> "TaskResult":
        return cls(
            name=name,
            success=bool(payload.get("success", False)),
            elapsed_s=float(payload.get("elapsed_s", 0.0)),
            return_code=int(payload.get("return_code", -1)),
            stdout=str(payload.get("stdout", "")),
            stderr=str(payload.get("stderr", "")),
        )


def build_docker_command(image: str, workdir: pathlib.Path, task_args: Iterable[str]) -> list[str]:
    return [
        "docker",
        "run",
        "--rm",
        "-v",
        f"{DATA_DIR}:/data:ro",
        "-v",
        f"{workdir}:/outputs",
        image,
        *task_args,
    ]


def run_single_task(command: list[str], env: dict[str, str] | None = None) -> TaskResult:
    start = time.perf_counter()
    proc = subprocess.run(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
    )
    elapsed = time.perf_counter() - start
    return TaskResult(
        name=" ".join(command[0:2]),
        success=proc.returncode == 0,
        elapsed_s=elapsed,
        return_code=proc.returncode,
        stdout=proc.stdout.strip(),
        stderr=proc.stderr.strip(),
    )


def resolve_task_args(task_args: Iterable[str], data_dir: pathlib.Path | str, outputs_dir: pathlib.Path | str) -> list[str]:
    return [arg.format(data=data_dir, outputs=outputs_dir) for arg in task_args]


def read_first_match(path: pathlib.Path, pattern: str) -> str:
    if not path.exists():
        return ""
    regex = re.compile(pattern)
    for line in path.read_text().splitlines():
        match = regex.search(line)
        if match:
            return match.group(1).strip()
    return ""


def format_bytes_gb(kb: int | None) -> str:
    if kb is None:
        return ""
    return f"{kb/1024/1024:.1f} GB"


def collect_system_info(runner_mode: str) -> dict[str, str]:
    uname = platform.uname()
    cpu_model = read_first_match(pathlib.Path("/proc/cpuinfo"), r"model name\s*:\s*(.+)")
    mem_total_kb = read_first_match(pathlib.Path("/proc/meminfo"), r"MemTotal:\s*(\d+)")
    mem_gb = format_bytes_gb(int(mem_total_kb)) if mem_total_kb else ""
    return {
        "os": platform.platform(),
        "kernel": f"{uname.system} {uname.release}",
        "cpu": cpu_model,
        "cores": str(os.cpu_count() or ""),
        "memory_gb": mem_gb,
        "runner_mode": runner_mode,
    }


def detect_gdal_version(bin_dir: pathlib.Path | None, mode: str) -> str:
    env = None
    cmd = ["gdalinfo", "--version"]
    if mode == "local" and bin_dir:
        env = os.environ.copy()
        env["PATH"] = f"{bin_dir}:{env.get('PATH', '')}"
        env.setdefault("PROJ_DATA", str(bin_dir.parent / "share" / "proj"))
        env.setdefault("GDAL_DATA", str(bin_dir.parent / "share" / "gdal"))
    try:
        proc = subprocess.run(cmd, check=True, capture_output=True, text=True, env=env)
        return proc.stdout.strip()
    except Exception:
        return ""


def benchmark_version(
    version: str,
    mode: str,
    image_prefix: str,
    gdal_bin_dir: pathlib.Path | None,
) -> dict[str, TaskResult]:
    version_dir = ARTIFACTS_DIR / version
    version_dir.mkdir(parents=True, exist_ok=True)
    data_dir = "/data" if mode == "docker" else DATA_DIR
    outputs_dir = "/outputs" if mode == "docker" else version_dir

    results: dict[str, TaskResult] = {}
    for task_name, args in TASKS.items():
        resolved_args = resolve_task_args(args, data_dir=data_dir, outputs_dir=outputs_dir)
        env = None

        if mode == "docker":
            image = f"{image_prefix}{version}"
            cmd = build_docker_command(image=image, workdir=version_dir, task_args=resolved_args)
        else:
            cmd = resolved_args
            if gdal_bin_dir:
                env = os.environ.copy()
                env["PATH"] = f"{gdal_bin_dir}:{env.get('PATH', '')}"
                env.setdefault("PROJ_DATA", str(gdal_bin_dir.parent / "share" / "proj"))
                env.setdefault("GDAL_DATA", str(gdal_bin_dir.parent / "share" / "gdal"))

        result = run_single_task(cmd, env=env)
        results[task_name] = result
    return results


def render_report(results: dict[str, dict[str, TaskResult]], path: pathlib.Path) -> None:
    system_info = results.get("_meta", {}).get("system", {})
    version_info = results.get("_meta", {}).get("gdal_versions", {})
    versions = [v for v in results.keys() if v != "_meta"]

    def format_system_info() -> list[str]:
        if not system_info:
            return []
        lines = ["## System", ""]
        for key in ["os", "kernel", "cpu", "cores", "memory_gb", "runner_mode"]:
            if key in system_info:
                lines.append(f"- **{key.replace('_', ' ').title()}**: {system_info[key]}")
        return lines

    lines = [
        "# GDAL benchmark results",
        "",
        "| Task | "
        + " | ".join(versions)
        + " |",
        "| --- | " + " | ".join(["---"] * len(versions)) + " |",
    ]

    for task_name in TASKS.keys():
        row = [task_name.replace("_", " ")]
        for version in versions:
            task_result = results[version][task_name]
            if task_result.success:
                row.append(f"{task_result.elapsed_s:.2f}s")
            else:
                row.append(f"fail (rc={task_result.return_code})")
        lines.append("| " + " | ".join(row) + " |")

    lines.extend(
        [
            "",
            "## Notes",
            "- Each timing measures the wall clock duration of the corresponding GDAL command executed via the configured runner (Docker image or local GDAL binaries).",
            "- Outputs are written to the `artifacts/<version>/` folder for manual inspection (warps, translations, GeoPackages, stats logs, and additional vector exports) when the benchmarks are executed.",
        ]
    )

    lines.append("")
    lines.extend(format_system_info())

    if version_info:
        lines.extend(
            [
                "",
                "## GDAL versions",
            ]
            + [f"- {ver}: {version_info.get(ver, '')}" for ver in version_info]
        )

    path.write_text("\n".join(lines))


def write_svg_bar_chart(
    data: dict[str, float],
    title: str,
    output: pathlib.Path,
    width: int = 480,
    height: int = 320,
) -> None:
    """
    Render a simple horizontal SVG bar chart without external dependencies.
    Keys are category labels, values are numeric metrics (seconds).
    """
    if not data:
        return

    max_value = max(data.values()) or 1.0
    bar_height = 24
    bar_padding = 12
    left_margin = 140
    top_margin = 40
    chart_height = len(data) * (bar_height + bar_padding)
    svg_height = top_margin + chart_height + 40

    def bar_x(val: float) -> float:
        usable_width = width - left_margin - 40
        return left_margin + (val / max_value) * usable_width

    lines = [
        f'<svg width="{width}" height="{svg_height}" viewBox="0 0 {width} {svg_height}" '
        'xmlns="http://www.w3.org/2000/svg">',
        f'<style>text{{font-family:Arial, sans-serif; font-size:12px;}}</style>',
        f'<text x="16" y="24" font-size="16" font-weight="bold">{title}</text>',
        f'<line x1="{left_margin}" y1="{top_margin}" x2="{left_margin}" y2="{top_margin + chart_height}" stroke="#555" stroke-width="1"/>',
    ]

    for idx, (label, val) in enumerate(data.items()):
        y = top_margin + idx * (bar_height + bar_padding)
        x_end = bar_x(val)
        lines.append(
            f'<rect x="{left_margin}" y="{y}" width="{x_end - left_margin}" height="{bar_height}" fill="#4c78a8" rx="3" ry="3"/>'
        )
        lines.append(
            f'<text x="{left_margin - 8}" y="{y + bar_height/2 + 4}" text-anchor="end">{label}</text>'
        )
        lines.append(
            f'<text x="{x_end + 6}" y="{y + bar_height/2 + 4}" fill="#333">{val:.2f}s</text>'
        )

    lines.append(
        f'<text x="{left_margin}" y="{top_margin + chart_height + 24}" fill="#666">Max: {max_value:.2f}s</text>'
    )
    lines.append("</svg>")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(lines))


def generate_charts(results: dict[str, dict[str, TaskResult]], chart_dir: pathlib.Path) -> dict[str, pathlib.Path]:
    """
    Produce per-task SVG charts comparing elapsed time across versions.
    Returns a mapping of task name to chart path.
    """
    chart_dir.mkdir(parents=True, exist_ok=True)
    task_to_chart: dict[str, pathlib.Path] = {}
    for task_name in TASKS.keys():
        data: dict[str, float] = {}
        for version, tasks in results.items():
            if version == "_meta":
                continue
            if task_name in tasks and tasks[task_name].success:
                data[version] = tasks[task_name].elapsed_s
        if not data:
            continue
        chart_path = chart_dir / f"{task_name}.svg"
        write_svg_bar_chart(data, title=task_name.replace("_", " ").title(), output=chart_path)
        task_to_chart[task_name] = chart_path
    return task_to_chart


def serialize_results(results: dict[str, dict[str, TaskResult]]) -> dict:
    serialized: dict[str, dict[str, dict[str, object]]] = {}
    for version, tasks in results.items():
        if version == "_meta":
            serialized[version] = tasks  # type: ignore[assignment]
            continue
        serialized[version] = {}
        for name, task in tasks.items():
            serialized[version][name] = {
                "success": task.success,
                "elapsed_s": task.elapsed_s,
                "return_code": task.return_code,
                "stdout": task.stdout,
                "stderr": task.stderr,
            }
    return serialized


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run GDAL benchmarks across versions")
    parser.add_argument(
        "--versions",
        nargs="+",
        default=DEFAULT_VERSIONS,
        help="GDAL versions to benchmark (Docker tags appended to the image prefix)",
    )
    parser.add_argument(
        "--image-prefix",
        default=DEFAULT_IMAGE_PREFIX,
        help="Docker image prefix used to run GDAL commands",
    )
    parser.add_argument(
        "--report",
        type=pathlib.Path,
        default=None,
        help="Optional path to write a Markdown report",
    )
    parser.add_argument(
        "--from-results",
        type=pathlib.Path,
        default=None,
        help="Use an existing results.json instead of running benchmarks",
    )
    parser.add_argument(
        "--chart-dir",
        type=pathlib.Path,
        default=DEFAULT_CHART_DIR,
        help="Directory to write SVG charts summarizing timings",
    )
    parser.add_argument(
        "--mode",
        choices=MODE_CHOICES,
        default="docker",
        help="Execution mode: docker (default) or local",
    )
    parser.add_argument(
        "--local-bin-template",
        default=DEFAULT_LOCAL_BIN_TEMPLATE,
        help="Template for the bin directory containing GDAL CLIs when using local mode. {version} is replaced with the GDAL version.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    if args.from_results:
        payload = json.loads(args.from_results.read_text())
        all_results: dict[str, dict[str, TaskResult]] = {}
        for version, task_map in payload.items():
            if version == "_meta":
                all_results["_meta"] = task_map  # type: ignore[assignment]
                continue
            all_results[version] = {
                task_name: TaskResult.from_serialized(task_name, data)
                for task_name, data in task_map.items()
            }
    else:
        if not DATA_DIR.exists():
            raise SystemExit(
                "Data directory missing. Run `python prepare_data.py` before running benchmarks."
            )

        ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)

        all_results = {}
        version_strings: dict[str, str] = {}
        for version in args.versions:
            gdal_bin_dir = None
            if args.mode == "local" and args.local_bin_template:
                gdal_bin_dir = pathlib.Path(args.local_bin_template.format(version=version))
            version_strings[version] = detect_gdal_version(gdal_bin_dir, args.mode)
            all_results[version] = benchmark_version(
                version=version,
                mode=args.mode,
                image_prefix=args.image_prefix,
                gdal_bin_dir=gdal_bin_dir,
            )

        all_results["_meta"] = {
            "system": collect_system_info(args.mode),
            "gdal_versions": version_strings,
        }
        RESULTS_PATH.write_text(json.dumps(serialize_results(all_results), indent=2))

    chart_paths = generate_charts(all_results, args.chart_dir)

    if args.report:
        render_report(all_results, args.report)
        if chart_paths:
            report_lines = args.report.read_text().splitlines()
            report_lines.append("\n## Charts")
            for task_name, chart_path in chart_paths.items():
                rel_path = chart_path.resolve().relative_to(ROOT)
                report_lines.append(f"- {task_name.replace('_', ' ').title()}: ![{task_name}]({rel_path})")
            args.report.write_text("\n".join(report_lines))
        print(f"Report written to {args.report}")


if __name__ == "__main__":
    main()
