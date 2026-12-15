"""Release orchestration contracts and isolated PowerShell function tests.

Never invoke the full workflow here: all production commands are mocked or
tested as fail-closed functions extracted through the PowerShell parser.
"""

import json
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "run_release_workflow.ps1"
POWERSHELL = shutil.which("powershell.exe") or shutil.which("pwsh")


def ps_literal(value):
    return "'" + str(value).replace("'", "''") + "'"


def invoke_functions(code):
    if not POWERSHELL:
        pytest.skip("PowerShell function tests require a PowerShell runtime")
    preamble = f"""
    $ErrorActionPreference='Stop'
    $tokens=$null; $errors=$null
    $ast=[System.Management.Automation.Language.Parser]::ParseFile({ps_literal(SCRIPT)},[ref]$tokens,[ref]$errors)
    if($errors.Count){{throw ($errors | Out-String)}}
    foreach($definition in $ast.FindAll({{param($node) $node -is [System.Management.Automation.Language.FunctionDefinitionAst]}},$false)){{
        Invoke-Expression $definition.Extent.Text
    }}
    """
    return subprocess.run(
        [POWERSHELL, "-NoProfile", "-NonInteractive", "-Command", preamble + code],
        capture_output=True,
        text=True,
        timeout=20,
    )


def test_workflow_retains_existing_updater_and_every_required_gate():
    source = SCRIPT.read_text(encoding="utf-8")
    for token in (
        "scripts\\apply_immutable_release.ps1",
        "scripts.phase4_reliability_preflight",
        "scripts.phase5_audit_observability_preflight",
        "--require-live-event",
        "scripts.phase6_financial_reconciliation_preflight",
        "scripts.capture_remediation_baseline",
        "--compare-to",
        "scripts.phase9_production_readiness_certification",
        "scripts.check_api_readiness",
        "'pip', 'check'",
        "Invoke-OperationsSmoke",
        "Read-ManualAcceptance",
        "Read-Host",
        "READY_FOR_MANUAL_ACCEPTANCE",
        "baseline_sha256",
        "FileShare]::None",
    ):
        assert token in source
    assert "git reset" not in source.lower()
    assert "reset', '--hard" not in source
    assert "Remove-Item" not in source
    assert (
        "APPLY UNSIGNED INTERNAL-ONLY" not in source
    )  # approval belongs to the existing updater


def test_preparation_is_before_activation_and_finalize_is_separate():
    source = SCRIPT.read_text(encoding="utf-8")
    assert source.index("Invoke-Gate 'backup'") < source.index(
        "Invoke-Gate 'baseline-before'"
    )
    assert source.index("Invoke-Gate 'baseline-before'") < source.index(
        "'System32\\WindowsPowerShell\\v1.0\\powershell.exe') $updaterArguments"
    )
    assert source.index("if ($Stage -eq 'Finalize')") < source.index(
        "@(Read-ManualAcceptance $ReleaseTag)"
    )
    assert (
        "No evidence will be overwritten" in source
        or "no evidence will be overwritten" in source
    )
    assert "'checks-'" in source
    assert "Join-Path $script:GateDirectory ($Name + '.json')" in source
    assert "activation_completed = $false" in source
    assert "$script:WorkflowState.activation_completed = $true" in source


def test_script_parses_in_windows_powershell():
    result = invoke_functions("Write-Output 'PARSE PASS'")
    assert result.returncode == 0, result.stderr
    assert "PARSE PASS" in result.stdout


@pytest.mark.skipif(os.name != "nt", reason="R4 uses Windows msvcrt byte-range locks")
def test_activation_mutex_blocks_r4_publisher_and_releases_afterward(tmp_path):
    (tmp_path / "owner.json").write_text(
        json.dumps({"owner": "MTO_PORTAL_PUBLICATION_20261007"})
    )
    lock_path = tmp_path / "publisher.lock"
    lock_path.write_bytes(b"0")
    probe = """import msvcrt,sys
with open(sys.argv[1],'r+b') as handle:
    try:
        msvcrt.locking(handle.fileno(),msvcrt.LK_NBLCK,1)
    except OSError:
        print('MUTEX:BLOCKED')
    else:
        msvcrt.locking(handle.fileno(),msvcrt.LK_UNLCK,1)
        print('MUTEX:FREE')
"""
    result = invoke_functions(f"""
        function Assert-NoLinkedPath {{param($Path)}}
        function Assert-ProtectedEvidenceRoot {{param($Path)}}
        $held=Enter-PortalPublisherMaintenanceLock {ps_literal(tmp_path)}
        try {{ & {ps_literal(sys.executable)} -c {ps_literal(probe)} {ps_literal(lock_path)} }}
        finally {{ $held.Unlock(0,1);$held.Dispose() }}
        & {ps_literal(sys.executable)} -c {ps_literal(probe)} {ps_literal(lock_path)}
    """)
    assert result.returncode == 0, result.stderr
    assert result.stdout.count("MUTEX:BLOCKED") == 1
    assert result.stdout.count("MUTEX:FREE") == 1


