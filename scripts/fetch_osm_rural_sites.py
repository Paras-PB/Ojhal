"""Single bounded Overpass query with a fallback mirror. Pin the response locally."""

from datetime import datetime, timezone
import hashlib, json, sys
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import read_json, write_json
from src.datasets import RAW, MAN, OSM

QUERY = """[out:json][timeout:60];
node[highway=bus_stop](10.72,78.07,11.35,78.57)->.stops;
way(around.stops:42)[highway~"^(primary|secondary|trunk)$"][lanes=2][oneway!~"^(yes|1)$"]->.ways;
node.stops(around.ways:42)->.s;
(.s; .ways; way(around.s:155)[highway~"^(tertiary|unclassified|residential|living_street|service|primary|secondary|trunk)$"];node(around.s:155)[highway=crossing];node(around.s:1900)[place~"^(village|hamlet|town|city)$"];);
out body geom;"""


def fetch(refresh=False):
    RAW.mkdir(parents=True, exist_ok=True)
    manifest = read_json(MAN) if MAN.exists() else {"sources": {}, "files": []}
    path = RAW / "osm.json"
    hosts = ["overpass-api.de", "overpass.kumi.systems"]
    for host in hosts:
        url = f"https://{host}/api/interpreter?data=" + quote(QUERY)
        try:
            if path.exists() and not refresh:
                b = path.read_bytes()
                if "osm" in manifest["sources"]:
                    old = manifest["sources"]["osm"]["files"][0]
                    if hashlib.sha256(b).hexdigest() != old["sha256"]:
                        raise ValueError("Cached map differs from pinned hash")
                    return
            else:
                with urlopen(
                    Request(url, headers={"User-Agent": "Ojhal/2.0 (github.com/Paras-PB/Ojhal)"}),
                    timeout=85,
                ) as resp:
                    b = resp.read(5_000_001)
                    if len(b) > 5_000_000:
                        raise ValueError("Map exceeds 5 MB")
            r = json.loads(b)
            if not r.get("elements") or r.get("remark"):
                raise ValueError(r.get("remark", "Empty response"))
            path.write_bytes(b)
            common = dict(
                doi=None,
                url=url,
                title="Tamil Nadu village bus stops and junctions",
                license="ODbL 1.0",
                attribution="© OpenStreetMap contributors",
                stamp=OSM,
            )
            item = dict(
                common,
                filename="osm.json",
                sha256=hashlib.sha256(b).hexdigest(),
                size_bytes=len(b),
                source_url=url,
                download_timestamp=datetime.fromtimestamp(
                    path.stat().st_mtime, timezone.utc
                ).isoformat(),
            )
            manifest["sources"]["osm"] = dict(
                common, files=[item], http_status=200, map_time=r["osm3s"]["timestamp_osm_base"]
            )
            print(host, len(r["elements"]), len(b))
            break
        except Exception as e:
            manifest.setdefault("issues", []).append(
                dict(source=url, reason=str(e), time=datetime.now(timezone.utc).isoformat())
            )
            print(host, e)
    write_json(MAN, manifest)


if __name__ == "__main__":
    fetch("--refresh" in sys.argv)
