"""Bildirim katmanının Windows, macOS ve Linux dallarını doğrulayan testler."""

from pathlib import Path

import pytest

from src import notifier as notifier_module
from src.notifier import LocalNotifier

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def recorder(monkeypatch):
    """platform/shutil/subprocess çağrılarını sahteleyip komutları kaydeder."""
    calls = {"run": [], "popen": []}

    def _setup(system: str, available=("notify-send", "paplay", "afplay", "osascript")):
        monkeypatch.setattr(notifier_module.platform, "system", lambda: system)
        monkeypatch.setattr(
            notifier_module.shutil, "which",
            lambda name: f"/usr/bin/{name}" if name in available else None,
        )
        monkeypatch.setattr(
            notifier_module.subprocess, "run",
            lambda cmd, **kw: calls["run"].append(cmd),
        )
        monkeypatch.setattr(
            notifier_module.subprocess, "Popen",
            lambda cmd, **kw: calls["popen"].append(cmd),
        )
        return calls

    return _setup


def test_macos_uses_notification_center(recorder):
    calls = recorder("Darwin")
    LocalNotifier(alert_mode="visual").notify("Duruş Uyarısı", "Lütfen dik oturun.")

    assert len(calls["run"]) == 1
    cmd = calls["run"][0]
    assert cmd[0] == "osascript"
    # Başlık ve metin argüman olarak geçmeli; betiğe gömülmemeli (tırnak kaçışı sorunu olmaz)
    assert cmd[-2:] == ["Lütfen dik oturun.", "Duruş Uyarısı"]
    assert "display notification" in " ".join(cmd)


def test_macos_audio_uses_afplay(recorder):
    calls = recorder("Darwin")
    LocalNotifier(alert_mode="audio").notify("Duruş Uyarısı", "Mola verin.")

    assert calls["popen"] and calls["popen"][0][0] == "afplay"


def test_linux_uses_notify_send(recorder):
    calls = recorder("Linux")
    LocalNotifier(alert_mode="visual").notify("Duruş Uyarısı", "Lütfen dik oturun.")

    assert calls["run"] and calls["run"][0][0] == "notify-send"


def test_windows_uses_powershell_balloon(recorder):
    calls = recorder("Windows", available=())
    LocalNotifier(alert_mode="visual").notify("Duruş Uyarısı", "Lütfen dik oturun.")

    assert calls["run"] and calls["run"][0][0] == "powershell"


def test_tray_callback_wins_over_platform_commands(recorder):
    """Arayüz açıkken bildirim sistem tepsisinden gider; harici komut çalıştırılmaz."""
    calls = recorder("Darwin")
    seen = []
    LocalNotifier(alert_mode="visual", tray_callback=lambda t, m: seen.append((t, m))).notify(
        "Duruş Uyarısı", "Lütfen dik oturun."
    )

    assert seen == [("Duruş Uyarısı", "Lütfen dik oturun.")]
    assert calls["run"] == []


def test_unix_build_script_exists_and_is_executable_shell():
    script = ROOT / "scripts" / "build_unix.sh"
    assert script.exists()
    text = script.read_text(encoding="utf-8")
    assert text.startswith("#!/usr/bin/env bash")
    # Her üç derleme modu da desteklenmeli
    assert "onedir|onefile|both" in text
