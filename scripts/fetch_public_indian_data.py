"""Inspect both pinned records, then verify and cache the first-priority Chennai files."""

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import ROOT, PUBLIC, write_json, read_json

DATA = ROOT / "data/public_indian_benchmark"
RECORDS = (18341896, 17745348)


def inspect_record(rid):
    with urlopen(f"https://zenodo.org/api/records/{rid}", timeout=45) as response:
        record = json.load(response)
        print(rid, response.status)
    meta = record["metadata"]
    print(meta["title"], meta["license"]["id"], meta["access_right"])
    for item in record["files"]:
        print(item["key"], item["size"])
    return record


def fetch():
    records = []
    for rid in RECORDS:
        try:
            records.append(inspect_record(rid))
        except (URLError, TimeoutError) as e:
            print(f"Record {rid}: {e}", file=sys.stderr)
    if not records or int(records[0]["id"]) != RECORDS[0]:
        raise SystemExit("Chennai source unavailable. No benchmark generated.")
    r = records[0]
    meta = r["metadata"]
    if meta["license"]["id"] != "cc-by-4.0" or meta["access_right"] != "open":
        raise SystemExit("Check source permissions")
    common = dict(title=meta["title"], doi=r["doi"], license=meta["license"]["id"])
    manifest = dict(
        common,
        watermark=PUBLIC,
        creators=meta["creators"],
        files=[],
        records_checked=[
            dict(
                doi=t["doi"],
                license=t["metadata"]["license"]["id"],
                files={f["key"]: f["size"] for f in t["files"]},
            )
            for t in records
        ],
    )
    raw = DATA / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    previous = DATA / "dataset_manifest.json"
    known = {i["filename"]: i for i in read_json(previous)["files"]} if previous.exists() else {}
    if sum(f["size"] for f in r["files"]) > 150_000_000:
        raise SystemExit("Record size changed, review files before downloading")
    for f in sorted(r["files"], key=lambda f: f["key"]):
        name = f["key"]
        if Path(name).name != name or not name.endswith((".xlsx", ".pdf")):
            raise ValueError("Unexpected filename")
        dest = raw / name
        url = f["links"]["self"]
        if not url.startswith("https://zenodo.org/"):
            raise ValueError("Unexpected file URL")
        if dest.exists():
            content = dest.read_bytes()
            stamp = known.get(name, {}).get(
                "download_timestamp",
                datetime.fromtimestamp(dest.stat().st_mtime, timezone.utc).isoformat(),
            )
        else:
            with urlopen(url, timeout=90) as response:
                content = response.read(f["size"] + 1)
            stamp = datetime.now(timezone.utc).isoformat()
        if (
            len(content) != f["size"]
            or "md5:" + hashlib.md5(content, usedforsecurity=False).hexdigest() != f["checksum"]
        ):
            raise ValueError(f"Size or provider checksum mismatch for {name}")
        sha = hashlib.sha256(content).hexdigest()
        if name in known and sha != known[name]["sha256"]:
            raise ValueError("SHA-256 differs from recorded copy")
        if not dest.exists():
            dest.write_bytes(content)
        manifest["files"].append(
            dict(
                common,
                filename=name,
                file_size_mb=len(content) / 1e6,
                size_bytes=len(content),
                sha256=sha,
                download_timestamp=stamp,
                source_url=url,
                zenodo_checksum=f["checksum"],
            )
        )
        print("Verified", name, sha)
    write_json(previous, manifest)


if __name__ == "__main__":
    try:
        fetch()
    except (HTTPError, URLError, TimeoutError) as e:
        raise SystemExit(f"Zenodo download failed: {e} {getattr(e, 'url', '')}")
