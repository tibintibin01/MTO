"""Offline, synthetic checks for the desktop-only native rebuild."""

import base64
import csv
import hashlib
from zipfile import ZipFile

import pytest

from scripts import pillow_backport as bp


@pytest.mark.parametrize("platform", list(bp.WHEELS))
@pytest.mark.parametrize("lock", ["requirements.lock", "dev-requirements.lock"])
def test_locked_source_and_wheel(platform, lock):
    bp.verify_lock(bp.ROOT / lock, bp.WHEELS[platform][1])


def test_no_hash_borrowing_from_another_package(tmp_path):
    lock = tmp_path / "example.lock"
    wheel_hash = bp.WHEELS["win-amd64"][1]
    lock.write_text(
        f"pillow==13.0.0 --hash=sha256:{bp.SOURCE_HASH}\nother==1 --hash=sha256:{wheel_hash}\n"
    )
    with pytest.raises(RuntimeError, match="hash absent"):
        bp.verify_lock(lock, wheel_hash)


def test_reject_unverified_cached_bytes(tmp_path):
    source = tmp_path / "pillow-13.0.0.tar.gz"
    source.write_bytes(b"wrong bytes")
    with pytest.raises(RuntimeError, match="Unexpected input hash"):
        bp.artifact(bp.SDIST, bp.SOURCE_HASH, tmp_path, tmp_path / "new")
    assert not (tmp_path / "new").exists()


def test_require_both_sources_and_exact_patched_result(monkeypatch):
    base = b"original\n" * 100
    upstream = b"upstream\n" * 120
    expected = b"original\n" * 85 + b"upstream\n" * 7 + b"original\n" * 10
    with pytest.raises(RuntimeError, match="base C"):
        bp.apply_change(base, upstream)
    monkeypatch.setattr(bp, "ORIGINAL_HASH", bp.digest(base))
    with pytest.raises(RuntimeError, match="upstream C"):
        bp.apply_change(base, upstream)
    monkeypatch.setattr(bp, "FIX_HASH", bp.digest(upstream))
    with pytest.raises(RuntimeError, match="resulting C"):
        bp.apply_change(base, upstream)
    monkeypatch.setattr(bp, "RESULT_HASH", bp.digest(expected))
    assert bp.apply_change(base, upstream) == expected


@pytest.mark.parametrize("variant", ["single", "extra", "missing", "no_record"])
def test_only_verified_extension_allowed_in_private_tree(tmp_path, variant):
    wheel = tmp_path / "package.whl"
    binary = tmp_path / "_imagingmath.cp311-win_amd64.pyd"
    binary.write_bytes(b"new")
    target = "PIL/" + binary.name
    record = "pillow-13.0.0.dist-info/RECORD"
    site = tmp_path / "site"
    with ZipFile(wheel, "w") as archive:
        if variant != "missing":
            archive.writestr(target, b"old")
        if variant == "extra":
            archive.writestr("PIL/_imagingmath.pyd", b"old")
        archive.writestr("PIL/_imagingmath.pyi", b"stubs")
        archive.writestr("licenses/LICENSE", b"license")
        archive.writestr(record, "" if variant == "no_record" else f"{target},OLD,3\n")
    if variant != "single":
        with pytest.raises(RuntimeError):
            bp.stage_package(wheel, binary, site)
        return
    bp.stage_package(wheel, binary, site)
    assert (site / target).read_bytes() == b"new"
    assert (site / "licenses/LICENSE").read_bytes() == b"license"
    expected = (
        base64.urlsafe_b64encode(hashlib.sha256(b"new").digest()).decode().rstrip("=")
    )
    with (site / record).open(newline="", encoding="utf-8") as stream:
        assert list(csv.reader(stream)) == [[target, "sha256=" + expected, "3"]]
    with pytest.raises(FileExistsError):
        bp.stage_package(wheel, binary, site)
