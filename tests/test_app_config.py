import sys

import pytest

from app_config import configure_app


def test_configure_app_defaults(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["app.py", "--data-directory", "test_data"])

    config = configure_app()

    assert config.trusted_pvsm_directory is None
    assert config.devtools_enabled is True
    assert "--hot-reload" in sys.argv


def test_configure_app_no_devtools(monkeypatch):
    monkeypatch.setattr(
        sys,
        "argv",
        ["app.py", "--no-devtools"],
    )

    config = configure_app()

    assert config.devtools_enabled is False
    assert "--hot-reload" not in sys.argv


def test_configure_app_hide_experimental_filters(monkeypatch):
    monkeypatch.setattr(
        sys,
        "argv",
        ["app.py", "--hide-experimental-filters", "--no-devtools"],
    )

    config = configure_app()

    assert config.show_experimental_filters is False


@pytest.mark.parametrize("absolute", [True, False])
def test_configure_trusted_directory(monkeypatch, tmp_path, absolute):
    scenes = tmp_path / "scenes"
    scenes.mkdir()
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "app.py",
            "--no-devtools",
            "--data-directory",
            str(tmp_path),
            "--trusted-pvsm-directory",
            str(scenes) if absolute else "scenes",
        ],
    )
    assert configure_app().trusted_pvsm_directory == str(scenes.resolve())


@pytest.mark.parametrize("path", ["missing", "..", "link", "file"])
def test_reject_invalid_trusted_directory(monkeypatch, tmp_path, path):
    (tmp_path / "link").symlink_to(tmp_path.parent, target_is_directory=True)
    (tmp_path / "file").touch()
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "app.py",
            "--no-devtools",
            "--data-directory",
            str(tmp_path),
            "--trusted-pvsm-directory",
            path,
        ],
    )
    with pytest.raises(SystemExit) as exc:
        configure_app()
    assert exc.value.code == 2