@pytest.mark.parametrize(
    "pending",
    ["pending.json", "pending.snapshot.json.gz", "portal-recovery-in-progress.json"],
)
def test_activation_mutex_rejects_pending_evidence_and_checks_under_lock(
    tmp_path, pending
):
    (tmp_path / "owner.json").write_text(
        json.dumps({"owner": "MTO_PORTAL_PUBLICATION_20261007"})
    )
    (tmp_path / "publisher.lock").write_bytes(b"0")
    (tmp_path / pending).write_text("{}")
    result = invoke_functions(f"""
        function Assert-NoLinkedPath {{param($Path)}}
        function Assert-ProtectedEvidenceRoot {{param($Path)}}
        $held=Enter-PortalPublisherMaintenanceLock {ps_literal(tmp_path)}
        Write-Output 'WRONG PASS'
    """)
    assert result.returncode != 0
    assert "Pending portal publication requires review" in result.stderr
    assert "WRONG PASS" not in result.stdout
    text = SCRIPT.read_text(encoding="utf-8")
    body = text.split("function Enter-PortalPublisherMaintenanceLock", 1)[1].split(
        "function Invoke-PostChecks", 1
    )[0]
    assert body.index("$stream.Lock(0,1)") < body.index(
        "Test-Path -LiteralPath $pendingPath"
    )


def test_workflow_sha256_matches_python_without_cmdlet_autoload(tmp_path):
    sample = tmp_path / "hash sample.bin"
    sample.write_bytes(b"Known SHA256 test material, not a production secret.")
    result = invoke_functions(f"Get-WorkflowSha256 {ps_literal(sample)}")
    assert result.returncode == 0, result.stderr
    assert (
        result.stdout.strip() == hashlib.sha256(sample.read_bytes()).hexdigest().upper()
    )


def test_native_nonzero_exit_is_not_ignored():
    result = invoke_functions(
        f"Invoke-CheckedNative {ps_literal(POWERSHELL)} @('-NoProfile','-Command','exit 9'); Write-Output 'WRONG PASS'"
    )
    assert result.returncode != 0
    assert "WRONG PASS" not in result.stdout


@pytest.mark.parametrize("final", [False, True])
def test_certification_arguments_do_not_auto_attest_manual_checks(final):
    result = invoke_functions(f"""
        $script:ResolvedDistribution='C:\\approved-package'; $script:ResolvedRisk='C:\\approved-risk.json'
        $InternalOnlyUnsignedRisk=$true
        @(Get-CertificationArguments ${str(final).lower()} 'test-output.json') | ConvertTo-Json -Compress
    """)
    assert result.returncode == 0, result.stderr
    arguments = json.loads(result.stdout)
    assert ("--final" if final else "--preflight") in arguments
    assert "internal-municipal" in arguments
    assert not any(argument.startswith("--confirm-") for argument in arguments)


def test_manual_acceptance_requires_each_of_four_explicit_answers():
    result = invoke_functions("""
        $script:answers=0
        function Read-Host {param($Prompt) $script:answers++; return 'ACCEPT v2.1.99'}
        $flags=@(Read-ManualAcceptance 'v2.1.99')
        [pscustomobject]@{Answers=$script:answers; Flags=$flags} | ConvertTo-Json -Compress
    """)
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout.strip().splitlines()[-1])
    assert payload["Answers"] == 4
    assert len(payload["Flags"]) == 4
    assert "--confirm-isolated-restore-drill" in payload["Flags"]


def test_manual_acceptance_stops_on_missing_answer():
    result = invoke_functions("""
        function Read-Host {param($Prompt) return ''}
        Read-ManualAcceptance 'v2.1.99'; Write-Output 'WRONG PASS'
    """)
    assert result.returncode != 0
    assert "WRONG PASS" not in result.stdout


@pytest.mark.parametrize(
    "field,value",
    [
        ("activation_completed", False),
        ("expected_commit", "0" * 40),
        ("manifest_sha256", "changed"),
        ("risk_sha256", "changed"),
        ("internal_only", False),
        ("distribution", "C:\\wrong-package"),
    ],
)
def test_resume_rejects_changed_identity_or_incomplete_activation(field, value):
    state = {
        "format_version": 1,
        "release_tag": "v2.1.99",
        "expected_commit": "a" * 40,
        "previous_commit": "b" * 40,
        "project_root": "C:\\mto",
        "distribution": "C:\\package",
        "internal_only": True,
        "risk_sha256": "risk",
        "manifest_sha256": "manifest",
        "activation_completed": True,
    }
    state[field] = value
    result = invoke_functions(f"""
        $state={ps_literal(json.dumps(state))} | ConvertFrom-Json
        Assert-ResumeState $state 'v2.1.99' '{'a' * 40}' '{'b' * 40}' 'C:\\mto' 'C:\\package' $true 'risk' 'manifest'
        Write-Output 'WRONG PASS'
    """)
    assert result.returncode != 0
    assert "WRONG PASS" not in result.stdout


