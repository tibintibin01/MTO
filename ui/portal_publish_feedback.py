"""Pure publication-result presentation: an upload acknowledgment is not proof."""

_INTERRUPTIONS = {
    "PORTAL_TLS_PRECHECK_FAILED": "The secure connection check failed. The next scheduled run will check again.",
    "UPLOAD_HOST_UNAVAILABLE": "The upload service is unavailable. The next scheduled run will check again.",
    "PORTAL_UPLOAD_TLS_INTERRUPTED": "The secure connection was interrupted. The next scheduled run will check whether a fresh publication is safe.",
    "PORTAL_UPLOAD_WAIT_FOR_EXPIRY": "The earlier upload is still within its time limit. Leave it for the next scheduled check.",
}
_REVIEWS = {
    "PORTAL_REPLACEMENT_REQUIRES_REVIEW": "A recovery was interrupted or its result could not be confirmed. Automatic replacement is paused.",
    "PREVIOUS_VERIFIED_WEBSITE_CHANGED": "The website no longer matches the last verified publication.",
    "PUBLICATION_INSPECTION_REQUIRES_REVIEW": "The website could not confirm that the earlier upload is absent.",
    "PUBLICATION_INSPECTION_UNAVAILABLE": "The previous upload could not be checked with the website.",
    "HOSTED_PUBLICATION_NOT_CONFIRMED": "The website could not confirm the earlier publication.",
    "PENDING_PUBLICATION_REQUIRES_REVIEW": "The earlier publication needs review before it can be replaced.",
    "PORTAL_PRECHECK_REQUIRES_REVIEW": "Publication checks could not finish.",
}


def publication_feedback(result):
    verified = result.get("verification") or {}
    success = (
        result.get("status") == "VERIFIED"
        and verified.get("http_readiness") is True
        and verified.get("publication_identity_matches") is True
        and verified.get("checksum_readback_verified") is True
        and verified.get("expanded_bytes_readback_verified") is True
    )
    if success:
        records = int(result.get("record_count") or 0)
        checksum = str(result.get("checksum") or "")[:12]
        recovered = result.get("recovered_expired_upload") is True
        return {
            "outcome": "success",
            "accent": "#10b981",
            "title": (
                "Website Publication Recovered and Verified"
                if recovered
                else "Website Publication Verified"
            ),
            "status_text": f"Portal publish: verified | {records:,} records | checksum {checksum}",
            "detail": f"The website checksum and exact snapshot bytes were verified.\n\nRecords: {records:,}\nChecksum: {checksum}\nPublished: {result.get('published_at') or 'Unknown'}",
        }
    code = result.get("reason_code")
    if isinstance(code, str) and (code in _INTERRUPTIONS or code in _REVIEWS):
        review = code in _REVIEWS
        message = _REVIEWS[code] if review else _INTERRUPTIONS[code]
        action = (
            "Ask the administrator to review the saved publication records."
            if review
            else "No action is needed right now."
        )
        return {
            "outcome": "error" if review else "warning",
            "accent": "#ef4444" if review else "#f59e0b",
            "title": (
                "Portal Publication Needs Review" if review else "Portal Update Delayed"
            ),
            "status_text": (
                "Portal publish: review required"
                if review
                else "Portal publish: awaiting scheduled check"
            ),
            "detail": f"{message}\n\n{action} Do not click Publish again. No billing repair or restore is needed.\n\nReference: {code}",
        }
    if result.get("uploaded") is True or result.get("status") == "uploaded":
        return {
            "outcome": "warning",
            "accent": "#f59e0b",
            "title": "Upload Not Yet Verified",
            "status_text": "Portal publish: upload acknowledged; verification required",
            "detail": "An upload was acknowledged, but hosted checksum and exact-byte verification were not confirmed.\n\nDo not submit another upload. Ask the administrator to review the saved publication evidence.",
        }
    return {
        "outcome": "error",
        "accent": "#ef4444",
        "title": "Portal Publication Blocked",
        "status_text": "Portal publish: blocked; existing website data retained",
        "detail": f"Publication was not verified. Keep the existing evidence; do not repeatedly click Publish.\n\nReason: {result.get('reason_code') or 'PUBLICATION_NOT_VERIFIED'}\nStage: {result.get('network_stage') or 'approval / connectivity check'}\n\nNo billing repair or restore is needed for an upload error.",
    }
