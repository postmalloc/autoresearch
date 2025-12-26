# GDAL benchmark results

| Task | 3.9.0 | 3.8.5 | 3.7.3 |
| --- | --- | --- | --- |
| raster translate | 0.84s | 0.78s | 1.03s |
| raster warp | 2.58s | 2.49s | 2.86s |
| raster resample | 0.42s | 0.43s | 0.69s |
| raster stats | 0.20s | 0.21s | 0.22s |
| vector reproject | 0.90s | 0.89s | 1.19s |
| vector filter africa | 0.35s | 0.34s | 0.37s |
| vector to geojson | 8.84s | 7.59s | 7.77s |

## Notes
- Each timing measures the wall clock duration of the corresponding GDAL command executed via the configured runner (Docker image or local GDAL binaries).
- Outputs are written to the `artifacts/<version>/` folder for manual inspection (warps, translations, GeoPackages, stats logs, and additional vector exports) when the benchmarks are executed.

## System

- **Os**: Linux-6.12.13-x86_64-with-glibc2.39
- **Kernel**: Linux 6.12.13
- **Cpu**: Intel(R) Xeon(R) Platinum 8370C CPU @ 2.80GHz
- **Cores**: 3
- **Memory Gb**: 17.9 GB
- **Runner Mode**: local

## GDAL versions
- 3.9.0: GDAL 3.9.0, released 2024/05/07
- 3.8.5: GDAL 3.8.5, released 2024/04/02
- 3.7.3: GDAL 3.7.3, released 2023/10/30

## Charts
- Raster Translate: ![raster_translate](artifacts/charts/raster_translate.svg)
- Raster Warp: ![raster_warp](artifacts/charts/raster_warp.svg)
- Raster Resample: ![raster_resample](artifacts/charts/raster_resample.svg)
- Raster Stats: ![raster_stats](artifacts/charts/raster_stats.svg)
- Vector Reproject: ![vector_reproject](artifacts/charts/vector_reproject.svg)
- Vector Filter Africa: ![vector_filter_africa](artifacts/charts/vector_filter_africa.svg)
- Vector To Geojson: ![vector_to_geojson](artifacts/charts/vector_to_geojson.svg)