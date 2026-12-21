"""Read pilot objects via AssetRipper's local JSON endpoint; do not export a project."""

import argparse
from contextlib import closing, contextmanager
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import socket
import sqlite3
import subprocess
import time
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import build_opener, ProxyHandler


class Links(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.links = []
        self.href = None
        self.text = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.href = dict(attrs).get("href")
            self.text = []

    def handle_data(self, data):
        if self.href:
            self.text.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self.href:
            self.links.append((self.href, "".join(self.text).strip()))
            self.href = None


def read_objects(base, stage, index):
    opener = build_opener(ProxyHandler({}))

    def request(path, data=None, timeout=30):
        with opener.open(base + path, data=data, timeout=timeout) as response:
            return response.read().decode("utf-8")

    request("/")
    root = request("/LoadFolder", urlencode({"Path": str(stage)}).encode(), 240)
    with closing(sqlite3.connect(index.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        rows = db.execute("SELECT container, path_id FROM components WHERE field_status != 'untested' "
                          "ORDER BY container, path_id").fetchall()
    if not rows:
        raise ValueError("index contains no pilot records")
    wanted = {name.casefold(): name for name, _ in rows}
    collections = {}
    seen = set()
    pending = Links(root).links
    while pending and len(collections) != len(wanted):
        path, text = pending.pop()
        if path.startswith("/Collections/View?"):
            name = text.split(" (", 1)[0].strip().casefold()
            if name in wanted:
                collections[wanted[name]] = json.loads(parse_qs(urlsplit(path).query)["Path"][0])
        elif path.startswith("/Bundles/View?") and path not in seen:
            seen.add(path)
            pending.extend(Links(request(path)).links)
    if missing := set(wanted.values()) - collections.keys():
        raise ValueError(f"unavailable AssetRipper collections: {sorted(missing)}")
    records = {}
    for container, path_id in rows:
        query = urlencode({"Path": json.dumps({"C": collections[container], "D": path_id})})
        value = json.loads(request("/Assets/Json?" + query))
        if not isinstance(value, dict) or not isinstance(value.get("m_Structure"), dict):
            raise ValueError(f"missing AssetRipper MonoBehaviour structure: {container}:{path_id}")
        records.setdefault(container, {})[path_id] = value
    return records


@contextmanager
def assetripper_server(executable, out):
    if {name for _, name in socket.if_nameindex()} != {"lo"}:
        raise ValueError("run inside an isolated network namespace with only loopback")
    log_path = out / "probe.log"
    with log_path.open("w", encoding="utf-8") as log, subprocess.Popen(
        [str(executable.resolve(strict=True)), "--headless", "--port", "0",
         "--log-path", str(out / "AssetRipper.log")],
        cwd=out, env=dict(os.environ, HOME=str(out), XDG_CONFIG_HOME=str(out)),
        stdout=log, stderr=subprocess.STDOUT,
    ) as process:
        try:
            deadline = time.monotonic() + 50
            while process.poll() is None and time.monotonic() < deadline:
                match = re.search(r"http://127\.0\.0\.1:(\d+)", log_path.read_text(encoding="utf-8"))
                if match:
                    yield "http://127.0.0.1:" + match[1]
                    return
                time.sleep(0.25)
            else:
                raise RuntimeError(f"AssetRipper not ready; see {log_path} (exit {process.poll()})")
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--assetripper", type=Path, required=True, help="verified Linux executable")
    parser.add_argument("--stage", type=Path, required=True, help="verified Phase 1 data root")
    parser.add_argument("--index", type=Path, required=True, help="Phase 2 asset-index.sqlite")
    parser.add_argument("--out", type=Path, required=True, help="new, private scratch directory")
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(mode=0o700)
    with assetripper_server(args.assetripper, out) as base:
        records = read_objects(base, args.stage.resolve(), args.index)
    with (out / "oracle.json").open("x", encoding="utf-8") as file:
        json.dump(records, file)
    print(f"Read {sum(map(len, records.values()))} AssetRipper objects; private oracle: {out / 'oracle.json'}")


if __name__ == "__main__":
    main()
