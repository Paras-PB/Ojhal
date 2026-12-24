"""Pinned Zenodo downloads. Large objects are read only by explicitly bounded ranges."""

from datetime import datetime, timezone
import hashlib, io, json, sys, zipfile
from pathlib import Path
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import ROOT, read_json, write_json, PUBLIC

DATA = ROOT / "data/public_indian_benchmark"
RAW = DATA / "raw"
MAN = DATA / "dataset_manifest.json"
IDS = [18341896, 20398272, 21343860, 16946653, 17745348, 20398273]
LIMIT = 350_000_000
DEL_BYTES = 40_000_000


def now():
    return datetime.now(timezone.utc).isoformat()


def bounded(url, start, end, total):
    if (
        not 0 <= start < end <= total
        or end - start > LIMIT
        or not url.startswith("https://zenodo.org/")
    ):
        raise ValueError("Invalid size or URL")
    partial = (start, end) != (0, total)
    headers = {"Range": f"bytes={start}-{end - 1}"} if partial else {}
    with urlopen(Request(url, headers=headers), timeout=90) as response:
        if partial and (
            response.status != 206
            or response.headers.get("Content-Range") != f"bytes {start}-{end - 1}/{total}"
        ):
            raise ValueError(f"HTTP {response.status} range not honoured. Skipping {total} bytes")
        data = response.read(end - start + 1)
        if len(data) != end - start:
            raise ValueError(f"Received {len(data)} bytes. Expected {end - start}")
        return data


class RemoteZip(io.RawIOBase):
    """Read ZIP directory and selected workbooks without transferring video payloads."""

    def __init__(self, item):
        self.url = item["links"]["self"]
        self.size = item["size"]
        self.pos = self.used = 0

    def seek(self, n, whence=0):
        self.pos = [0, self.pos, self.size][whence] + n
        return self.pos

    def tell(self):
        return self.pos

    def seekable(self):
        return True

    def read(self, size=-1):
        end = self.size if size < 0 else min(self.pos + size, self.size)
        if end == self.pos:
            return b""
        self.used += end - self.pos
        if self.used > 40_000_000:
            raise ValueError("ZIP inspection budget exceeded")
        b = bounded(self.url, self.pos, end, self.size)
        self.pos = end
        return b


def fetch():
    RAW.mkdir(parents=True, exist_ok=True)
    state = read_json(MAN) if MAN.exists() else {"watermark": PUBLIC, "files": []}
    state.pop("records_checked", None)
    state.setdefault("sources", {})
    state.setdefault("issues", [])
    seen = set()

    def issue(key, error):
        print(key, error, flush=True)
        state["issues"].append(dict(time=now(), source=str(key), reason=str(error)))
        write_json(MAN, state)

    for rid in IDS:
        url = f"https://zenodo.org/api/records/{rid}"
        try:
            with urlopen(url, timeout=45) as resp:
                r = json.load(resp)
                state.setdefault("api", {})[str(rid)] = dict(
                    url=url, status=resp.status, resolved=r["doi"]
                )
            n = int(r["id"])
            if n in seen:
                continue
            seen.add(n)
            m = r["metadata"]
            common = dict(title=m["title"], doi=r["doi"], license=m["license"]["id"])
            if n == 18341896:
                state.update(common, creators=m["creators"])
            src = state["sources"].setdefault(str(n), {"files": []})
            src.update(
                common,
                creators=m["creators"],
                url=url,
                listed={i["key"]: i["size"] for i in r["files"]},
            )
            print(n, common, src["listed"], flush=True)
            if m["access_right"] != "open" or common["license"] != "cc-by-4.0":
                raise ValueError("Unverified access or licence")
            files = state["files"] if n == 18341896 else src["files"]

            def save(name, item, loader, kind):
                if Path(name).name != name:
                    raise ValueError(name)
                path = RAW / name
                old = next((v for v in files if v["filename"] == name), None)
                cached = old and path.is_file()
                buf = path.read_bytes() if cached else loader()
                sha = hashlib.sha256(buf).hexdigest()
                if old and sha != old["sha256"]:
                    raise ValueError(f"SHA-256 mismatch {name}")
                if kind == "full" and (
                    len(buf) != item["size"]
                    or "md5:" + hashlib.md5(buf, usedforsecurity=False).hexdigest()
                    != item["checksum"]
                ):
                    raise ValueError("Zenodo size or checksum mismatch")
                if not cached:
                    path.write_bytes(buf)
                entry = dict(
                    common,
                    filename=name,
                    file_size_mb=len(buf) / 1e6,
                    size_bytes=len(buf),
                    sha256=sha,
                    source_url=item["links"]["self"],
                    download_timestamp=old["download_timestamp"] if cached else now(),
                    scope=kind,
                    zenodo_checksum=item["checksum"],
                )
                if old:
                    files.remove(old)
                files.append(entry)
                files.sort(key=lambda x: x["filename"].lower())
                print("Verified", name, len(buf), flush=True)
                write_json(MAN, state)

            for item in r["files"]:
                name = item["key"]
                size = item["size"]
                try:
                    if n == 17745348 and name.endswith(".csv"):
                        src["skipped_full"] = (
                            f"{size} bytes exceeds both 200 MB and 350 MB. HTTP 206 prefix only."
                        )
                        save(
                            "del2_prefix.csv",
                            item,
                            lambda: bounded(item["links"]["self"], 0, DEL_BYTES, size),
                            f"bytes 0-{DEL_BYTES - 1} of {size}",
                        )
                    elif n == 20398273:
                        src["skipped_full"] = (
                            "Archives over 350 MB. Only ZIP directory and selected spreadsheet members requested."
                        )
                        reader = RemoteZip(item)
                        with zipfile.ZipFile(reader) as z:
                            src.setdefault("members", {})[name] = {
                                v.filename: v.file_size for v in z.infolist()
                            }
                            for v in z.infolist():
                                if v.filename.lower().endswith(".mp4"):
                                    print("Skipped video", v.filename, v.file_size, flush=True)
                                if v.filename.endswith(".xlsx") and v.file_size < 20_000_000:
                                    save(Path(v.filename).name, item, lambda: z.read(v), v.filename)
                    elif size > LIMIT:
                        issue(name, f"Skipped {size} bytes, limit {LIMIT}")
                    elif n != 17745348 or name.endswith(".txt"):
                        save(
                            name,
                            item,
                            lambda: bounded(item["links"]["self"], 0, size, size),
                            "full",
                        )
                except Exception as e:
                    issue(name, e)
        except Exception as e:
            issue(url, e)
        write_json(MAN, state)


if __name__ == "__main__":
    fetch()
