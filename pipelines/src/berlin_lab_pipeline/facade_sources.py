"""Small, attribution-aware reference photo inventory (not a reconstruction).

Commons coordinates may describe a subject, not a camera. A successful download
is not evidence that the depicted facade covers the target or fits its geometry.
Never publish the images or derived textures without reviewing their licenses.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import urllib.parse
import urllib.request
from pathlib import Path

COMMONS = "https://commons.wikimedia.org/w/api.php"
PANORAMAX = "https://api.panoramax.xyz/api/search"
USER_AGENT = "BerlinLabResearch/0.1 (https://github.com/separac/berlin-lab)"
MAX_IMAGE_BYTES = 2 * 1024**2
FREE_FLOOR = 20 * 1024**3


def read_url(url: str, cap: int, content_type: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as resp:
        if not resp.headers.get_content_type().startswith(content_type):
            raise ValueError(f"Unexpected content type: {resp.headers.get_content_type()}")
        if int(resp.headers.get("Content-Length", 0)) > cap:
            raise ValueError("Response exceeds byte cap")
        data = resp.read(cap + 1)
        if len(data) > cap:
            raise ValueError("Response exceeds byte cap")
        return data


def query(url: str, **params):
    full = url + "?" + urllib.parse.urlencode(params)
    return json.loads(read_url(full, 4 * 1024**2, "application/json"))


def in_bbox(coords, bbox):
    west, south, east, north = bbox
    lon, lat = coords[:2]
    return west <= lon <= east and south <= lat <= north


def photo_record(page, geotag):
    info = page["imageinfo"][0]
    meta = info.get("extmetadata", {})

    def val(key):
        return meta.get(key, {}).get("value")

    return {
        "source": "wikimedia_commons",
        "page_id": page["pageid"],
        "title": page["title"],
        "source_page": info["descriptionurl"],
        "original_url": info["url"],
        "preview_url": info.get("thumburl"),
        "original_width": info["width"],
        "original_height": info["height"],
        "license": val("LicenseShortName"),
        "license_url": val("LicenseUrl"),
        "creator_html": val("Artist"),
        "credit_html": val("Credit"),
        "photo_date": val("DateTimeOriginal"),
        "geotag": geotag,
        "geotag_is_camera_pose": False,
        "review_status": "unreviewed",
    }


def download_preview(record, out):
    if not record["preview_url"] or not record["license"] or not record["creator_html"]:
        raise ValueError("Missing preview or attribution metadata")
    if shutil.disk_usage(out).free < FREE_FLOOR + MAX_IMAGE_BYTES:
        raise ValueError("Free space below 20 GiB floor")
    data = read_url(record["preview_url"], MAX_IMAGE_BYTES, "image/")
    # Only JPEG previews: do not infer format from URL or title.
    if not data.startswith(b"\xff\xd8\xff"):
        raise ValueError("Not a JPEG preview")
    path = out / f'commons-{record["page_id"]}.jpg'
    path.write_bytes(data)
    digest = hashlib.sha256(data).hexdigest()
    record.update(preview_file=path.name, preview_bytes=len(data), sha256=digest)


def inventory(bbox, page_ids, out):
    west, south, east, north = bbox
    if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
        raise ValueError("Invalid west/south/east/north bounding box")
    if len(page_ids) > 20:
        raise ValueError("Select at most 20 Commons previews per run")
    out.mkdir(parents=True, exist_ok=True)
    geo = query(COMMONS, action="query", format="json", list="geosearch",
                gscoord=f"{(south+north)/2}|{(west+east)/2}",
                gsradius=400, gsnamespace=6, gslimit=100)
    tags = {p["pageid"]: p for p in geo["query"]["geosearch"]}
    # Search bbox includes roads around the block but does not imply visibility.
    px = query(PANORAMAX, bbox=",".join(map(str, bbox)), limit=100)
    panoramax = []
    for item in px.get("features", []):
        coords = item["geometry"]["coordinates"]
        if not in_bbox(coords, bbox):
            continue
        panoramax.append({
            "id": item["id"], "coordinates": coords,
            "properties": item.get("properties", {}),
            "license_links": [k["href"] for k in item.get("links", []) if k["rel"] == "license"],
        })
    records = []
    if page_ids:
        info = query(COMMONS, action="query", format="json",
                     pageids="|".join(map(str, page_ids)), prop="imageinfo",
                     iiprop="url|size|extmetadata", iiurlwidth=1280)
        for page in info.get("query", {}).get("pages", {}).values():
            if not page.get("imageinfo"):
                continue
            record = photo_record(page, tags.get(page["pageid"]))
            try:
                download_preview(record, out)
            except (OSError, ValueError) as exc:
                record["preview_error"] = str(exc)
            records.append(record)
    result = {
        "schema": "berlin-lab/facade-source-inventory@1",
        "bbox": bbox, "commons_search_count": len(tags),
        "commons_search_capped_at_100": len(tags) == 100,
        "commons_candidates": list(tags.values()),
        "commons_selected_previews": records,
        "panoramax_in_bbox": panoramax,
        "panoramax_has_next_page": any(k["rel"] == "next" for k in px.get("links", [])),
        "warning": "Candidate locations are not facade coverage or registered camera poses.",
    }
    text = json.dumps(result, indent=2, ensure_ascii=False)
    (out / "inventory.json").write_text(text)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bbox", nargs=4, type=float, required=True,
                        metavar=("WEST", "SOUTH", "EAST", "NORTH"))
    parser.add_argument("--commons-id", nargs="*", type=int, default=[])
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = inventory(args.bbox, args.commons_id, args.out)
    previews = sum("preview_file" in r for r in result["commons_selected_previews"])
    print(f'Commons: {result["commons_search_count"]} geotags, {previews} downloaded previews; '
          f'Panoramax: {len(result["panoramax_in_bbox"])} locations in bbox')


if __name__ == "__main__":
    main()
