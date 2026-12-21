"""Export to a new private Unity project with the pinned AssetRipper CLI server."""

import argparse
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import build_opener, HTTPRedirectHandler, ProxyHandler

from probe_assetripper import assetripper_server


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def project_root(output):
    roots = [path.parent.parent for path in output.glob("**/ProjectSettings/ProjectVersion.txt")
             if (path.parent.parent / "Assets").is_dir()]
    if len(roots) != 1:
        raise RuntimeError(f"expected exactly one Unity project under {output}, got {len(roots)}")
    return roots[0]


def run_export(executable, stage, run):
    stage = stage.resolve(strict=True)
    if not (stage / "assets/bin/Data/mainData").is_file():
        raise ValueError("stage must be the verified Phase 1 data root")
    run = run.resolve()
    run.mkdir(mode=0o700)
    output = run / "raw"
    opener = build_opener(ProxyHandler({}), NoRedirect())

    def post(base, route, fields, timeout):
        try:
            response = opener.open(base + route, urlencode(fields).encode(), timeout=timeout)
        except HTTPError as error:
            with error:
                if error.code == 302 and error.headers.get("Location") == "/":
                    return
                raise
        else:
            with response:
                raise RuntimeError(f"{route} returned {response.status}, expected a redirect to /")

    with assetripper_server(executable, run) as base:
        with opener.open(base + "/", timeout=15):
            pass
        post(base, "/LoadFolder", {"Path": str(stage)}, 1800)
        post(base, "/Export/UnityProject", {"Path": str(output), "CreateSubfolder": "false"}, 3600)
    return project_root(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--assetripper", type=Path, required=True, help="verified Linux executable")
    parser.add_argument("--stage", type=Path, required=True, help="verified Phase 1 data root")
    parser.add_argument("--out", type=Path, required=True, help="new private directory for one export")
    args = parser.parse_args()
    print(f"Exported Unity project: {run_export(args.assetripper, args.stage, args.out)}")


if __name__ == "__main__":
    main()
