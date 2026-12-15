"""No real tasks, network, production data or settings."""

import base64
from datetime import datetime, timezone
from email.utils import formatdate
from functools import partial
import hashlib
import hmac
import json
from pathlib import Path
import ssl
import time
from types import SimpleNamespace

import pytest
import requests

from backend.services import guarded_portal_publish_service as bridge
from backend.services import portal_upload_recovery as recovery
from ui.portal_publish_feedback import publication_feedback

TOKEN = "SYNTHETIC_NOT_A_CREDENTIAL_" * 2
VERSION = bridge.PRODUCT_VERSION
REVISION = bridge.BRIDGE_REVISION
RUN = "publish-20261007T080010Z-abcdef01"
TAG = '"storage-version"'
FINGERPRINT = "a" * 64
OLD = "2026-10-07T06:00:00+00:00"
THEN = "2026-10-07T08:00:10+00:00"


def write(path, data):
    path.write_text(json.dumps(data), encoding="utf8")


def signed(fields, etag=TAG, expiry=1):
    data = dict(fields, baseline_etag=etag, expires_at_ms=expiry)
    body = base64.urlsafe_b64encode(json.dumps(data).encode()).rstrip(b"=")
    return (
        body.decode()
        + "."
        + hmac.new(
            TOKEN.encode(), b"MTO-PORTAL-DIRECT-V1\0" + body, hashlib.sha256
        ).hexdigest()
    )


class Response:
    def __init__(self, data, status=200):
        self.status_code = status
        self.content = json.dumps(data).encode()
        self.headers = {"Date": formatdate(recovery.time.time(), usegmt=True)}

    def json(self):
        return json.loads(self.content)

    def iter_content(self, *a):
        yield self.content

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass


class FakeHTTP(Response):
    def __init__(self, h):
        self.h = h
        self.calls = []
        self.health = {
            "ok": False,
            "status": "stale",
            "published_at": OLD,
            "checksum": "c" * 64,
            "expanded_payload_sha256": "b" * 64,
            "record_count": 1,
            "publication_protocol": {
                "name": h["PROTOCOL"],
                "commit_revision": h["COMMIT_REVISION"],
                "max_compressed_bytes": h["MAX_COMPRESSED"],
                "max_expanded_bytes": h["MAX_EXPANDED"],
            },
        }
        fp = hashlib.sha256(TAG.encode()).hexdigest()[:16]
        self.inspection = {
            "ok": True,
            "read_only": True,
            "report_type": "MTO_PRIVATE_PUBLICATION_INSPECTION",
            "commit_revision": h["COMMIT_REVISION"],
            "code": "TICKET_EXPIRED",
            "expired": True,
            "record_count": 1,
            "candidate_published_at": THEN,
            "expected_compressed_bytes": 3,
            "current_record_count": 1,
            "current_expanded_payload_sha256": "b" * 64,
            "current_published_at": OLD,
            "current_bytes_match_candidate": False,
            "head_etag_matches_ticket": True,
            "get_etag_matches_ticket": False,
            "head_etag_fingerprint": fp,
            "ticket_etag_fingerprint": fp,
            "staging_absent_confirmed": True,
            "staged_present": False,
            "staged_actual_bytes": 0,
            "staged_reported_bytes": None,
            "staged_payload_hash_matches": False,
            "staged_expanded_integrity_matches": False,
            "payload_validation_code": None,
        }
        self.etag = TAG
        self.fail = None
        self.replacement = None
        self.change = lambda: None

    def head(self, url, **kw):
        assert self.trust_env is False and url == "https://vercel.com/"
        assert kw["verify"] and not kw["allow_redirects"] and "headers" not in kw
        self.calls.append("head")
        if self.fail == "probe":
            raise requests.exceptions.SSLError("private connection error")
        return Response({})

    def get(self, url, **kw):
        assert url.endswith("/api/health") and not kw["allow_redirects"]
        self.calls.append("health")
        self.change()
        return Response(self.health, 200 if self.health["ok"] else 503)

    def post(self, url, **kw):
        assert (
            kw["headers"]["Authorization"] == "Bearer " + TOKEN
            and not kw["allow_redirects"]
        )
        if url.endswith("/inspect"):
            self.calls.append("inspect")
            assert kw["verify"] and list(kw["json"]) == ["ticket"]
            return Response(self.inspection, 503 if self.fail == "inspection" else 200)
        if url == self.h["PREPARE_ENDPOINT"]:
            self.calls.append("prepare")
            self.replacement = data = kw["json"]
            expiry = int(recovery.time.time() * 1000) + 1200000
            return Response(
                dict(
                    ok=True,
                    status="prepared",
                    protocol=data["protocol"],
                    upload_id=data["upload_id"],
                    ticket=signed(data, self.etag, expiry),
                    upload_url=upload_url(data["upload_id"]),
                    expires_at_ms=expiry,
                )
            )
        assert url == self.h["COMMIT_ENDPOINT"]
        self.calls.append("commit")
        self.health.update(self.replacement, ok=True, status="ready")
        return Response(
            dict(
                self.replacement,
                ok=True,
                uploaded=True,
                status="uploaded",
                staging_removed=True,
            )
        )

    def put(self, url, **kwargs):
        assert (
            url == upload_url(self.replacement["upload_id"])
            and not kwargs["allow_redirects"]
        )
        self.calls.append("put")
        if self.fail == "put":
            cert = ssl.SSLCertVerificationError("PRIVATE_HOST")
            cert.verify_code = 20
            raise requests.exceptions.SSLError("PRIVATE_SIGNED_URL") from cert
        return Response({})


