"""One-shot recovery for R4 direct uploads, inside the existing publication lock.

No scheduler, database writer or second upload implementation. R4 still builds
and publishes every new snapshot. An uncertain replacement leaves a durable
stop marker, even across process restarts.
"""

import base64
import hashlib
import hmac
import json
import os
import re
import shutil
import ssl
import time
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

MARKER = "portal-recovery-in-progress.json"
PENDING = "pending.json"
PAYLOAD = "pending.snapshot.json.gz"
MANIFEST = (
    "protocol",
    "upload_id",
    "compressed_bytes",
    "expanded_bytes",
    "payload_sha256",
    "expanded_payload_sha256",
    "checksum",
    "record_count",
    "published_at",
)
READBACK = (
    "http_readiness",
    "publication_identity_matches",
    "checksum_readback_verified",
    "expanded_bytes_readback_verified",
)


class Review(Exception):
    """Only fixed codes are returned to callers."""


def require(ok, code="PENDING_PUBLICATION_REQUIRES_REVIEW"):
    if not ok:
        raise Review(code)


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _read(h, path, limit=256_000):
    h["unlinked"](path)
    require(path.is_file() and path.stat().st_size <= limit)
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    require(len(data) <= limit)
    return data


def _write_new(h, path, data):
    h["unlinked"](path)
    with path.open("xb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    require(_read(h, path, len(data)) == data, "RECOVERY_EVIDENCE_WRITE_FAILED")


def _ticket(h, text, token):
    require(
        isinstance(text, str)
        and len(text) < 4096
        and re.fullmatch(r"[A-Za-z0-9_-]+\.[a-f0-9]{64}", text)
    )
    body, mac = text.split(".")
    signed = ("MTO-PORTAL-DIRECT-V1\0" + body).encode()
    expected = hmac.new(token.strip().encode(), signed, hashlib.sha256).hexdigest()
    require(hmac.compare_digest(mac, expected), "PUBLICATION_TICKET_MISMATCH")
    fields = json.loads(
        base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)),
        object_pairs_hook=h["pairs"],
    )
    require(set(fields) == {*MANIFEST, "baseline_etag", "expires_at_ms"})
    etag = fields["baseline_etag"]
    require(
        isinstance(etag, str) and 0 < len(etag) <= 256 and not etag.startswith("W/")
    )
    return fields


def _matches(actual, expected):
    # Reject missing nullable keys and JSON false masquerading as zero.
    return all(
        k in actual and type(actual[k]) is type(v) and actual[k] == v
        for k, v in expected.items()
    )


def _tls_detail(error):
    """Record only fixed categories and numeric OpenSSL validation codes."""
    stack, seen, codes = [error], set(), set()
    kind = "TLS_OTHER"
    while stack and len(seen) < 20:
        item = stack.pop()
        if not isinstance(item, BaseException) or id(item) in seen:
            continue
        seen.add(id(item))
        number = getattr(item, "verify_code", None)
        if type(number) is int and 0 <= number <= 10000:
            codes.add(number)
        if isinstance(item, ssl.SSLCertVerificationError):
            kind = "TLS_CERTIFICATE"
        elif isinstance(item, ssl.SSLError) and kind == "TLS_OTHER":
            if isinstance(item, ssl.SSLEOFError):
                kind = "TLS_CONNECTION_CLOSED"
            elif getattr(item, "reason", None) in (
                "CERTIFICATE_VERIFY_FAILED",
                "UNEXPECTED_EOF_WHILE_READING",
                "TLSV1_ALERT_PROTOCOL_VERSION",
                "TLSV1_ALERT_INTERNAL_ERROR",
                "SSLV3_ALERT_HANDSHAKE_FAILURE",
                "WRONG_VERSION_NUMBER",
            ):
                kind = item.reason
        stack.extend([item.__cause__, item.__context__, getattr(item, "reason", None)])
        stack.extend(item.args)
    return {
        "tls_detail": "TLS_CERTIFICATE" if codes else kind,
        "certificate_verify_codes": sorted(codes),
    }