def test_operations_failure_stops_remaining_postchecks(tmp_path):
    result = invoke_functions(f"""
        $script:ResolvedProject='C:\\mto'; $script:ResolvedDistribution='C:\\package'; $script:Python='C:\\mto\\venv\\Scripts\\python.exe'
        $script:RunDirectory={ps_literal(tmp_path)}; $script:WorkflowState=[ordered]@{{current_step=''; last_check_directory=''}}; $script:StatePath='unused'
        $ExpectedCommit='{'a' * 40}'; $ReleaseTag='v2.1.99'
        function Assert-Checkout {{param($Root,$Commit)}}
        function Assert-ReleaseIdentity {{param($Tag,$Commit,$Package)}}
        function Write-WorkflowState {{param($State,$Path)}}
        function Invoke-Gate {{param($Name,$Arguments) Write-Output ('GATE:'+ $Name)}}
        function Invoke-OperationsSmoke {{param($Root,$PythonPath) throw 'mock operations failure'}}
        Invoke-PostChecks
    """)
    assert result.returncode != 0
    assert "GATE:api-readiness" in result.stdout
    assert "GATE:production-preflight" not in result.stdout
    assert "GATE:financial-compare" not in result.stdout


def test_gate_failure_is_retained_and_not_marked_pass(tmp_path):
    result = invoke_functions(f"""
        $script:Python={ps_literal(POWERSHELL)}; $script:GateDirectory={ps_literal(tmp_path)}
        $script:WorkflowState=[ordered]@{{current_step=''}}; $script:StatePath='unused'
        function Write-WorkflowState {{param($State,$Path)}}
        Invoke-Gate 'failed-test' @('-NoProfile','-Command','Write-Output evidence; exit 2')
    """)
    assert result.returncode != 0
    assert "failed-test: PASS" not in result.stdout
    retained = (tmp_path / "failed-test.log").read_bytes()
    # Windows PowerShell 5 redirects UTF-16; PowerShell 7 redirects UTF-8.
    encoding = (
        "utf-16" if retained.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
    )
    assert "evidence" in retained.decode(encoding)


@pytest.mark.parametrize(
    "task_result,health,age,future,expected,error",
    [
        (0, "PASS", 0, 0, True, ""),
        (2, "PASS", 0, 0, False, "Operations check failed with result 2"),
        (0, "FAIL", 0, 0, False, "Fresh operations-health report did not pass"),
        (0, "PASS", 300, 0, False, "A fresh operations-health report was not found"),
        (0, "PASS", 0, 300, False, "Fresh operations-health report did not pass"),
    ],
)
def test_operations_requires_successful_new_run_and_fresh_passing_report(
    tmp_path, task_result, health, age, future, expected, error
):
    # The mocked scheduler uses host-native absolute paths, so Linux pwsh
    # exercises the same identity checks instead of failing on Windows syntax.
    mock_python = tmp_path / "venv" / "Scripts" / "python.exe"
    result = invoke_functions(f"""
        $script:taskStarted=$false
        function Get-ScheduledTask {{param($TaskName,$ErrorAction)
            return [pscustomobject]@{{State='Ready'; Actions=@([pscustomobject]@{{
                Execute={ps_literal(mock_python)}; Arguments='-m scripts.run_operations_health_check --retention-days 400'; WorkingDirectory={ps_literal(tmp_path)}
            }})}}
        }}
        function Get-ScheduledTaskInfo {{param($TaskName)
            $last=if($script:taskStarted){{[datetime]::Now}}else{{[datetime]::Now.AddMinutes(-5)}}
            return [pscustomobject]@{{LastRunTime=$last; LastTaskResult={task_result}}}
        }}
        function Start-ScheduledTask {{param($TaskName) $script:taskStarted=$true}}
        function Start-Sleep {{param($Seconds)}}
        function Get-ChildItem {{param($LiteralPath,$Filter,[switch]$File)
            return [pscustomobject]@{{FullName='synthetic-report.json'; LastWriteTimeUtc=[datetime]::UtcNow.AddSeconds(1-{age})}}
        }}
        function Get-Content {{param($LiteralPath,[switch]$Raw)
            return (@{{report_type='MTO_OPERATIONS_HEALTH'; status='{health}'; timestamp_utc=[datetime]::UtcNow.AddSeconds(1-{age}+{future}).ToString('o')}} | ConvertTo-Json)
        }}
        Invoke-OperationsSmoke {ps_literal(tmp_path)} {ps_literal(mock_python)}
    """)
    assert (result.returncode == 0) is expected, result.stderr
    assert ("operations-smoke: PASS" in result.stdout) is expected
    if error:
        assert error in result.stderr
