"""Install the built package into an empty place and make sure that it works, and that it brings nothing but `behest_gate`.

python -m build --wheel && python scripts/check_wheel.py [--tag v4.0.0] [--parts FILE]

--parts writes a list of everything that is installed with it (CycloneDX, a common form of an SBOM).
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
import venv
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    options = argparse.ArgumentParser()
    options.add_argument("--tag")
    options.add_argument("--parts")
    chosen = options.parse_args()
    [wheel] = (ROOT / "dist").glob("*.whl")
    version = wheel.name.split("-")[1]
    said = re.search(r'__version__ = "([^"]+)"', (ROOT / "behest_gate" / "__init__.py").read_text("utf-8"))
    if said is None or said[1] != version or (chosen.tag and chosen.tag != f"v{version}"):
        print(f"the versions differ: wheel {version}, code {said and said[1]}, tag {chosen.tag}")
        return 1
    top = {name.split("/")[0] for name in zipfile.ZipFile(wheel).namelist()}
    if top != {"behest_gate", f"behest_gate-{version}.dist-info"}:
        print(f"the package installs more than one folder: {sorted(top)}")
        return 1
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as place:
        venv.create(place, with_pip=True)
        python = str(Path(place) / ("Scripts" if sys.platform == "win32" else "bin") / "python")
        subprocess.run([python, "-m", "pip", "install", "-q", str(wheel)], check=True)
        for command in (["demo", "2"], ["preview", "Refund 20 dollars on order ORD-1001."]):
            done = subprocess.run([python, "-m", "behest_gate", *command], cwd=place, capture_output=True, text=True, encoding="utf-8")
            if done.returncode or "refund" not in done.stdout:
                print(f"{command} failed:\n{done.stdout}{done.stderr}")
                return 1
        ask = "import json; from importlib.metadata import distributions as d; print(json.dumps([{'name': x.name, 'version': x.version} for x in d()]))"
        parts = json.loads(subprocess.run([python, "-c", ask], cwd=place, capture_output=True, text=True, check=True).stdout)
    parts = sorted((p for p in parts if p["name"] != "pip"), key=lambda p: p["name"].lower())
    if chosen.parts:
        components = [{"type": "library", "name": m["name"], "version": m["version"], "purl": f"pkg:pypi/{m['name'].lower().replace('_', '-')}@{m['version']}"} for m in parts]
        Path(chosen.parts).write_text(json.dumps({"bomFormat": "CycloneDX", "specVersion": "1.5", "version": 1, "components": components}, indent=1) + "\n", encoding="utf-8")
    print(f"behest-gate {version} works on its own, with {len(parts) - 1} other packages")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