def _inspect(h, client, token, ticket):
    # Authenticate only to the pinned inspection endpoint, never the signed URL.
    with client.post(
        h["PORTAL"] + "/api/portal-snapshot/inspect",
        json={"ticket": ticket},
        headers={"Authorization": "Bearer " + token},
        timeout=(10, 65),
        allow_redirects=False,
        stream=True,
        verify=True,
    ) as response:
        require(response.status_code == 200, "PUBLICATION_INSPECTION_UNAVAILABLE")
        body = bytearray()
        for block in response.iter_content(4096):
            body.extend(block)
            require(len(body) <= 16_384)
        return json.loads(body, object_pairs_hook=h["pairs"])


def _check_remote(h, client, token, pending, prior, etag):
    require(
        prior["status"] == "VERIFIED"
        and prior["source_commit"] == h["EXPECTED_COMMIT"]
        and all(prior["verification"].get(k) is True for k in READBACK)
        and all(
            re.fullmatch("[a-f0-9]{64}", prior[k])
            for k in ("checksum", "expanded_payload_sha256")
        )
        and prior["expanded_payload_sha256"] != pending["expanded_payload_sha256"]
        and h["instant"](prior["published_at"]) < h["instant"](pending["published_at"])
    )
    data = _inspect(h, client, token, pending["direct_upload"]["ticket"])
    fingerprint = _sha(etag.encode())[:16]
    require(
        _matches(
            data,
            {
                "ok": True,
                "read_only": True,
                "report_type": "MTO_PRIVATE_PUBLICATION_INSPECTION",
                "commit_revision": h["COMMIT_REVISION"],
                "code": "TICKET_EXPIRED",
                "expired": True,
                "record_count": pending["record_count"],
                "candidate_published_at": pending["published_at"],
                "expected_compressed_bytes": pending["compressed_bytes"],
                "current_record_count": prior["record_count"],
                "current_expanded_payload_sha256": prior["expanded_payload_sha256"],
                "current_bytes_match_candidate": False,
                "head_etag_matches_ticket": True,
                "head_etag_fingerprint": fingerprint,
                "ticket_etag_fingerprint": fingerprint,
                "staging_absent_confirmed": True,
                "staged_present": False,
                "staged_actual_bytes": 0,
                "staged_reported_bytes": None,
                "staged_payload_hash_matches": False,
                "staged_expanded_integrity_matches": False,
                "payload_validation_code": None,
            },
        )
        and h["instant"](data["current_published_at"])
        == h["instant"](prior["published_at"]),
        "PUBLICATION_INSPECTION_REQUIRES_REVIEW",
    )
    health = h["read_health"](client)
    capability = health["publication_protocol"]
    # Stale *age* is acceptable only for identifying the unchanged old copy.
    require(
        (
            (health["ok"] is True and health["status"] == "ready")
            or (health["ok"] is False and health["status"] == "stale")
        )
        and _matches(
            capability,
            {
                "name": h["PROTOCOL"],
                "commit_revision": h["COMMIT_REVISION"],
                "max_compressed_bytes": h["MAX_COMPRESSED"],
                "max_expanded_bytes": h["MAX_EXPANDED"],
            },
        )
        and _matches(
            health,
            {
                k: prior[k]
                for k in ("record_count", "checksum", "expanded_payload_sha256")
            },
        )
        and h["instant"](health["published_at"]) == h["instant"](prior["published_at"]),
        "PREVIOUS_VERIFIED_WEBSITE_CHANGED",
    )


