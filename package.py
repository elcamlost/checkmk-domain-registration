#!/usr/bin/env python3

import io
import json
import shutil
import tarfile
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).parent

PKG_NAME = "domain_registration"
SRC_DIR = "domain-registration"
TITLE = "Domain registration monitoring"
AUTHOR = "Ilya Rassadin elcamlost at gmail dot com"
DESCRIPTION = (
    "Special agent that monitors DNS domain registration via RDAP: expiry/renewal, "
    "delegation and registry/EPP status. gTLDs and bootstrapped ccTLDs resolve "
    "automatically; .ru/.su/.рф (RIPN via cctld.ru) and .io/.me (Identity Digital) "
    "use built-in off-bootstrap endpoints, extensible per rule. One service per domain."
)
DOWNLOAD_URL = "https://github.com/elcamlost/checkmk-domain-registration"
PLUGIN_VERSION = "1.0.0"
CHECKMK_MIN_VERSION = "2.3.0p1"

# Subdirectories of SRC_DIR shipped inside cmk_addons_plugins/<PKG_NAME>/.
PLUGIN_DIRS = ("agent_based", "graphing", "rulesets", "server_side_calls", "checkman", "libexec")


def build_staging(source: Path, staging: Path) -> None:
    plugins_dir = staging / "cmk_addons_plugins" / PKG_NAME
    plugins_dir.mkdir(parents=True)
    for d in PLUGIN_DIRS:
        shutil.copytree(source / d, plugins_dir / d)
    # The special agent must stay executable inside the MKP tar.
    (plugins_dir / "libexec" / f"agent_{PKG_NAME}").chmod(0o755)


def make_category_tar(category_dir: Path) -> tuple[str, bytes]:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", dereference=True) as tar:
        for path in sorted(category_dir.rglob("*")):
            if path.is_file():
                tar.add(path, arcname=str(path.relative_to(category_dir)))
    return category_dir.name, buf.getvalue()


def collect_files(staging: Path) -> dict[str, list[str]]:
    files = {}
    for category_dir in sorted(p for p in staging.iterdir() if p.is_dir()):
        files[category_dir.name] = sorted(
            str(p.relative_to(category_dir)) for p in category_dir.rglob("*") if p.is_file()
        )
    return files


def build_info(files: dict[str, list[str]]) -> dict:
    return {
        "author": AUTHOR,
        "description": DESCRIPTION,
        "download_url": DOWNLOAD_URL,
        "files": files,
        "name": PKG_NAME,
        "num_files": sum(len(v) for v in files.values()),
        "title": TITLE,
        "version": PLUGIN_VERSION,
        "version.min_required": CHECKMK_MIN_VERSION,
        "version.packaged": CHECKMK_MIN_VERSION,
        "version.usable_until": None,
    }


def build_mkp(output: Path) -> None:
    source = REPO_ROOT / SRC_DIR
    for pyc in source.rglob("*.pyc"):
        pyc.unlink()

    with tempfile.TemporaryDirectory() as tmp:
        staging = Path(tmp)
        build_staging(source, staging)

        files = collect_files(staging)
        info = build_info(files)
        categories = [make_category_tar(d) for d in sorted(staging.iterdir()) if d.is_dir()]

        with tarfile.open(output, "w:gz") as mkp:
            for name, data in categories:
                ti = tarfile.TarInfo(name=f"{name}.tar")
                ti.size = len(data)
                mkp.addfile(ti, io.BytesIO(data))

            for filename, content in (
                ("info", repr(info).encode()),
                ("info.json", json.dumps(info).encode()),
            ):
                ti = tarfile.TarInfo(name=filename)
                ti.size = len(content)
                mkp.addfile(ti, io.BytesIO(content))


if __name__ == "__main__":
    output = REPO_ROOT / f"{PKG_NAME}.mkp"
    build_mkp(output)
    print(f"Built {output}")
