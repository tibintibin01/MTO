"""Rebuild only Pillow's ImageMath extension in a new, private desktop build tree.

The original 13.0.0 version stays visible to the dependency auditors. This is
not a PyPI release, a general-purpose Python environment or a server updater.
"""

from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
import sysconfig
import tarfile
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
UPSTREAM = "f1d7ae17507a9131ee5f7599dd045a6ef4d40e08"
SOURCE_HASH = "cdcd1ba258178f7356d74170c9a81ba4eab6a5d55748bc402a5a2a6fe6be3510"
ORIGINAL_HASH = "ec159e5f604c49120db05879aecb50bf18e69a9ec71e1d765fb2315cfe5712a9"
FIX_HASH = "f0a2b2b6be3127f25d3e03abcbfc6d0fe91832d81a6ca02a19d71e7c19e00d2a"
RESULT_HASH = "d697d3af7939a965bd9d1d8778b4e5a65d9393cbaa9b74f8146e1f6a3de7d1dc"
TEST_HASH = "8290812cf8b36c3bd5dea0fb49f0768d475a9d24627d85e8c9c4dc591ef450d3"
ZIG_HASH = "554f5378228923ffd558eac35e21af020c73789d87afeabf4bfd16f2e6feed2c"
PYPI = "https://files.pythonhosted.org/packages/"
SDIST = (
    PYPI
    + "ce/a4/9cc30690a394a8305e8be4c9036aa16d0dfddadd09079860b582f562496d/pillow-13.0.0.tar.gz"
)
RAW = f"https://raw.githubusercontent.com/python-pillow/Pillow/{UPSTREAM}/"
WHEELS = {
    "win-amd64": (
        "7d/f6/6e2d96413e4c9dbec12ea584d9e646d602877d4cce3ea669099f959deac6/pillow-13.0.0-cp311-cp311-win_amd64.whl",
        "d7710eb676e9bb68965cb045be0d333b4c0d7f9dfbaa7fbf121385b1588683d3",
    ),
    "linux-x86_64": (
        "36/46/f509b74787f40ce0627501089d630b2c741b63b244c1f40b640b3b01e181/pillow-13.0.0-cp311-cp311-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl",
        "a625df9a2a5597fa5e5266e01aefc82604bb85d291e3547981e863560d75da6c",
    ),
}


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def artifact(url: str, expected: str, cache: Path, destination: Path) -> Path:
    """Only consume the bytes checked against the reviewed hash."""
    name = url.rsplit("/", 1)[-1]
    src = (cache / "verified-upstream" if url.startswith(RAW) else cache) / name
    if src.is_file():
        data = src.read_bytes()
    else:
        with urllib.request.urlopen(url, timeout=120) as response:
            data = response.read(100_000_001)
    require(digest(data) == expected, f"Unexpected input hash: {name}")
    path = destination / name
    with path.open("xb") as output:
        output.write(data)
    return path


def apply_change(base: bytes, upstream: bytes) -> bytes:
    require(digest(base) == ORIGINAL_HASH, "Unexpected base C file")
    require(digest(upstream) == FIX_HASH, "Unexpected upstream C file")
    # Only the divide/modulo hunk of PR 10641. The rest of main is not v13.0.0.
    lines = base.splitlines(keepends=True)
    lines[85:90] = upstream.splitlines(keepends=True)[85:92]
    result = b"".join(lines)
    require(digest(result) == RESULT_HASH, "Unexpected resulting C file")
    return result


def prepare_sources(cache: Path, root: Path) -> Path:
    archive = artifact(SDIST, SOURCE_HASH, cache, root)
    fixed = artifact(RAW + "src/_imagingmath.c", FIX_HASH, cache, root)
    artifact(RAW + "Tests/test_imagemath_lambda_eval.py", TEST_HASH, cache, root)
    src = root / "src"
    (src / "libImaging").mkdir(parents=True)
    with tarfile.open(archive, "r:gz") as tar:
        for header in tar.getmembers():
            path = Path(header.name)
            if (
                header.isfile()
                and path.parent.as_posix() == "pillow-13.0.0/src/libImaging"
                and path.suffix == ".h"
            ):
                (src / "libImaging" / path.name).write_bytes(
                    tar.extractfile(header).read()
                )
        original = tar.extractfile("pillow-13.0.0/src/_imagingmath.c").read()
    source = src / "_imagingmath.c"
    source.write_bytes(apply_change(original, fixed.read_bytes()))
    return source


def compile_native(source: Path, root: Path, cache: Path) -> Path:
    binary = root / ("_imagingmath" + sysconfig.get_config_var("EXT_SUFFIX"))
    flags = [
        "-shared",
        "-O2",
        "-DNDEBUG",
        "-I",
        sysconfig.get_path("include"),
        str(source),
        "-o",
        str(binary),
    ]
    env = os.environ.copy()
    if sys.platform == "win32":
        archive = artifact(
            "https://ziglang.org/download/0.14.1/zig-x86_64-windows-0.14.1.zip",
            ZIG_HASH,
            cache,
            root,
        )
        with zipfile.ZipFile(archive) as tool:
            tool.extractall(root)
        compiler = root / "zig-x86_64-windows-0.14.1" / "zig.exe"
        env["ZIG_LOCAL_CACHE_DIR"] = str(root / "local-cache")
        env["ZIG_GLOBAL_CACHE_DIR"] = str(root / "global-cache")
        command = [
            str(compiler),
            "cc",
            "-target",
            "x86_64-windows-gnu",
            *flags,
            str(Path(sys.base_prefix) / "libs/python311.lib"),
        ]
    else:
        command = ["/usr/bin/cc", "-fPIC", *flags, "-lm"]
    subprocess.run(command, check=True, env=env, cwd=root, timeout=600)
    require(binary.is_file() and binary.stat().st_size > 0, "Native build missing")
    return binary