def _preserve(h, inputs, run):
    root = h["ROOT"]
    # Do not retire pending evidence when R4 cannot even begin a publication.
    require(
        shutil.disk_usage(root).free >= 2 * 1024**3 + len(inputs[root / PAYLOAD]),
        "INSUFFICIENT_FREE_DISK",
    )
    now = datetime.now(timezone.utc)
    require(
        now.year == now.astimezone(timezone(timedelta(hours=8))).year,
        "YEAR_BOUNDARY_REVIEW_REQUIRED",
    )
    archive = root / ("expired-" + run)
    h["unlinked"](archive)
    archive.mkdir()  # Never reuse or overwrite an earlier recovery.
    proof = json.dumps(
        {
            "status": "EXPIRED_TLS_ATTEMPT_CONFIRMED_ABSENT",
            "run_id": run,
            "time_utc": now.isoformat(),
            "source_commit": h["EXPECTED_COMMIT"],
            "sha256": {path.name: _sha(data) for path, data in inputs.items()},
            "replacement_limit": 1,
        },
        sort_keys=True,
    ).encode()
    for path, data in inputs.items():
        _write_new(h, archive / ("original-" + path.name), data)
    _write_new(h, archive / "inspection.json", proof)
    h["source_identity"](h["APP"])
    for path, data in inputs.items():
        require(_read(h, path, len(data)) == data, "RECOVERY_EVIDENCE_CHANGED")
    # Write-ahead stop marker. Neither a crash nor a failed replacement can
    # become another automatic publication on the following scheduled run.
    _write_new(h, root / MARKER, proof)
    for name in (PAYLOAD, PENDING):
        path, target = root / name, archive / name
        h["unlinked"](target)
        original = inputs[path]
        require(not target.exists() and _read(h, path, len(original)) == original)
        path.rename(target)  # Same protected volume; Windows refuses overwrites.
        require(_read(h, target, len(original)) == original)
    return archive


def _recover(h, client, config, state, inputs, pending, fingerprint):
    root = h["ROOT"]
    run = pending["run_id"]
    require(re.fullmatch(r"publish-[0-9]{8}T[0-9]{6}Z-[a-f0-9]{8}", run))
    report = root / "runs" / run / "publication-report.json"
    inputs[report] = _read(h, report)
    failure = json.loads(inputs[report], object_pairs_hook=h["pairs"])
    if (
        failure.get("network_stage") != "DIRECT_UPLOAD"
        or failure.get("connection_category") != "TLS_VALIDATION"
    ):
        # A lost commit response must use R4's existing readback path, not a retry.
        return None
    require(
        _matches(
            failure,
            {
                "run_id": run,
                "source_commit": h["EXPECTED_COMMIT"],
                "tools_revision": h["TOOLS_REVISION"],
                "report_type": "MTO_PUBLIC_PORTAL_PUBLICATION",
                "status": "BLOCKED",
                "reason_code": "PUBLICATION_ERROR",
                "uploaded": False,
                "direct_upload_may_have_completed": True,
            },
        )
        and failure["mode"] in ("scheduled", "operator")
        and failure.get("publication_may_have_completed") is None
        and _matches(
            pending,
            {
                "protocol": h["PROTOCOL"],
                "tools_revision": h["TOOLS_REVISION"],
                "upload_ack_verified": False,
                "configuration_fingerprint": fingerprint,
            },
        )
        and pending["mirror_directory"] == state["mirror_directory"]
    )
    token = str(config.PORTAL_PUBLISH_TOKEN)
    direct = pending["direct_upload"]
    ticket = _ticket(h, direct["ticket"], token)
    require(
        _matches(ticket, {k: pending[k] for k in MANIFEST})
        and type(ticket["expires_at_ms"]) is int
        and ticket["expires_at_ms"] == direct["expires_at_ms"]
    )
    h["approved_upload_url"](direct["upload_url"], pending["upload_id"])
    require(
        ticket["expires_at_ms"] <= time.time() * 1000, "PORTAL_UPLOAD_WAIT_FOR_EXPIRY"
    )
    inputs[root / PAYLOAD] = _read(h, root / PAYLOAD, h["MAX_COMPRESSED"])
    h["checked_payload"](pending, inputs[root / PAYLOAD])
    _probe(client)
    _check_remote(
        h, client, token, pending, state["last_verified"], ticket["baseline_etag"]
    )
    archive = _preserve(h, inputs, run)
    return archive, ticket["baseline_etag"]