def upload_url(upload):
    return (
        "https://vercel.com/api/blob/?pathname=portal/publication-staging/"
        + upload
        + ".json.gz&vercel-blob-signature=SYNTHETIC&vercel-blob-delegation=FAKE"
    )


def setup_case(root, h):
    (root / "runs" / RUN).mkdir(parents=True)
    client = FakeHTTP(h)
    prior = dict(
        client.health,
        status="VERIFIED",
        source_commit=h["EXPECTED_COMMIT"],
        verification=dict.fromkeys(recovery.READBACK, True),
    )
    state = dict(
        owner=h["OWNER"],
        approved_source_commit=h["EXPECTED_COMMIT"],
        approved_product_version=VERSION,
        approved_bridge_revision=REVISION,
        schedule_approved=True,
        scheduled_tools_revision=h["TOOLS_REVISION"],
        configuration_fingerprint=FINGERPRINT,
        mirror_directory=str(root / "mirror"),
        last_verified=prior,
    )
    write(root / "owner.json", {"owner": h["OWNER"]})
    write(root / "publisher-state.json", state)
    failure = dict(
        report_type="MTO_PUBLIC_PORTAL_PUBLICATION",
        run_id=RUN,
        mode="scheduled",
        status="BLOCKED",
        reason_code="PUBLICATION_ERROR",
        uploaded=False,
        network_stage="DIRECT_UPLOAD",
        connection_category="TLS_VALIDATION",
        direct_upload_may_have_completed=True,
        source_commit=h["EXPECTED_COMMIT"],
        tools_revision=h["TOOLS_REVISION"],
    )
    report = root / "runs" / RUN / "publication-report.json"
    write(report, failure)
    manifest = dict(
        protocol=h["PROTOCOL"],
        upload_id="c" * 32,
        compressed_bytes=3,
        expanded_bytes=6,
        payload_sha256="d" * 64,
        expanded_payload_sha256="e" * 64,
        checksum="f" * 64,
        record_count=1,
        published_at=THEN,
    )
    pending = dict(
        manifest,
        tools_revision=h["TOOLS_REVISION"],
        run_id=RUN,
        upload_ack_verified=False,
        configuration_fingerprint=FINGERPRINT,
        mirror_directory=state["mirror_directory"],
        direct_upload=dict(
            ticket=signed(manifest),
            expires_at_ms=1,
            upload_url=upload_url(manifest["upload_id"]),
        ),
    )
    write(root / recovery.PENDING, pending)
    (root / recovery.PAYLOAD).write_bytes(b"old")
    config = SimpleNamespace(
        PORTAL_PUBLISH_TOKEN=TOKEN, PORTAL_LOOKUP_SECRET="FAKE_LOOKUP_ONLY"
    )
    h.update(
        load_runtime=lambda project: (
            config,
            None,
            None,
            None,
            None,
            SimpleNamespace(Session=lambda: client),
        ),
        fingerprint=lambda config: FINGERPRINT,
        source_identity=lambda project: None,
    )
    return SimpleNamespace(
        root=root,
        h=h,
        http=client,
        state=state,
        pending=pending,
        report=report,
        failure=failure,
        manifest=manifest,
        run=lambda mode="scheduled": recovery.publish(h, mode, VERSION, REVISION),
    )


