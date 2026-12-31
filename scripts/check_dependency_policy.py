"""Fail closed when dependency manifests, locks, or install gates drift."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import tomllib
from datetime import datetime, timezone
from pathlib import Path

from packaging.requirements import InvalidRequirement, Requirement
from packaging.utils import canonicalize_name
from packaging.version import Version

PROJECT_ROOT = Path(__file__).resolve().parents[1]
EXACT_RUNTIME_MINIMUMS = {
    "certifi": "2026.10.19",
    "cryptography": "50.0.1",
    "fastapi": "0.141.1",
    "pillow": "13.0.0",
    "pyjwt": "2.15.1",
    "pymysql": "1.2.0",
    "python-dotenv": "1.2.3",
    "python-multipart": "0.0.32",
    "requests": "2.34.2",
    "urllib3": "2.8.0",
    "sentry-sdk": "2.69.1",
    "uvicorn": "0.52.4",
}
EXACT_FRONTEND_MINIMUMS = {
    "@serwist/next": "9.6.0",
    "eslint-config-next": "16.4.6",
    "next": "16.4.6",
    "react": "19.2.8",
    "react-dom": "19.2.8",
    "serwist": "9.6.0",
}
EXACT_DEVELOPMENT_TOOLS = {
    "black": "26.10.1",
    "brotli": "1.2.1",
    "filelock": "4.3.0",
    "msgpack": "1.2.3",
    "pyinstaller": "6.22.3",
    "setuptools": "84.1.0",
    "uv": "0.13.4",
}
FORBIDDEN_PYTHON = {"python-jose"}
FORBIDDEN_FRONTEND = {"next-pwa", "workbox-webpack-plugin"}
LOCK_LINE = re.compile(r"^([A-Za-z0-9_.-]+)==([^\s\\]+)")
ACTION_USE = re.compile(r"\buses:\s*([^\s#]+)")
IMMUTABLE_ACTION_REF = re.compile(r"[^@\s]+@[0-9a-f]{40}")
UNIVERSAL_LOCK_TOKEN = "--universal"
WINDOWS_ONLY_PACKAGES = {"pefile", "pywin32", "pywin32-ctypes"}
GUARDED_BRACES_SPEC = "file:vendor/braces-guarded"
MINIMATCH_COMPAT_SPEC = "file:vendor/minimatch-legacy-compat"
PICOMATCH_BUILD_PATH = "vendor/picomatch-4-guarded"
PICOMATCH_BUILD_SPEC = "file:" + PICOMATCH_BUILD_PATH
PICOMATCH_BUILD_FILES = {
    "LICENSE",
    "index.js",
    "package.json",
    "lib/constants.js",
    "lib/parse.js",
    "lib/picomatch.js",
    "lib/scan.js",
    "lib/utils.js",
    "posix.js",
}
GUARDED_BRACES_FILES = {
    "LICENSE",
    "README.md",
    "UPSTREAM.json",
    "package.json",
    "index.js",
    "lib/compile.js",
    "lib/constants.js",
    "lib/expand.js",
    "lib/guard.js",
    "lib/parse.js",
    "lib/stringify.js",
    "lib/utils.js",
}


def check_guarded_frontend_package(
    root: Path, package: dict, locked_paths: dict
) -> list[dict]:
    """Only this reviewed first-party file dependency replaces a registry pin.

    Its complete source is pinned in the immutable Git commit and additionally
    checksum-verified. Other arbitrary local/URL dependencies remain forbidden.
    This is a code backport, not acceptance of the unmodified vulnerable package.
    """
    folder = root / "frontend/vendor/braces-guarded"
    problems = []
    if (
        package.get("devDependencies", {}).get("braces") != GUARDED_BRACES_SPEC
        or "braces" in package.get("dependencies", {})
        or package.get("overrides", {}).get("braces") != "$braces"
    ):
        problems.append("explicit development-only source override missing")
    try:
        files = {
            p.relative_to(folder).as_posix(): p
            for p in folder.rglob("*")
            if p.is_file()
        }
        if set(files) != GUARDED_BRACES_FILES | {"PATCH-SHA256.json"}:
            problems.append("source file allowlist changed")
        for path in [folder, *files.values()]:
            if (
                path.is_symlink()
                or getattr(path.lstat(), "st_file_attributes", 0) & 0x400
            ):
                problems.append("linked source path")
        hashes = json.loads((folder / "PATCH-SHA256.json").read_text(encoding="utf-8"))
        if set(hashes) != GUARDED_BRACES_FILES:
            problems.append("source checksum allowlist changed")
        for name in GUARDED_BRACES_FILES:
            content = files[name].read_bytes().replace(b"\r\n", b"\n")
            if hashes.get(name) != hashlib.sha256(content).hexdigest():
                problems.append("reviewed source checksum mismatch: " + name)
        manifest = json.loads(files["package.json"].read_text(encoding="utf-8"))
        if (
            manifest.get("name") != "@mto/braces-guarded"
            or manifest.get("version") != "0.1.0"
            or manifest.get("private") is not True
            or manifest.get("dependencies") != {"fill-range": "7.1.1"}
            or manifest.get("scripts")
        ):
            problems.append("backport package identity/hooks changed")
    except (OSError, ValueError, KeyError, TypeError):
        problems.append("complete backport source/checksums unavailable")
    copies = [
        value
        for name, value in locked_paths.items()
        if name.endswith("node_modules/braces")
    ]
    if not copies or any(
        value.get("link") is not True
        or value.get("resolved") != "vendor/braces-guarded"
        for value in copies
    ):
        problems.append("unpatched or foreign dependency copy")
    if locked_paths.get("vendor/braces-guarded", {}).get("dev") is not True:
        problems.append("backport is not development-only")
    return [
        finding("FRONTEND_BUILD_BACKPORT_INVALID", folder, text) for text in problems
    ]


def check_minimatch_compat_package(
    root: Path, package: dict, locked: dict
) -> list[dict]:
    """Allow only the reviewed callable entry point, never an arbitrary local pin."""
    folder = root / "frontend/vendor/minimatch-legacy-compat"
    problems = []
    if (
        package.get("devDependencies", {}).get("minimatch") != MINIMATCH_COMPAT_SPEC
        or "minimatch" in package.get("dependencies", {})
        or package.get("overrides", {}).get("minimatch@<4") != "$minimatch"
        or package.get("overrides", {}).get("minimatch@>=4") != "11.0.31"
        or package.get("overrides", {}).get("glob") != "15.0.20"
    ):
        problems.append("explicit reviewed security overrides missing")
    expected = {"package.json", "index.js", "README.md"}
    try:
        files = {
            p.relative_to(folder).as_posix(): p
            for p in folder.rglob("*")
            if p.is_file()
        }
        if set(files) != expected | {"SOURCE-SHA256.json"}:
            problems.append("adapter source allowlist changed")
        for path in [folder, *files.values()]:
            if (
                path.is_symlink()
                or getattr(path.lstat(), "st_file_attributes", 0) & 0x400
            ):
                problems.append("linked adapter source")
        hashes = json.loads(files["SOURCE-SHA256.json"].read_text(encoding="utf-8"))
        if set(hashes) != expected:
            problems.append("adapter checksum allowlist changed")
        for name in expected:
            content = files[name].read_bytes().replace(b"\r\n", b"\n")
            if hashes.get(name) != hashlib.sha256(content).hexdigest():
                problems.append("adapter source checksum mismatch: " + name)
        manifest = json.loads(files["package.json"].read_text(encoding="utf-8"))
        if (
            manifest.get("name") != "@mto/minimatch-legacy-compat"
            or manifest.get("version") != "0.1.0"
            or manifest.get("private") is not True
            or manifest.get("dependencies")
            != {"minimatch-modern": "npm:minimatch@11.0.31"}
            or manifest.get("scripts")
        ):
            problems.append("adapter identity, engine pin or lifecycle hooks changed")
    except (OSError, ValueError, KeyError, TypeError):
        problems.append("complete adapter source/checksums unavailable")
    link = locked.get("node_modules/minimatch", {})
    if (
        link.get("link") is not True
        or link.get("resolved") != "vendor/minimatch-legacy-compat"
    ):
        problems.append("legacy consumers do not use the reviewed adapter")
    if locked.get("vendor/minimatch-legacy-compat", {}).get("dev") is not True:
        problems.append("adapter is not development-only")
    modern = locked.get("node_modules/minimatch-modern", {})
    if (
        modern.get("name") != "minimatch"
        or modern.get("version") != "11.0.31"
        or not modern.get("integrity")
    ):
        problems.append("upstream alias identity/integrity mismatch")
    return [
        finding("FRONTEND_MINIMATCH_COMPAT_INVALID", folder, text) for text in problems
    ]


def finding(code: str, path: Path, detail: str) -> dict[str, str]:
    return {"code": code, "path": str(path), "detail": detail}


def check_picomatch_build_backport(
    root: Path, package: dict, locked: dict
) -> list[dict]:
    """Only the reviewed private development fork may supply the glob engine."""
    frontend = root / "frontend"
    folder = frontend / PICOMATCH_BUILD_PATH
    provenance = frontend / "vendor/picomatch-build-source.json"
    problems = []
    override = {
        name: spec
        for name, spec in package.get("overrides", {}).items()
        if name == "picomatch" or name.startswith("picomatch@")
    }
    if (
        "picomatch" in package.get("dependencies", {})
        or package.get("devDependencies", {}).get("picomatch") != PICOMATCH_BUILD_SPEC
        or override != {"picomatch": "$picomatch"}
        or locked.get(PICOMATCH_BUILD_PATH, {}).get("dev") is not True
        or locked.get(PICOMATCH_BUILD_PATH, {}).get("version") != "4.0.7+mto.1"
    ):
        problems.append("incorrect build-only fork pin, override, or placement")
    engines = {
        path: meta
        for path, meta in locked.items()
        if path.endswith("node_modules/picomatch") or meta.get("name") == "picomatch"
    }
    if "node_modules/picomatch" not in engines or any(
        meta.get("link") is not True
        or meta.get("resolved") != PICOMATCH_BUILD_PATH
        or meta.get("dev") is False
        for meta in engines.values()
    ):
        problems.append("unverified Picomatch copy or link")
    try:
        source = json.loads(provenance.read_text(encoding="utf-8"))
        origin = source["forks"][PICOMATCH_BUILD_PATH]
        if (
            source.get("advisory") != "GHSA-fc5q-39xc-vjpf"
            or source.get("scope") != "DEVELOPMENT_ONLY"
            or set(source["forks"]) != {PICOMATCH_BUILD_PATH}
            or origin["upstream_version"] != "4.0.7"
            or origin["upstream_integrity"]
            != "sha512-qcJu88Q2IWqJsDD529JKMdwGm/dvInW4HvQnRwiH9JtihJvzGOscDtHE3x1pBKeUOTysQ8kVmLnJ2kJu7yhcGA=="
        ):
            problems.append("fork provenance changed")
        files = {
            path.relative_to(folder).as_posix(): path
            for path in folder.rglob("*")
            if path.is_file()
        }
        hashes = origin["sha256"]
        if (
            set(files) != PICOMATCH_BUILD_FILES
            or set(hashes) != PICOMATCH_BUILD_FILES
            or folder.is_symlink()
        ):
            raise ValueError("unexpected source inventory")
        for relative, path in files.items():
            content = path.read_bytes().replace(b"\r\n", b"\n")
            if (
                path.is_symlink()
                or hashlib.sha256(content).hexdigest() != hashes[relative]
            ):
                problems.append("guarded source checksum mismatch: " + relative)
        manifest = json.loads(files["package.json"].read_text(encoding="utf-8"))
        if (
            manifest.get("private") is not True
            or manifest.get("name") != "@mto/picomatch-4-guarded"
            or manifest.get("version") != "4.0.7+mto.1"
            or any(
                manifest.get(field)
                for field in (
                    "scripts",
                    "dependencies",
                    "devDependencies",
                    "optionalDependencies",
                    "peerDependencies",
                )
            )
        ):
            problems.append("fork identity, dependencies or lifecycle hooks changed")
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        problems.append("complete reviewed Picomatch source/provenance unavailable")
    return [
        finding("FRONTEND_PICOMATCH_BUILD_BACKPORT_INVALID", provenance, text)
        for text in problems
    ]


def parse_direct_requirements(
    path: Path,
) -> tuple[dict[str, str], list[dict[str, str]]]:
    packages: dict[str, str] = {}
    findings: list[dict[str, str]] = []
    for line_number, raw_line in enumerate(
        path.read_text(encoding="utf-8").splitlines(), 1
    ):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith(("-", "git+", "http://", "https://")):
            findings.append(
                finding(
                    "PYTHON_UNSAFE_SOURCE",
                    path,
                    f"line {line_number} is not an index pin",
                )
            )
            continue
        try:
            requirement = Requirement(line)
        except InvalidRequirement as exc:
            findings.append(
                finding(
                    "PYTHON_INVALID_REQUIREMENT", path, f"line {line_number}: {exc}"
                )
            )
            continue
        specifiers = list(requirement.specifier)
        if len(specifiers) != 1 or specifiers[0].operator != "==" or requirement.url:
            findings.append(
                finding(
                    "PYTHON_NOT_EXACTLY_PINNED",
                    path,
                    f"line {line_number}: {requirement}",
                )
            )
            continue
        name = canonicalize_name(requirement.name)
        if name in packages:
            findings.append(
                finding(
                    "PYTHON_DUPLICATE_DIRECT_PIN",
                    path,
                    f"duplicate direct dependency: {name}",
                )
            )
        packages[name] = specifiers[0].version
    return packages, findings


def parse_hash_lock(path: Path) -> tuple[dict[str, str], list[dict[str, str]]]:
    findings: list[dict[str, str]] = []
    packages: dict[str, str] = {}
    lines = path.read_text(encoding="utf-8").splitlines()
    index = 0
    while index < len(lines):
        match = LOCK_LINE.match(lines[index])
        if not match:
            index += 1
            continue
        name = canonicalize_name(match.group(1))
        packages[name] = match.group(2)
        block = lines[index]
        while block.rstrip().endswith("\\") and index + 1 < len(lines):
            index += 1
            block += "\n" + lines[index]
        if "--hash=sha256:" not in block:
            findings.append(
                finding(
                    "LOCK_ENTRY_WITHOUT_SHA256",
                    path,
                    f"{name} has no SHA-256 artifact hash",
                )
            )
        index += 1
    if not packages:
        findings.append(finding("LOCK_EMPTY", path, "no locked packages were found"))
    return packages, findings


def validate_lock_portability(path: Path) -> list[dict[str, str]]:
    """Require universal locks and platform guards for Windows-only packages."""
    findings: list[dict[str, str]] = []
    text = path.read_text(encoding="utf-8")
    header = "\n".join(text.splitlines()[:5])
    if UNIVERSAL_LOCK_TOKEN not in header:
        findings.append(
            finding(
                "LOCK_NOT_UNIVERSAL",
                path,
                "regenerate with uv pip compile --universal",
            )
        )

    for package in sorted(WINDOWS_ONLY_PACKAGES):
        package_line = re.search(
            rf"^{re.escape(package)}==[^\r\n]+$", text, flags=re.MULTILINE
        )
        if package_line and "sys_platform == 'win32'" not in package_line.group(0):
            findings.append(
                finding(
                    "WINDOWS_ONLY_LOCK_MARKER_MISSING",
                    path,
                    f"{package} must be guarded by sys_platform == 'win32'",
                )
            )
    return findings


def _check_minimums(
    packages: dict[str, str], minimums: dict[str, str], path: Path, ecosystem: str
) -> list[dict[str, str]]:
    findings: list[dict[str, str]] = []
    for name, minimum in minimums.items():
        actual = packages.get(name)
        if actual is None:
            findings.append(
                finding(f"{ecosystem}_REQUIRED_PACKAGE_MISSING", path, name)
            )
            continue
        try:
            if Version(actual) < Version(minimum):
                findings.append(
                    finding(
                        f"{ecosystem}_SECURITY_FLOOR",
                        path,
                        f"{name} {actual} is below {minimum}",
                    )
                )
        except ValueError:
            findings.append(
                finding(f"{ecosystem}_INVALID_VERSION", path, f"{name}: {actual}")
            )
    return findings


def check_frontend_transitive_security(
    locked_paths: dict, path: Path
) -> list[dict[str, str]]:
    """Check every nested copy; do not infer safety across unreviewed majors."""
    results = []
    for package_path, metadata in locked_paths.items():
        for name, patched in {
            "undici": "6.29.1",
            "zod": "4.6.7",
            "glob": "15.0.20",
            "minimatch": "11.0.31",
            "minimatch-modern": "11.0.31",
            "@isaacs/nonrecursive-glob-match": "1.1.14",
            "js-yaml": "4.3.3",
            "cross-spawn": "7.1.1",
            "es-toolkit": "1.53.1",
            "postcss-selector-parser": "7.1.8",
        }.items():
            if package_path.endswith("node_modules/" + name):
                if (
                    package_path == "node_modules/minimatch"
                    and isinstance(metadata, dict)
                    and metadata.get("link") is True
                    and metadata.get("resolved") == "vendor/minimatch-legacy-compat"
                ):
                    continue  # Source and development-only placement checked separately.
                actual = metadata.get("version") if isinstance(metadata, dict) else None
                if not isinstance(actual, str):
                    results.append(
                        finding(
                            "FRONTEND_TRANSITIVE_INVALID_VERSION", path, package_path
                        )
                    )
                else:
                    results.extend(
                        _check_exact_versions(
                            {name: actual}, {name: patched}, path, "FRONTEND_TRANSITIVE"
                        )
                    )
        if package_path.endswith("node_modules/source-map-js"):
            actual = metadata.get("version") if isinstance(metadata, dict) else None
            if not isinstance(actual, str):
                results.append(
                    finding("FRONTEND_TRANSITIVE_INVALID_VERSION", path, package_path)
                )
            else:
                results.extend(
                    _check_minimums(
                        {"source-map-js": actual},
                        {"source-map-js": "1.2.2"},
                        path,
                        "FRONTEND_TRANSITIVE",
                    )
                )
    return results


def _check_exact_versions(
    packages: dict[str, str], expected: dict[str, str], path: Path, ecosystem: str
) -> list[dict[str, str]]:
    findings: list[dict[str, str]] = []
    for name, required_version in expected.items():
        actual = packages.get(name)
        if actual is None:
            findings.append(
                finding(f"{ecosystem}_REQUIRED_PACKAGE_MISSING", path, name)
            )
        elif actual != required_version:
            findings.append(
                finding(
                    f"{ecosystem}_VERSION_MISMATCH",
                    path,
                    f"{name}: required={required_version}, actual={actual}",
                )
            )
    return findings


def validate_workflow_action_pins(
    root: Path,
) -> tuple[list[dict[str, str]], int]:
    """Require third-party workflow actions to use immutable commit SHAs."""
    findings: list[dict[str, str]] = []
    action_count = 0
    workflows = root / ".github" / "workflows"
    for path in sorted(workflows.glob("*.y*ml")):
        for line_number, line in enumerate(
            path.read_text(encoding="utf-8").splitlines(), 1
        ):
            match = ACTION_USE.search(line)
            if not match:
                continue
            action_ref = match.group(1)
            if action_ref.startswith("./"):
                continue
            action_count += 1
            if not IMMUTABLE_ACTION_REF.fullmatch(action_ref):
                findings.append(
                    finding(
                        "WORKFLOW_ACTION_NOT_IMMUTABLE",
                        path,
                        f"line {line_number}: {action_ref}",
                    )
                )
    return findings, action_count


def validate_repository(
    root: Path = PROJECT_ROOT,
) -> tuple[list[dict[str, str]], dict[str, int]]:
    findings: list[dict[str, str]] = []
    runtime_path = root / "requirements.txt"
    dev_path = root / "dev-requirements.txt"
    runtime_lock_path = root / "requirements.lock"
    dev_lock_path = root / "dev-requirements.lock"

    runtime, runtime_findings = parse_direct_requirements(runtime_path)
    dev, dev_findings = parse_direct_requirements(dev_path)
    findings.extend(runtime_findings)
    findings.extend(dev_findings)
    findings.extend(
        _check_minimums(runtime, EXACT_RUNTIME_MINIMUMS, runtime_path, "PYTHON")
    )
    findings.extend(
        _check_exact_versions(
            dev, EXACT_DEVELOPMENT_TOOLS, dev_path, "PYTHON_BUILD_TOOL"
        )
    )
    for forbidden in sorted(FORBIDDEN_PYTHON & runtime.keys()):
        findings.append(finding("PYTHON_FORBIDDEN_PACKAGE", runtime_path, forbidden))

    runtime_lock, runtime_lock_findings = parse_hash_lock(runtime_lock_path)
    dev_lock, dev_lock_findings = parse_hash_lock(dev_lock_path)
    findings.extend(runtime_lock_findings)
    findings.extend(dev_lock_findings)
    findings.extend(validate_lock_portability(runtime_lock_path))
    findings.extend(validate_lock_portability(dev_lock_path))
    for name, version in runtime.items():
        if runtime_lock.get(name) != version:
            findings.append(
                finding(
                    "RUNTIME_LOCK_DRIFT",
                    runtime_lock_path,
                    f"{name}: manifest={version}, lock={runtime_lock.get(name)}",
                )
            )
        if dev_lock.get(name) != version:
            findings.append(
                finding(
                    "DEV_LOCK_RUNTIME_DRIFT",
                    dev_lock_path,
                    f"{name}: manifest={version}, lock={dev_lock.get(name)}",
                )
            )
    for name, version in dev.items():
        if dev_lock.get(name) != version:
            findings.append(
                finding(
                    "DEV_LOCK_DRIFT",
                    dev_lock_path,
                    f"{name}: manifest={version}, lock={dev_lock.get(name)}",
                )
            )

    pyproject_path = root / "pyproject.toml"
    pyproject = tomllib.loads(pyproject_path.read_text(encoding="utf-8"))
    project = pyproject.get("project", {})
    if project.get("requires-python") != ">=3.11":
        findings.append(
            finding(
                "PYTHON_RUNTIME_CONTRACT",
                pyproject_path,
                "requires-python must be >=3.11",
            )
        )
    dynamic_fields = project.get("dynamic")
    if (
        not isinstance(dynamic_fields, list)
        or len(dynamic_fields) != 2
        or set(dynamic_fields) != {"version", "dependencies"}
        or "version" in project
        or "dependencies" in project
    ):
        findings.append(
            finding(
                "PYTHON_DUPLICATE_MANIFEST",
                pyproject_path,
                "version and dependencies must use only their approved dynamic sources",
            )
        )
    dynamic = pyproject.get("tool", {}).get("setuptools", {}).get("dynamic", {})
    if dynamic.get("version", {}).get("attr") != "mto_version.PRODUCT_VERSION":
        findings.append(
            finding(
                "PYTHON_DYNAMIC_VERSION",
                pyproject_path,
                "setuptools version must load from mto_version.PRODUCT_VERSION",
            )
        )
    if dynamic.get("dependencies", {}).get("file") != ["requirements.txt"]:
        findings.append(
            finding(
                "PYTHON_DYNAMIC_MANIFEST",
                pyproject_path,
                "setuptools must load requirements.txt",
            )
        )

    package_path = root / "frontend" / "package.json"
    package_lock_path = root / "frontend" / "package-lock.json"
    package = json.loads(package_path.read_text(encoding="utf-8"))
    package_lock = json.loads(package_lock_path.read_text(encoding="utf-8"))
    frontend = {**package.get("dependencies", {}), **package.get("devDependencies", {})}
    backport_findings = check_guarded_frontend_package(
        root, package, package_lock.get("packages", {})
    )
    findings.extend(backport_findings)
    compat_findings = check_minimatch_compat_package(
        root, package, package_lock.get("packages", {})
    )
    findings.extend(compat_findings)
    picomatch_findings = check_picomatch_build_backport(
        root, package, package_lock.get("packages", {})
    )
    findings.extend(picomatch_findings)
    non_exact = sorted(
        name
        for name, version in frontend.items()
        if not re.fullmatch(r"\d+(?:\.\d+){2}(?:[-+][0-9A-Za-z.-]+)?", version)
        and not (
            name == "braces"
            and version == GUARDED_BRACES_SPEC
            and not backport_findings
        )
        and not (
            name == "minimatch"
            and version == MINIMATCH_COMPAT_SPEC
            and not compat_findings
        )
        and not (
            name == "picomatch"
            and version == PICOMATCH_BUILD_SPEC
            and not picomatch_findings
        )
    )
    if non_exact:
        findings.append(
            finding("FRONTEND_NOT_EXACTLY_PINNED", package_path, ", ".join(non_exact))
        )
    findings.extend(
        _check_minimums(frontend, EXACT_FRONTEND_MINIMUMS, package_path, "FRONTEND")
    )
    for forbidden in sorted(FORBIDDEN_FRONTEND & frontend.keys()):
        findings.append(finding("FRONTEND_FORBIDDEN_PACKAGE", package_path, forbidden))
    if package.get("engines", {}).get("node") != ">=20.9.0":
        findings.append(
            finding("NODE_RUNTIME_CONTRACT", package_path, "Node.js must be >=20.9.0")
        )

    lock_root = package_lock.get("packages", {}).get("", {})
    locked_frontend = {
        **lock_root.get("dependencies", {}),
        **lock_root.get("devDependencies", {}),
    }
    for name, version in frontend.items():
        if locked_frontend.get(name) != version:
            findings.append(
                finding(
                    "FRONTEND_LOCK_DRIFT",
                    package_lock_path,
                    f"{name}: manifest={version}, lock={locked_frontend.get(name)}",
                )
            )
    locked_paths = package_lock.get("packages", {})
    findings.extend(check_frontend_transitive_security(locked_paths, package_lock_path))
    for forbidden in FORBIDDEN_FRONTEND:
        if f"node_modules/{forbidden}" in locked_paths:
            findings.append(
                finding("FRONTEND_FORBIDDEN_TRANSITIVE", package_lock_path, forbidden)
            )

    sw_path = root / "frontend" / "app" / "sw.ts"
    sw_text = sw_path.read_text(encoding="utf-8")
    if not all(token in sw_text for token in ("NetworkOnly", "'/api/'", "'/admin'")):
        findings.append(
            finding(
                "SERVICE_WORKER_SENSITIVE_CACHE_POLICY",
                sw_path,
                "API and admin routes must be network-only",
            )
        )
    next_config_text = (root / "frontend" / "next.config.js").read_text(
        encoding="utf-8"
    )
    if "next-pwa" in next_config_text or "@serwist/next" not in next_config_text:
        findings.append(
            finding(
                "SERVICE_WORKER_PROVIDER",
                root / "frontend" / "next.config.js",
                "Serwist must be the configured provider",
            )
        )

    required_text = {
        root / "update_mto.bat": ["apply_immutable_release.ps1"],
        root
        / "scripts"
        / "apply_immutable_release.ps1": ["--require-hashes", "requirements.lock"],
        root / "Dockerfile": ["--require-hashes", "requirements.lock"],
        root
        / "build_pyinstaller.ps1": [
            "[string]$PythonPath",
            "dev-requirements.txt",
            "dev-requirements.lock",
            "--require-hashes",
            "from importlib.metadata import version",
            "-m pip check",
        ],
        root
        / ".github"
        / "workflows"
        / "ci.yml": [
            "dependency-portability",
            "os: [ubuntu-latest, windows-latest]",
            "pip install --dry-run --require-hashes -r requirements.lock",
            "pip install --dry-run --require-hashes -r dev-requirements.lock",
            "dev-requirements.lock",
            "pip-audit -r requirements.lock",
            "pip-audit -r dev-requirements.lock",
            "python -I -B scripts/desktop_dependency_gate.py --ci",
            "npm run audit:security",
            "npm run test:audit-policy",
        ],
        root
        / "frontend"
        / "scripts"
        / "audit-policy.cjs": [
            "GHSA-vfj7-8cjw-p6xm",
            "findings(production)",
            "PRODUCTION_VULNERABILITIES",
            "lock.packages?.[node]?.dev===true",
            "now<=Date.parse(risk.expires_at)",
            "pull_request_target",
            "audit(false),audit(true)",
            "result.status==='BLOCKED'?2:0",
        ],
        root
        / ".github"
        / "workflows"
        / "deploy.yml": [
            "dev-requirements.lock",
            "pip-audit -r requirements.lock",
            "pip-audit -r dev-requirements.lock",
            "python -I -B scripts/desktop_dependency_gate.py --ci",
            'if [[ "$GITHUB_EVENT_NAME" != "push" ]]; then',
            'if [[ "$GITHUB_REF" == "refs/tags/v2.1.35" ]]; then',
            "workflow_dispatch:",
            "if: github.event_name == 'workflow_dispatch' && inputs.deploy_production == true",
            "MTO_JWT_SECRET: ci_only_not_for_production_0123456789_ABCDEFGHIJKLMNOPQRSTUVWXYZ",
        ],
    }
    for path, tokens in required_text.items():
        content = path.read_text(encoding="utf-8")
        for token in tokens:
            if token not in content:
                findings.append(finding("DEPENDENCY_GATE_MISSING", path, token))
    ci_text = (root / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    audit_section = ci_text[
        ci_text.find("Audit dependencies for CVEs") : ci_text.find(
            "Run unit + integration"
        )
    ]
    if "continue-on-error" in audit_section:
        findings.append(
            finding(
                "DEPENDENCY_AUDIT_NON_BLOCKING",
                root / ".github" / "workflows" / "ci.yml",
                "Python audit must fail CI",
            )
        )

    action_findings, workflow_action_count = validate_workflow_action_pins(root)
    findings.extend(action_findings)

    counts = {
        "runtime_direct": len(runtime),
        "runtime_locked": len(runtime_lock),
        "development_direct": len(dev),
        "development_locked": len(dev_lock),
        "frontend_direct": len(frontend),
        "frontend_locked": max(len(locked_paths) - 1, 0),
        "workflow_actions": workflow_action_count,
    }
    return findings, counts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Optional privacy-safe JSON report")
    args = parser.parse_args(argv)
    findings, counts = validate_repository()
    status = "PASS" if not findings else "FAIL"
    report = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "status": status,
        "counts": counts,
        "findings": findings,
    }
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print(f"PHASE 4 DEPENDENCY POLICY: {status}")
    for key, value in counts.items():
        print(f"- {key}: {value}")
    for item in findings:
        print(f"- [{item['code']}] {item['path']}: {item['detail']}")
    return 0 if not findings else 1


if __name__ == "__main__":
    raise SystemExit(main())