def _probe(client):
    # TLS only. No bearer credential, ticket, file path or signed URL.
    with client.head(
        "https://vercel.com/",
        timeout=(5, 10),
        allow_redirects=False,
        verify=True,
        stream=True,
    ) as response:
        require(200 <= response.status_code < 400, "UPLOAD_HOST_UNAVAILABLE")


class PublicationSession:
    """Use R4's loader interface to observe failures without logging request data."""

    def __init__(self, client, h, config, recovery):
        self.client, self.h = client, h
        self.config, self.recovery = config, recovery
        self.details = {}
        self.sent = False

    def close(self):
        self.client.close()

    def get(self, *args, **kwargs):
        return self.client.get(*args, **kwargs)

    def post(self, url, **kwargs):
        response = self.client.post(url, **kwargs)
        if (
            self.recovery
            and url == self.h["PREPARE_ENDPOINT"]
            and response.status_code == 200
        ):
            # Bind the new conditional commit to the inspected storage version.
            # If a different publisher won the race, stop *before* a new PUT.
            require(len(response.content) <= 16384)
            ticket = _ticket(
                self.h, response.json()["ticket"], str(self.config.PORTAL_PUBLISH_TOKEN)
            )
            require(
                ticket["baseline_etag"] == self.recovery[1]
                and _matches(ticket, kwargs["json"]),
                "PREVIOUS_VERIFIED_WEBSITE_CHANGED",
            )
        return response

    def put(self, *args, **kwargs):
        require(not self.sent, "REPEATED_UPLOAD_BLOCKED")
        self.sent = True
        try:
            return self.client.put(*args, **kwargs)
        except Exception as error:
            if self.h["connection_category"](error) == "TLS_VALIDATION":
                self.details = _tls_detail(error)
            raise


def _execute(h, mode, client, runtime, version, revision):
    root, config = h["ROOT"], runtime[0]
    inputs = {
        root / name: _read(h, root / name)
        for name in ("owner.json", "publisher-state.json")
    }
    owner = json.loads(inputs[root / "owner.json"], object_pairs_hook=h["pairs"])
    state = json.loads(
        inputs[root / "publisher-state.json"], object_pairs_hook=h["pairs"]
    )
    fingerprint = h["fingerprint"](config)
    require(
        owner["owner"] == h["OWNER"]
        and _matches(
            state,
            {
                "owner": h["OWNER"],
                "approved_source_commit": h["EXPECTED_COMMIT"],
                "approved_product_version": version,
                "approved_bridge_revision": revision,
                "schedule_approved": True,
                "scheduled_tools_revision": h["TOOLS_REVISION"],
                "configuration_fingerprint": fingerprint,
            },
        ),
        "SCHEDULE_OR_SYSTEM_CONFIGURATION_NOT_APPROVED",
    )
    recovery = None
    for name in (PENDING, PAYLOAD):
        h["unlinked"](root / name)
    require((root / PENDING).exists() == (root / PAYLOAD).exists())
    if (root / PENDING).exists():
        inputs[root / PENDING] = _read(h, root / PENDING)
        pending = json.loads(inputs[root / PENDING], object_pairs_hook=h["pairs"])
        recovery = _recover(h, client, config, state, inputs, pending, fingerprint)
        if not recovery:
            # Already uploaded or ambiguous: R4 can confirm it, never resubmit.
            return h["publish"]("verify")
    else:
        _probe(client)

    session = PublicationSession(client, h, config, recovery)

    def loader(_project):
        return (*runtime[:-1], SimpleNamespace(Session=lambda: session))

    result = h["publish"](mode, loader=loader)
    result.update(session.details)
    if recovery:
        archive, _ = recovery
        result["expired_attempt_preserved"] = True
        if not (
            session.sent
            and result.get("status") == "VERIFIED"
            and result.get("uploaded") is True
            and all(
                result.get("verification", {}).get(k) is True
                for k in (*READBACK, "upload_ack_verified")
            )
            and not (root / PENDING).exists()
            and not (root / PAYLOAD).exists()
        ):
            result.update(
                status="BLOCKED", reason_code="PORTAL_REPLACEMENT_REQUIRES_REVIEW"
            )
            return result
        marker = root / MARKER
        require(_read(h, marker) == _read(h, archive / "inspection.json"))
        _write_new(
            h,
            archive / "replacement.json",
            json.dumps(
                {
                    "status": "VERIFIED",
                    "run_id": result["run_id"],
                    "published_at": result["published_at"],
                    "checksum": result["checksum"],
                    "expanded_payload_sha256": result["expanded_payload_sha256"],
                    "verified_at_utc": datetime.now(timezone.utc).isoformat(),
                },
                sort_keys=True,
            ).encode(),
        )
        complete = archive / "replacement-verified.json"
        h["unlinked"](complete)
        require(not complete.exists())
        marker.rename(complete)
        result["recovered_expired_upload"] = True
    elif (
        result.get("network_stage") == "DIRECT_UPLOAD"
        and result.get("connection_category") == "TLS_VALIDATION"
    ):
        result["reason_code"] = "PORTAL_UPLOAD_TLS_INTERRUPTED"
    return result