@pytest.fixture
def case(tmp_path, monkeypatch):
    monkeypatch.setattr(
        recovery,
        "datetime",
        SimpleNamespace(now=lambda tz: datetime(2026, 10, 8, tzinfo=tz)),
    )
    h = dict(
        ROOT=tmp_path,
        APP=tmp_path / "app",
        OWNER="fake owner",
        EXPECTED_COMMIT="a" * 40,
        PROTOCOL="private-direct-v1",
        COMMIT_REVISION="cas",
        TOOLS_REVISION="20261007-r4",
        MAX_COMPRESSED=8192,
        MAX_EXPANDED=16384,
        PORTAL="https://synthetic.invalid",
        PREPARE_ENDPOINT="https://synthetic.invalid/prepare",
        COMMIT_ENDPOINT="https://synthetic.invalid/commit",
        unlinked=lambda p: None,
        pairs=dict,
        instant=datetime.fromisoformat,
        atomic_json=write,
        approved_upload_url=lambda u, i: None,
        checked_payload=lambda p, b: recovery.require(b == b"old"),
        read_health=lambda c: c.get("/api/health", allow_redirects=False).json(),
        connection_category=lambda e: (
            "TLS_VALIDATION"
            if isinstance(e, requests.exceptions.SSLError)
            else "CONNECTION"
        ),
    )
    c = setup_case(tmp_path, h)

    def fake_publish(mode, loader=None):
        if mode == "verify":
            c.http.calls.append("verify")
            return dict(
                status="BLOCKED", reason_code="HOSTED_PUBLICATION_NOT_CONFIRMED"
            )
        client = loader(None)[-1].Session()
        try:
            manifest = dict(c.manifest, upload_id="a" * 32)
            response = client.post(
                h["PREPARE_ENDPOINT"],
                json=manifest,
                headers={"Authorization": "Bearer " + TOKEN},
                allow_redirects=False,
            )
            client.put(response.json()["upload_url"], allow_redirects=False)
        except Exception as exc:
            return dict(
                status="BLOCKED",
                uploaded=False,
                network_stage="DIRECT_UPLOAD",
                reason_code="PUBLICATION_ERROR",
                connection_category=h["connection_category"](exc),
            )
        proof = dict.fromkeys((*recovery.READBACK, "upload_ack_verified"), True)
        if c.http.fail == "readback":
            proof["expanded_bytes_readback_verified"] = False
        return dict(
            status="VERIFIED",
            uploaded=True,
            verification=proof,
            run_id="publish-20261007T120010Z-abcdef01",
            published_at="2026-10-07T12:00:10+00:00",
            checksum="0" * 64,
            expanded_payload_sha256="1" * 64,
        )

    h["publish"] = fake_publish
    return c


@pytest.mark.parametrize("mode", ["scheduled", "operator"])
@pytest.mark.parametrize("stale", [False, True])
def test_one_new_upload_with_both_originals_preserved(case, mode, stale):
    if not stale:
        case.http.health.update(ok=True, status="ready")
    result = case.run(mode)
    assert result["recovered_expired_upload"] and result["status"] == "VERIFIED"
    assert case.http.calls == ["head", "inspect", "health", "prepare", "put"]
    archive = case.root / ("expired-" + RUN)
    assert (archive / recovery.PAYLOAD).read_bytes() == b"old"
    assert json.loads((archive / recovery.PENDING).read_bytes()) == case.pending
    assert (archive / "replacement-verified.json").is_file()
    assert not (case.root / recovery.MARKER).exists()
    assert "Recovered" in publication_feedback(result)["title"]


@pytest.mark.parametrize(
    "field,value",
    [
        ("staging_absent_confirmed", False),
        ("staged_present", True),
        ("staged_actual_bytes", False),
        ("staged_actual_bytes", 20),
        ("payload_validation_code", "INVALID"),
        ("head_etag_matches_ticket", False),
        ("head_etag_fingerprint", "changed"),
        ("current_bytes_match_candidate", True),
        ("current_expanded_payload_sha256", "0" * 64),
        ("expired", False),
        ("record_count", 2),
        ("read_only", False),
        ("candidate_published_at", OLD),
        ("commit_revision", "different"),
        ("code", "OTHER"),
    ],
)
def test_ambiguous_or_staged_never_replaced(case, field, value):
    case.http.inspection[field] = value
    assert case.run()["status"] == "BLOCKED"
    assert case.http.calls == ["head", "inspect"]
    assert (case.root / recovery.PAYLOAD).read_bytes() == b"old"
    assert not (case.root / recovery.MARKER).exists()


