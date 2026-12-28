"""Fail-closed v2.1.35 desktop gate. No server activation or audit exemptions."""

from __future__ import annotations

import argparse
import ast
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))

from scripts import build_release_metadata as metadata
from scripts import pillow_backport as backport
from scripts.pillow_backport import require

LOCKS = {
    "requirements.lock": "8ecece72554f1bf83c7b0eaba3e8278e328b9d6c7c5f06584bba6c6d9e17a984",
    "dev-requirements.lock": "f440add7b03786291a0fe01d1e7e48438b1bf6fecfbe217945e7b72ecbdfd4dc",
}
CVE = "CVE-2026-137940"


def locked_packages(path: Path) -> dict[str, str]:
    text = path.read_text(encoding="utf-8")
    require(
        backport.digest(text.encode()) == LOCKS[path.name], f"Unreviewed {path.name}"
    )
    result = {}
    for line in text.splitlines():
        if not line or line.startswith(("#", " ")):
            continue
        req = Requirement(line.rstrip(" \\"))
        if not req.marker or req.marker.evaluate():
            name = canonicalize_name(req.name)
            require(name not in result, "Duplicate locked package")
            result[name] = next(iter(req.specifier)).version
    require(result.get("pillow") == "13.0.0", "Unexpected base version")
    return result


def review_scan(expected: dict[str, str], code: int, report: dict) -> None:
    require(
        code == 1 and report.get("fixes") == [],
        "Expected the reviewed advisory and no fixes",
    )
    actual = {}
    findings = []
    for item in report["dependencies"]:
        name = canonicalize_name(item["name"])
        require(
            name not in actual and "skip_reason" not in item,
            "Skipped or duplicate result",
        )
        actual[name] = item["version"]
        require(isinstance(item["vulns"], list), "Missing vulnerability list")
        for finding in item["vulns"]:
            print(
                "Raw pip-audit finding:", json.dumps(item, sort_keys=True), flush=True
            )
            findings.append(
                (
                    name,
                    item["version"],
                    finding["id"],
                    finding.get("aliases"),
                    finding.get("fix_versions"),
                )
            )
    require(actual == expected, "Scan did not cover the complete locked environment")
    require(
        findings == [("pillow", "13.0.0", CVE, ["GHSA-rr9w-vmjp-9cg9"], [])],
        "Unapproved advisory or fixed version available",
    )


def scan(path: Path, evidence: Path) -> None:
    expected = locked_packages(path)
    print(f"Auditing {path.name} ({len(expected)} locked packages)", flush=True)
    result = subprocess.run(
        [
            sys.executable,
            "-I",
            "-B",
            "-m",
            "pip_audit",
            "-r",
            str(path),
            "--require-hashes",
            "--strict",
            "--progress-spinner",
            "off",
            "--format",
            "json",
            "--desc",
            "off",
            "--aliases",
            "on",
        ],
        cwd=ROOT,
        env={
            k: v
            for k, v in os.environ.items()
            if not k.upper().startswith("PIP_AUDIT_")
        },
        stdout=subprocess.PIPE,
        timeout=600,
    )
    (evidence / (path.name + ".audit.json")).write_bytes(result.stdout)
    review_scan(expected, result.returncode, json.loads(result.stdout))


def validate_scope(package: bool) -> None:
    require(metadata.PRODUCT_VERSION == "2.1.35", "Only approved for desktop v2.1.35")
    if package:
        require(
            sys.platform == "win32" and not os.getenv("GITHUB_ACTIONS"),
            "Local Windows packaging only",
        )
        require(
            metadata.capture_release_identity()["release_tag"] == "v2.1.35",
            "Expected v2.1.35 tag",
        )
    else:
        require(
            os.getenv("GITHUB_REPOSITORY", "").lower() == "tibintibin01/mto"
            and (os.getenv("GITHUB_EVENT_NAME"), os.getenv("GITHUB_REF"))
            in {
                ("pull_request", "refs/pull/45/merge"),
                ("push", "refs/heads/master"),
                ("push", "refs/tags/v2.1.35"),
            },
            "Unapproved CI context",
        )


def check_analysis(path: Path, site: Path) -> None:
    def inputs(node):
        if not isinstance(node, (list, tuple)):
            return
        if (
            len(node) == 3
            and isinstance(node[0], str)
            and node[0].replace("\\", "/").startswith(("PIL/", "PIL."))
        ):
            yield Path(node[1]).resolve()
        else:
            for part in node:
                yield from inputs(part)

    selected = list(inputs(ast.literal_eval(path.read_text(encoding="utf-8-sig"))))
    require(
        selected and all(source.is_relative_to(site) for source in selected),
        "Unverified Pillow input used by PyInstaller",
    )


def freeze(site: Path) -> None:
    # New interpreter: never import pytest or the regression suite into the freezer.
    subprocess.run(
        [
            sys.executable,
            "-I",
            "-B",
            "-c",
            "import runpy,sys;sys.path.insert(0,sys.argv.pop(1));runpy.run_module('PyInstaller',run_name='__main__')",
            str(site),
            "--clean",
            "--noconfirm",
            str(ROOT / "Treasury.spec"),
        ],
        cwd=ROOT,
        check=True,
        timeout=1200,
    )
    check_analysis(ROOT / "build/Treasury/Analysis-00.toc", site)


def check(evidence: Path, package: bool) -> None:
    validate_scope(package)
    evidence.mkdir(parents=True, exist_ok=False)
    for lock in LOCKS:
        scan(ROOT / lock, evidence)
    with tempfile.TemporaryDirectory(prefix="mto-pil-") as temp:
        build = Path(temp).resolve() / "private"
        cache = Path(os.environ.get("MTO_PILLOW_INPUT_CACHE", ROOT / "pillow-inputs"))
        # Release Windows DLL handles before packaging and removing the private tree.
        subprocess.run(
            [
                sys.executable,
                "-I",
                "-B",
                str(ROOT / "scripts/pillow_backport.py"),
                "--output",
                str(build),
                "--cache",
                str(cache),
            ],
            cwd=ROOT,
            check=True,
            timeout=1500,
        )
        proof = json.loads((build / "backport.json").read_bytes())
        require(
            proof["patched_c_sha256"] == backport.RESULT_HASH
            and proof["upstream_tests_passed"] == 26
            and proof["commit"] == backport.UPSTREAM,
            "Incomplete backport evidence",
        )
        native = [
            p
            for p in (build / "site/PIL").glob("_imagingmath.*")
            if p.suffix in (".so", ".pyd")
        ]
        require(
            len(native) == 1
            and backport.digest(native[0].read_bytes()) == proof["extension_sha256"],
            "Native module changed after verification",
        )
        if package:
            freeze(build / "site")
        (evidence / "backport.json").write_bytes((build / "backport.json").read_bytes())
    print(
        f"{CVE}: upstream backport verified for v2.1.35 desktop only; not server approval."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--ci", action="store_true")
    action.add_argument("--package", action="store_true")
    args = parser.parse_args()
    check(ROOT / "build/desktop-audit", args.package)