def publish(h, mode, version, revision):
    """Call only under R4's shared publication lock in the isolated child."""
    root = h["ROOT"]
    h["unlinked"](root / MARKER)
    if (root / MARKER).exists():
        return {
            "status": "BLOCKED",
            "reason_code": "PORTAL_REPLACEMENT_REQUIRES_REVIEW",
            "uploaded": False,
        }
    if mode == "verify":
        return h["publish"]("verify")
    require(mode in ("operator", "scheduled"))
    h["source_identity"](h["APP"])
    runtime = h["load_runtime"](h["APP"])
    try:
        with runtime[-1].Session() as client:
            client.trust_env = False
            result = _execute(h, mode, client, runtime, version, revision)
    except Exception as error:
        category = h["connection_category"](error)
        code = (
            str(error)
            if isinstance(error, Review)
            else "PORTAL_PRECHECK_REQUIRES_REVIEW"
        )
        if (root / MARKER).exists():
            code = "PORTAL_REPLACEMENT_REQUIRES_REVIEW"
        result = {
            "status": "BLOCKED",
            "reason_code": code,
            "uploaded": False,
            "network_stage": (
                "RECOVERY_CHECK"
                if (root / PENDING).exists()
                else "PUBLICATION_PRECHECK"
            ),
        }
        if category == "TLS_VALIDATION":
            result.update(connection_category=category, **_tls_detail(error))
            if not (root / MARKER).exists():
                result["reason_code"] = "PORTAL_TLS_PRECHECK_FAILED"
    if result.get("status") == "BLOCKED":
        # Persist only safe diagnostics for unattended SYSTEM runs.
        diagnostic = {
            k: result[k]
            for k in (
                "reason_code",
                "network_stage",
                "connection_category",
                "tls_detail",
                "certificate_verify_codes",
            )
            if k in result
        }
        diagnostic.update(
            mode=mode, checked_at_utc=datetime.now(timezone.utc).isoformat()
        )
        h["atomic_json"](root / "last-publication-block.json", diagnostic)
        if "tls_detail" in diagnostic:
            # Later health/expiry checks must not hide the original TLS cause.
            h["atomic_json"](root / "last-publication-tls.json", diagnostic)
    return result