@pytest.mark.parametrize(
    "what",
    [
        "missing_proof",
        "not_found_unknown",
        "probe",
        "inspection",
        "old_source",
        "changed_site",
        "invalid_timestamp",
        "missing_payload",
        "changed_payload",
        "wrong_ticket",
        "linked_approval",
        "config",
        "bad_run",
        "acknowledged",
        "active",
        "changed_during_check",
        "old_archive",
        "no_report",
    ],
)
def test_precheck_failures_keep_evidence_and_do_not_publish(case, what):
    root = case.root
    if what == "missing_proof":
        del case.http.inspection["staging_absent_confirmed"]
    if what == "not_found_unknown":
        del case.http.inspection["staged_reported_bytes"]
    if what in ("probe", "inspection"):
        case.http.fail = what
    if what == "old_source":
        write(case.report, dict(case.failure, source_commit="b" * 40))
    if what == "changed_site":
        case.http.health["checksum"] = "9" * 64
    if what == "invalid_timestamp":
        case.http.health["status"] = "invalid_timestamp"
    if what == "missing_payload":
        (root / recovery.PAYLOAD).rename(root / "missing")
    if what == "changed_payload":
        (root / recovery.PAYLOAD).write_bytes(b"changed")
    if what == "wrong_ticket":
        case.pending["direct_upload"]["ticket"] = signed(
            dict(case.manifest, record_count=2)
        )
    if what == "linked_approval":
        case.state["schedule_approved"] = False
    if what == "config":
        case.pending["configuration_fingerprint"] = "wrong"
    if what == "bad_run":
        case.pending["run_id"] = "../wrong"
    if what == "acknowledged":
        case.pending["upload_ack_verified"] = True
    if what == "active":
        future = int(time.time() * 1000) + 30000
        case.pending["direct_upload"].update(
            ticket=signed(case.manifest, expiry=future), expires_at_ms=future
        )
    if what == "changed_during_check":
        case.http.change = lambda: write(case.report, {"changed": True})
    if what == "old_archive":
        (root / ("expired-" + RUN)).mkdir()
    if what == "no_report":
        case.report.rename(root / "absent")
    write(root / recovery.PENDING, case.pending)
    write(root / "publisher-state.json", case.state)
    result = case.run()
    assert result["status"] == "BLOCKED" and "prepare" not in case.http.calls
    assert json.loads((root / recovery.PENDING).read_bytes()) == case.pending
    if what == "active":
        assert result["reason_code"] == "PORTAL_UPLOAD_WAIT_FOR_EXPIRY"
        assert (
            publication_feedback(result)["outcome"] == "warning" and not case.http.calls
        )


@pytest.mark.parametrize("failure", ["put", "readback", "race", "interruption"])
def test_replacement_failure_blocks_next_invocation(case, failure, monkeypatch):
    case.http.fail = failure
    if failure == "race":
        case.http.etag = '"changed"'
    if failure == "interruption":
        rename = Path.rename

        def interrupt(path, target):
            if path.name == recovery.PENDING:
                raise OSError("interrupted")
            return rename(path, target)

        monkeypatch.setattr(Path, "rename", interrupt)
    result = case.run()
    assert result["status"] == "BLOCKED" and (case.root / recovery.MARKER).exists()
    assert case.http.calls.count("put") == int(failure in ("put", "readback"))
    before = list(case.http.calls)
    assert case.run("operator")["reason_code"] == "PORTAL_REPLACEMENT_REQUIRES_REVIEW"
    assert case.http.calls == before
    assert "review" in publication_feedback(result)["title"].lower()


def test_tls_diagnostics_never_include_host_or_signed_url(case):
    for name in [recovery.PENDING, recovery.PAYLOAD]:
        (case.root / name).rename(case.root / ("unused-" + name))
    case.http.fail = "put"
    result = case.run()
    assert result["reason_code"] == "PORTAL_UPLOAD_TLS_INTERRUPTED"
    assert (
        result["certificate_verify_codes"] == [20]
        and result["tls_detail"] == "TLS_CERTIFICATE"
    )
    assert case.http.calls == ["head", "prepare", "put"]
    report = (case.root / "last-publication-block.json").read_text()
    assert (case.root / "last-publication-tls.json").read_text() == report
    for private in [
        "PRIVATE_HOST",
        "PRIVATE_SIGNED_URL",
        TOKEN,
        "vercel-blob-signature",
    ]:
        assert private not in report + json.dumps(result)
    assert publication_feedback(result)["outcome"] == "warning"


