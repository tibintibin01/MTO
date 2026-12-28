"""The v2.1.35 native backport is never a blanket scanner exception."""

import subprocess

import pytest

from scripts import desktop_dependency_gate as gate


@pytest.fixture
def report():
    return {
        "dependencies": [
            {
                "name": "pillow",
                "version": "13.0.0",
                "vulns": [
                    {
                        "id": gate.CVE,
                        "aliases": ["GHSA-rr9w-vmjp-9cg9"],
                        "fix_versions": [],
                    }
                ],
            },
            {"name": "other", "version": "1", "vulns": []},
        ],
        "fixes": [],
    }


EXPECTED = {"pillow": "13.0.0", "other": "1"}


def test_only_one_known_finding_and_visible(report, capsys):
    gate.review_scan(EXPECTED, 1, report)
    assert gate.CVE in capsys.readouterr().out


@pytest.mark.parametrize("code", [-1, 0, 2, 127])
def test_unexpected_exit_never_accepted(report, code):
    with pytest.raises(RuntimeError):
        gate.review_scan(EXPECTED, code, report)


@pytest.mark.parametrize(
    "change",
    [
        lambda p, o: p.update(version="12"),
        lambda p, o: o.update(skip_reason="unavailable"),
        lambda p, o: o.update(name="pillow"),
        lambda p, o: o.update(vulns=p["vulns"]),
        lambda p, o: p["vulns"][0].update(id="OTHER"),
        lambda p, o: p["vulns"][0].update(aliases=["unknown"]),
        lambda p, o: p["vulns"][0].update(fix_versions=["13.0.1"]),
        lambda p, o: p["vulns"].clear(),
        lambda p, o: p["vulns"].append(p["vulns"][0]),
    ],
)
def test_new_or_changed_finding_blocks(report, change):
    change(*report["dependencies"])
    with pytest.raises(RuntimeError):
        gate.review_scan(EXPECTED, 1, report)


def test_missing_result_or_changed_lock_blocks(report, tmp_path):
    report["dependencies"].pop()
    with pytest.raises(RuntimeError):
        gate.review_scan(EXPECTED, 1, report)
    lock = tmp_path / "requirements.lock"
    lock.write_text("pillow==13.0.0\n")
    with pytest.raises(RuntimeError, match="Unreviewed"):
        gate.locked_packages(lock)


@pytest.mark.parametrize(
    "event,ref",
    [
        ("workflow_dispatch", "refs/tags/v2.1.35"),
        ("push", "refs/tags/v2.1.36"),
        ("pull_request_target", "refs/heads/master"),
        ("pull_request", "refs/pull/46/merge"),
    ],
)
def test_no_other_releases_or_server_context(monkeypatch, event, ref):
    monkeypatch.setenv("GITHUB_REPOSITORY", "tibintibin01/MTO")
    monkeypatch.setenv("GITHUB_EVENT_NAME", event)
    monkeypatch.setenv("GITHUB_REF", ref)
    with pytest.raises(RuntimeError):
        gate.validate_scope(False)


def test_no_stale_proof_or_skipped_rebuild(tmp_path, monkeypatch):
    monkeypatch.setattr(gate, "validate_scope", lambda package: None)
    audited = []
    monkeypatch.setattr(gate, "scan", lambda path, evidence: audited.append(path.name))

    def failed(*a, **kw):
        assert kw["check"]
        raise subprocess.CalledProcessError(1, "builder")

    monkeypatch.setattr(gate.subprocess, "run", failed)
    evidence = tmp_path / "proof"
    with pytest.raises(subprocess.CalledProcessError):
        gate.check(evidence, False)
    assert audited == list(gate.LOCKS)
    assert not (evidence / "backport.json").exists()
    with pytest.raises(FileExistsError):
        gate.check(evidence, False)


def test_mixed_site_rejected(tmp_path):
    site = tmp_path / "verified"
    toc = tmp_path / "Analysis-00.toc"
    data = [("PIL.Image", str(site / "PIL/Image.py"), "PYMODULE")]
    toc.write_text(repr(data), encoding="utf-8")
    gate.check_analysis(toc, site.resolve())
    data.append(("PIL/_imaging.pyd", str(tmp_path / "other.pyd"), "EXTENSION"))
    toc.write_text(repr(data), encoding="utf-8")
    with pytest.raises(RuntimeError):
        gate.check_analysis(toc, site.resolve())
