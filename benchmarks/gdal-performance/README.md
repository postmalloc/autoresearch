# GDAL performance benchmarking

This benchmark suite measures a handful of common GDAL CLI workflows across the latest three releases. It can run either inside Docker containers or directly against locally installed GDAL binaries.

## What gets measured

The suite performs the following tasks for every GDAL version you request:

1. **Raster translate (compression + upscale):** upscales the raster to ~8k x 8k and writes a LZW-compressed GeoTIFF via `gdal_translate`.
2. **Raster warp (large output):** warps the raster to Web Mercator (EPSG:3857) with bilinear resampling and ~8k x 8k output.
3. **Raster resample:** upsamples the raster by 16x (≈1600%) using cubic resampling via `gdal_translate`.
4. **Raster statistics:** computes image statistics via `gdalinfo -stats`.
5. **Vector reprojection:** reprojects global land polygons (simplified OSM dataset) into Web Mercator as a GeoPackage via `ogr2ogr`.
6. **Vector filter (Africa):** filters the land dataset for African polygons into a GeoPackage.
7. **Vector to GeoJSON:** exports the full land dataset to GeoJSON.

## Data sources

Data are downloaded to `data/` on demand:

- Raster seed: [`cea.tif`](https://download.osgeo.org/geotiff/samples/gdal_eg/cea.tif) (small sample GeoTIFF) that is upscaled during benchmarks to produce ~8k outputs.
- Vector: [Simplified land polygons](https://osmdata.openstreetmap.de/download/simplified-land-polygons-complete-3857.zip) (global OSM land mask, ~24 MB zipped).

Both assets are lightweight (under ~6 MB combined) and can be cached after the first run.

## Prerequisites

Choose one of the following execution options:

- **Docker mode (default):** Docker available locally with permission to pull images.
- **Local mode:** GDAL CLI binaries available on `PATH`, or installed in versioned environments (e.g., via `micromamba`) referenced by the `--local-bin-template` flag.

Shared requirements:

- Internet access (to fetch Docker images or install binary packages, plus the sample datasets).
- Python 3.9+.

## Quickstart (local binaries, no Docker)

1. Download datasets:
   ```bash
   python prepare_data.py
   ```
2. Install GDAL binaries for each version (example using micromamba; see below):
   ```bash
   curl -Ls https://micro.mamba.pm/api/micromamba/linux-64/latest -o /tmp/micromamba.tar.bz2
   mkdir -p /tmp/micromamba && tar -xjf /tmp/micromamba.tar.bz2 -C /tmp/micromamba --strip-components=1 bin/micromamba
   export MAMBA_ROOT_PREFIX=$(pwd)/.micromamba
   for v in 3.9.0 3.8.5 3.7.3; do
     /tmp/micromamba/micromamba create -y -p "$MAMBA_ROOT_PREFIX/envs/gdal-$v" gdal=$v python=3.11 -c conda-forge
   done
   ```
3. Run the benchmarks against those binaries (default versions shown):
   ```bash
   python run_benchmarks.py \
     --mode local \
     --local-bin-template "$(pwd)/.micromamba/envs/gdal-{version}/bin" \
     --report report.md \
     --chart-dir artifacts/charts
   ```
4. Inspect `results.json` and the generated `report.md`.

## Quickstart (Docker)

1. Download datasets:
   ```bash
   python prepare_data.py
   ```
2. Run the benchmarks (default versions: 3.9.0, 3.8.5, 3.7.3):
   ```bash
   python run_benchmarks.py --report report.md
   ```
3. Inspect `results.json` and the generated `report.md`.

## Customization

- Override the versions: `python run_benchmarks.py --versions 3.9.0 3.8.5 3.7.3`.
- Change the Docker image prefix (for alternative registries): `--image-prefix osgeo/gdal:alpine-small-` (default).
- Switch to local binaries: `--mode local --local-bin-template /path/to/gdal-{version}/bin` (the template expands `{version}` for each requested version). PROJ and GDAL data directories are injected automatically when the template is used.
- Skip report generation: omit `--report` and the script will only write JSON results.
- Re-render charts and reports from an existing JSON (no rerun): `python run_benchmarks.py --from-results sample_results.json --report report.md`.
- Output charts to a specific directory: `--chart-dir artifacts/charts`.

## Output files

- `results.json`: structured timings, success flags, system information, and GDAL version strings for every task and version (the file in this repository reflects the latest local run).
- `report.md` (optional): rendered Markdown summary from the JSON results (includes system configuration and GDAL versions).
- `artifacts/<version>/...`: per-version task outputs (e.g., warped rasters, GeoPackages, stats logs).
- `artifacts/charts`: generated SVG charts comparing elapsed time per task across versions.
- `sample_results.json`: synthetic example data useful for verifying report/chart generation without running Docker.

## Extending the suite

- Add or adjust tasks in `TASKS` inside `run_benchmarks.py`.
- Swap datasets by editing `DATA_SOURCES` in `prepare_data.py` and updating task inputs accordingly.
- Add new report sections in `render_report` inside `run_benchmarks.py`.
