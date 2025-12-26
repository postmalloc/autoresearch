"""Download lightweight sample datasets used by the GDAL benchmarks.

The script fetches one raster and one vector dataset into the local
`data/` directory, skipping any files that already exist. Downloads use
urllib from the standard library to avoid extra dependencies.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import urllib.request
import zipfile

DATA_SOURCES = {
    "cea.tif": {
        "url": "https://download.osgeo.org/geotiff/samples/gdal_eg/cea.tif",
        "sha256": "26acb9b05d42c6ffc9b1b62a4bb9be7f3c208d9c5b5ec05e3b2a06e97230ead6",
    },
    "ne_10m_admin_0_countries.zip": {
        "url": "https://naturalearth.s3.amazonaws.com/10m_cultural/ne_10m_admin_0_countries.zip",
        "sha256": "ce1ac7036499a0edd641fbc093cd209a98f96a49d2eca8480aaacad35138a7f6",
    },
    "simplified_land_polygons.zip": {
        "url": "https://osmdata.openstreetmap.de/download/simplified-land-polygons-complete-3857.zip",
        "sha256": "f0542bed6aef7727f8fca5058fb5f63261d75294ae6f4c9771b7ab5817647ae8",
    },
}

ROOT = pathlib.Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"


def _hash_file(path: pathlib.Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download_file(target: pathlib.Path, url: str, expected_sha256: str) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target.with_suffix(target.suffix + ".tmp")

    with urllib.request.urlopen(url) as resp, tmp_path.open("wb") as out:
        out.write(resp.read())

    actual_sha = _hash_file(tmp_path)
    if actual_sha != expected_sha256:
        tmp_path.unlink(missing_ok=True)
        raise RuntimeError(
            f"Checksum mismatch for {target.name}: expected {expected_sha256}, got {actual_sha}"
        )

    tmp_path.rename(target)


def download_all() -> dict[str, dict[str, str]]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    manifest: dict[str, dict[str, str]] = {}

    for filename, meta in DATA_SOURCES.items():
        target = DATA_DIR / filename
        if target.exists():
            manifest[filename] = {
                "status": "cached",
                "path": str(target.relative_to(ROOT)),
            }
            continue

        download_file(target, meta["url"], meta["sha256"])
        manifest[filename] = {
            "status": "downloaded",
            "path": str(target.relative_to(ROOT)),
        }

    vector_zip = DATA_DIR / "ne_10m_admin_0_countries.zip"
    if vector_zip.exists():
        with zipfile.ZipFile(vector_zip) as zf:
            zf.extractall(DATA_DIR / "countries")
        manifest["ne_10m_admin_0_countries"] = {
            "status": "extracted",
            "path": str((DATA_DIR / "countries").relative_to(ROOT)),
        }

    land_zip = DATA_DIR / "simplified_land_polygons.zip"
    if land_zip.exists():
        with zipfile.ZipFile(land_zip) as zf:
            zf.extractall(DATA_DIR / "land")
        manifest["simplified_land_polygons"] = {
            "status": "extracted",
            "path": str((DATA_DIR / "land" / "simplified-land-polygons-complete-3857").relative_to(ROOT)),
        }

    return manifest


def main() -> None:
    manifest = download_all()
    summary_path = DATA_DIR / "manifest.json"
    summary_path.write_text(json.dumps(manifest, indent=2))
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
