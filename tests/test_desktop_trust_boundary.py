from scripts import verify_desktop_trust_boundary as boundary
from scripts.verify_desktop_trust_boundary import (
    verify_distribution,
    verify_pyz_manifest,
    verify_source_boundary,
    verify_spec_boundary,
)


def test_desktop_source_boundary_is_clean():
    assert verify_source_boundary() == []


def test_desktop_spec_boundary_is_clean():
    assert verify_spec_boundary() == []


def test_unused_pillow_math_cannot_enter_desktop(tmp_path, monkeypatch):
    source = tmp_path / "synthetic.py"
    source.write_text(
        "from PIL import ImageMath as math\nimport PIL._imagingmath\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(boundary, "_python_sources", lambda: [source])
    monkeypatch.setattr(boundary, "PROJECT_ROOT", tmp_path)
    errors = verify_source_boundary()
    assert len(errors) == 2
    manifest = tmp_path / "PYZ-00.toc"
    manifest.write_text(
        repr(("PYZ-00.pyz", [("PIL.ImageMath", "math.py", "PYMODULE")])),
        encoding="utf-8",
    )
    assert "PIL.ImageMath" in verify_pyz_manifest(manifest)[0]


def test_frozen_desktop_rejects_native_image_math(monkeypatch, tmp_path):
    from types import SimpleNamespace
    from PyInstaller.archive import readers

    archive = SimpleNamespace(toc={"PIL/_imaging.cp311-win_amd64.pyd": ()})
    monkeypatch.setattr(readers, "CArchiveReader", lambda path: archive)
    exe = tmp_path / "Treasury.exe"
    assert not boundary.verify_frozen_image_modules(exe)
    for member in (r"PIL\_imagingmath.cp311-win_amd64.pyd", "PIL/_imagingmath.so"):
        archive.toc = {member: ()}
        assert boundary.verify_frozen_image_modules(exe)


def test_distribution_rejects_legacy_env_file(tmp_path):
    (tmp_path / ".env").write_text("MTO_DB_PASSWORD=unsafe", encoding="utf-8")

    errors = verify_distribution(tmp_path)

    assert errors
    assert ".env" in errors[0]


def test_distribution_accepts_executable_and_endpoint_config(tmp_path):
    (tmp_path / "Treasury.exe").write_bytes(b"desktop-binary")
    certificates = tmp_path / "certificates"
    certificates.mkdir()
    (certificates / "mto-lan-ca.pem").write_text("public CA", encoding="utf-8")
    (tmp_path / "server_config.json").write_text(
        '{"server_url":"https://127.0.0.1:8001","ca_certificate":"certificates/mto-lan-ca.pem"}',
        encoding="utf-8",
    )

    assert verify_distribution(tmp_path) == []


def test_distribution_rejects_tls_private_key(tmp_path):
    certificates = tmp_path / "certificates"
    certificates.mkdir()
    (certificates / "mto-lan-ca.pem").write_text("public CA", encoding="utf-8")
    (certificates / "server-key.pem").write_text("private key", encoding="utf-8")
    (tmp_path / "server_config.json").write_text(
        '{"server_url":"https://127.0.0.1:8001","ca_certificate":"certificates/mto-lan-ca.pem"}',
        encoding="utf-8",
    )

    errors = verify_distribution(tmp_path)

    assert any("server-key.pem" in error for error in errors)


def test_distribution_rejects_pkcs12_private_key_bundle(tmp_path):
    certificates = tmp_path / "certificates"
    certificates.mkdir()
    (certificates / "mto-lan-ca.pem").write_text("public CA", encoding="utf-8")
    (certificates / "client-identity.p12").write_bytes(b"private key bundle")
    (tmp_path / "server_config.json").write_text(
        '{"server_url":"https://127.0.0.1:8001",'
        '"ca_certificate":"certificates/mto-lan-ca.pem"}',
        encoding="utf-8",
    )

    errors = verify_distribution(tmp_path)

    assert any("client-identity.p12" in error for error in errors)


def test_pyz_manifest_rejects_server_module(tmp_path):
    manifest = tmp_path / "PYZ-00.toc"
    manifest.write_text(
        repr(
            (
                "PYZ-00.pyz",
                [
                    ("api_clients.api_helper", "safe.py", "PYMODULE"),
                    ("backend.database", "unsafe.py", "PYMODULE"),
                ],
            )
        ),
        encoding="utf-8",
    )

    errors = verify_pyz_manifest(manifest)

    assert errors
    assert "backend.database" in errors[0]


def test_pyz_manifest_rejects_server_credential_rotation_module(tmp_path):
    manifest = tmp_path / "PYZ-00.toc"
    manifest.write_text(
        repr(
            (
                "PYZ-00.pyz",
                [
                    ("api_clients.api_helper", "safe.py", "PYMODULE"),
                    (
                        "scripts.rotate_server_credentials",
                        "unsafe.py",
                        "PYMODULE",
                    ),
                ],
            )
        ),
        encoding="utf-8",
    )

    errors = verify_pyz_manifest(manifest)

    assert errors
    assert "scripts.rotate_server_credentials" in errors[0]


def test_pyz_manifest_accepts_client_modules(tmp_path):
    manifest = tmp_path / "PYZ-00.toc"
    manifest.write_text(
        repr(
            (
                "PYZ-00.pyz",
                [
                    ("api_clients.api_helper", "safe.py", "PYMODULE"),
                    ("ui.property", "safe.py", "PYMODULE"),
                ],
            )
        ),
        encoding="utf-8",
    )

    assert verify_pyz_manifest(manifest) == []


def test_pyz_manifest_rejects_mariadb_root_recovery_module(tmp_path):
    manifest = tmp_path / "PYZ-00.toc"
    manifest.write_text(
        repr(
            (
                "PYZ-00.pyz",
                [
                    ("api_clients.api_helper", "safe.py", "PYMODULE"),
                    (
                        "scripts.recover_mariadb_root",
                        "unsafe.py",
                        "PYMODULE",
                    ),
                ],
            )
        ),
        encoding="utf-8",
    )

    errors = verify_pyz_manifest(manifest)

    assert errors
    assert "scripts.recover_mariadb_root" in errors[0]