def test_tls_failure_before_fresh_run_cannot_leave_pending_files(case):
    for name in (recovery.PENDING, recovery.PAYLOAD):
        (case.root / name).rename(case.root / ("unused-" + name))
    case.http.fail = "probe"
    result = case.run("operator")
    assert result["reason_code"] == "PORTAL_TLS_PRECHECK_FAILED"
    assert case.http.calls == ["head"]
    assert not any(
        (case.root / f).exists()
        for f in (recovery.PENDING, recovery.PAYLOAD, recovery.MARKER)
    )
    assert "private connection error" not in json.dumps(result)


@pytest.mark.parametrize("blocked_by", ["year", "space", "signature"])
def test_no_move_when_local_safety_check_fails(case, monkeypatch, blocked_by):
    if blocked_by == "year":
        monkeypatch.setattr(
            recovery,
            "datetime",
            SimpleNamespace(now=lambda tz: datetime(2026, 12, 31, 18, tzinfo=tz)),
        )
    elif blocked_by == "space":
        monkeypatch.setattr(
            recovery.shutil, "disk_usage", lambda _: SimpleNamespace(free=100)
        )
    else:
        ticket = case.pending["direct_upload"]["ticket"]
        case.pending["direct_upload"]["ticket"] = ticket.split(".")[0] + "." + "0" * 64
        write(case.root / recovery.PENDING, case.pending)
    assert case.run()["status"] == "BLOCKED"
    assert (case.root / recovery.PENDING).is_file() and (
        case.root / recovery.PAYLOAD
    ).is_file()
    assert not (case.root / recovery.MARKER).exists()
    assert "prepare" not in case.http.calls
    if blocked_by == "signature":
        assert not case.http.calls


def test_verify_and_unknown_commit_outcome_never_try_fresh_upload(case):
    case.run("verify")
    assert case.http.calls == ["verify"]
    write(case.report, dict(case.failure, network_stage="COMMIT"))
    case.run("scheduled")
    assert case.http.calls == ["verify", "verify"]
    assert (case.root / recovery.PENDING).exists()


def test_actual_r4_two_runs_offline(tmp_path, monkeypatch):
    """If the original pinned office tool is available, exercise its real state machine."""
    tool = (
        Path(__file__).resolve().parents[3]
        / "release-handoff/portal-publication-20261007-r4/tools/publish_portal_snapshot.py"
    )
    if not tool.is_file():
        pytest.skip("Pinned external R4 transport not in source-only checkout")
    monkeypatch.setattr(bridge, "HELPER", tool)
    h = bridge._namespace()

    class Clock(datetime):
        @classmethod
        def now(cls, tz):
            return cls.fromtimestamp(recovery.time.time(), tz)

    h["datetime"] = Clock
    monkeypatch.setattr(recovery, "datetime", Clock)
    h.update(ROOT=tmp_path, APP=tmp_path / "app")
    case = setup_case(tmp_path, h)
    for sub in ("current", "previous", "original", "mirror"):
        (tmp_path / sub).mkdir()
    for name in [recovery.PENDING, recovery.PAYLOAD]:
        (tmp_path / name).rename(tmp_path / ("unused-" + name))
    h["publish"] = partial(
        h["publish"],
        root=tmp_path,
        project=h["APP"],
        source_checker=h["source_identity"],
    )

    def snapshot(runtime):
        data = dict(
            schema_version=2,
            record_count=1,
            published_at=h["datetime"].now(timezone.utc).isoformat(),
            properties=[{}],
        )
        data["checksum"] = hashlib.sha256(
            json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        return data

    h["build_snapshot"] = snapshot
    before = datetime(2026, 12, 15, 1, tzinfo=timezone.utc).timestamp()
    clock = SimpleNamespace(time=lambda: before, monotonic=time.monotonic)
    monkeypatch.setattr(recovery, "time", clock)
    h["time"] = clock
    case.http.fail = "put"
    first = case.run()
    assert first["reason_code"] == "PORTAL_UPLOAD_TLS_INTERRUPTED", first
    pending = h["read_json"](tmp_path / recovery.PENDING)
    case.http.inspection.update(
        candidate_published_at=pending["published_at"],
        expected_compressed_bytes=pending["compressed_bytes"],
    )
    clock.time = lambda: before + 1300
    case.http.fail = None
    case.http.calls.clear()
    result = case.run("operator")
    assert result["status"] == "VERIFIED", result
    assert result["recovered_expired_upload"]
    assert case.http.calls == [
        "head",
        "inspect",
        "health",
        "health",
        "prepare",
        "put",
        "commit",
        "health",
    ]
    assert result["upload_id"] != pending["upload_id"]
    assert (tmp_path / ("expired-" + pending["run_id"]) / recovery.PAYLOAD).is_file()