def verify_lock(path: Path, wheel_hash: str) -> None:
    lines = path.read_text(encoding="utf-8").replace("\\\n", " ").splitlines()
    candidates = [line for line in lines if re.match(r"(?i)^pillow\b", line)]
    require(
        len(candidates) == 1 and candidates[0].split()[0] == "pillow==13.0.0",
        "Unexpected Pillow pin",
    )
    hashes = set(candidates[0].split()[1:])
    for expected in (SOURCE_HASH, wheel_hash):
        require(
            f"--hash=sha256:{expected}" in hashes,
            f"Required Pillow hash absent in {path.name}",
        )


def stage_package(wheel: Path, binary: Path, site: Path) -> None:
    """Substitute exactly one extension, retaining all licenses and the true base version."""
    target = "PIL/" + binary.name
    record = "pillow-13.0.0.dist-info/RECORD"
    site.mkdir()
    with zipfile.ZipFile(wheel) as archive:
        entries = archive.namelist()
        native = [
            name
            for name in entries
            if name.startswith("PIL/_imagingmath.") and not name.endswith(".pyi")
        ]
        require(
            native == [target] and entries.count(record) == 1,
            "Unexpected Pillow wheel layout",
        )
        for entry in entries:
            if entry != target:
                archive.extract(entry, site)
    shutil.copyfile(binary, site / target)
    with (site / record).open(newline="", encoding="utf-8") as stream:
        rows = list(csv.reader(stream))
    matches = [row for row in rows if row[0] == target]
    require(len(matches) == 1, "Incorrect module count in RECORD")
    content = binary.read_bytes()
    value = (
        base64.urlsafe_b64encode(hashlib.sha256(content).digest()).decode().rstrip("=")
    )
    matches[0][1:] = ["sha256=" + value, str(len(content))]
    with (site / record).open("w", newline="", encoding="utf-8") as stream:
        csv.writer(stream).writerows(rows)


def verify_runtime(site: Path, binary: Path, test: Path) -> int:
    """Use a dedicated interpreter. No inherited PYTHONPATH or pytest plugins."""
    require(
        sys.flags.isolated
        and not any(name.split(".")[0] == "PIL" for name in sys.modules),
        "Need an isolated interpreter",
    )
    sys.path.insert(0, str(site))
    import PIL
    from PIL import _imagingmath

    require(
        PIL.__version__ == "13.0.0"
        and Path(PIL.__file__).resolve() == site / "PIL/__init__.py",
        "Pillow imported outside the private build",
    )
    loaded = Path(_imagingmath.__file__).resolve()
    require(
        loaded == site / "PIL" / binary.name
        and loaded.read_bytes() == binary.read_bytes(),
        "Unexpected native module",
    )
    require(digest(test.read_bytes()) == TEST_HASH, "Unexpected regression test file")
    os.environ["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    os.environ.pop("PYTEST_ADDOPTS", None)
    os.environ.pop("PYTEST_PLUGINS", None)
    import pytest

    passed = set()

    class Results:
        def pytest_runtest_logreport(self, report):
            if (
                report.when == "call"
                and report.passed
                and not hasattr(report, "wasxfail")
            ):
                passed.add(report.nodeid.split("::")[-1])

    result = pytest.main(
        ["--noconftest", "-q", "-p", "no:cacheprovider", str(test)], plugins=[Results()]
    )
    require(
        result == 0 and len(passed) == 26 and "test_binary_int32_min" in passed,
        "Incomplete Pillow regression suite",
    )
    return len(passed)


def build(root: Path, cache: Path) -> None:
    platform = sysconfig.get_platform()
    require(
        sys.flags.isolated
        and sys.implementation.name == "cpython"
        and sys.version_info[:2] == (3, 11)
        and platform in WHEELS,
        "Use isolated CPython 3.11 x64",
    )
    wheel_name, wheel_hash = WHEELS[platform]
    for filename in ("requirements.lock", "dev-requirements.lock"):
        verify_lock(ROOT / filename, wheel_hash)
    root.mkdir(parents=True, exist_ok=False)
    wheel = artifact(PYPI + wheel_name, wheel_hash, cache, root)
    source = prepare_sources(cache, root)
    print(
        "Verified locked inputs and patched C source; compiling native module...",
        flush=True,
    )
    binary = compile_native(source, root, cache)
    site = root / "site"
    stage_package(wheel, binary, site)
    count = verify_runtime(site, binary, root / "test_imagemath_lambda_eval.py")
    proof = {
        "scope": "desktop build only",
        "base": "Pillow 13.0.0",
        "advisory": "CVE-2026-137940",
        "commit": UPSTREAM,
        "platform": platform,
        "python": sys.version.split()[0],
        "source_sha256": SOURCE_HASH,
        "wheel_sha256": wheel_hash,
        "original_c_sha256": ORIGINAL_HASH,
        "upstream_c_sha256": FIX_HASH,
        "patched_c_sha256": RESULT_HASH,
        "test_sha256": TEST_HASH,
        "zig_archive_sha256": ZIG_HASH if sys.platform == "win32" else None,
        "extension_sha256": digest(binary.read_bytes()),
        "upstream_tests_passed": count,
    }
    with (root / "backport.json").open("x", encoding="utf-8") as output:
        json.dump(proof, output, indent=2, sort_keys=True)
    print(
        "Verified Pillow desktop backport. Base version unchanged; not a release authorization."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--cache", type=Path, default=Path("pillow-inputs"))
    args = parser.parse_args()
    build(args.output.resolve(), args.cache.resolve())
