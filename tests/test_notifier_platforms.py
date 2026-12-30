"""Bildirim katmanının Windows, macOS ve Linux dallarını doğrulayan testler."""

import base64
import io
from pathlib import Path

import pytest

from src import notifier as notifier_module
from src.notifier import LocalNotifier

ROOT = Path(__file__).resolve().parent.parent

DEFAULT_SOUND_FILES = (
    "/System/Library/Sounds/Ping.aiff",
    "/usr/share/sounds/freedesktop/stereo/message.oga",
    "/usr/share/sounds/alsa/Front_Center.wav",
)


@pytest.fixture
def recorder(monkeypatch):
    """platform/shutil/subprocess/dosya varlığı çağrılarını sahteleyip komutları kaydeder."""
    calls = {"run": [], "popen": []}

    def _setup(
        system: str,
        available=("notify-send", "paplay", "aplay", "afplay", "osascript"),
        existing_files=DEFAULT_SOUND_FILES,
    ):
        calls["run"].clear()
        calls["popen"].clear()
        monkeypatch.setattr(notifier_module.platform, "system", lambda: system)
        monkeypatch.setattr(
            notifier_module.shutil,
            "which",
            lambda name: f"/usr/bin/{name}" if name in available else None,
        )
        monkeypatch.setattr(
            notifier_module,
            "_is_file",
            lambda path: path in existing_files,
        )
        monkeypatch.setattr(
            notifier_module.subprocess,
            "run",
            lambda cmd, **kw: calls["run"].append(cmd),
        )
        monkeypatch.setattr(
            notifier_module.subprocess,
            "Popen",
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


def test_macos_audio_falls_back_to_osascript_when_ping_missing(recorder):
    calls = recorder("Darwin", existing_files=())
    LocalNotifier(alert_mode="audio").notify("Duruş Uyarısı", "Mola verin.")

    assert calls["popen"] == [["osascript", "-e", "beep"]]


def test_linux_uses_notify_send(recorder):
    calls = recorder("Linux")
    LocalNotifier(alert_mode="visual").notify("Duruş Uyarısı", "Lütfen dik oturun.")

    assert calls["run"] and calls["run"][0][0] == "notify-send"


def test_windows_uses_powershell_balloon(recorder):
    calls = recorder("Windows", available=())
    LocalNotifier(alert_mode="visual").notify("Duruş Uyarısı", "Lütfen dik oturun — ğüşiöç.")

    assert len(calls["popen"]) == 1
    cmd = calls["popen"][0]
    assert cmd[0] == "powershell"
    assert "-EncodedCommand" in cmd
    encoded = cmd[cmd.index("-EncodedCommand") + 1]
    decoded_script = base64.b64decode(encoded).decode("utf-16-le")
    assert "Duruş Uyarısı" in decoded_script
    assert "Lütfen dik oturun — ğüşiöç." in decoded_script
    assert "Start-Sleep -Milliseconds 4500" in decoded_script
    assert "$n.Dispose()" in decoded_script


def test_tray_callback_wins_over_platform_commands(recorder):
    """Arayüz tepsisi True veya None döndürdüğünde harici komut çalıştırılmaz."""
    calls = recorder("Darwin")
    seen = []
    LocalNotifier(alert_mode="visual", tray_callback=lambda t, m: seen.append((t, m))).notify(
        "Duruş Uyarısı", "Lütfen dik oturun."
    )

    assert seen == [("Duruş Uyarısı", "Lütfen dik oturun.")]
    assert calls["run"] == []


@pytest.mark.parametrize(
    "system,queue_key,expected_bin",
    [
        ("Linux", "run", "notify-send"),
        ("Darwin", "run", "osascript"),
        ("Windows", "popen", "powershell"),
    ],
)
def test_tray_callback_false_falls_back_to_platform_notifications(
    recorder, system: str, queue_key: str, expected_bin: str
):
    """Tepsi kullanılamadığında (tray_callback -> False) işletim sistemi yedeğine düşülmeli."""
    calls = recorder(system)
    LocalNotifier(alert_mode="visual", tray_callback=lambda _t, _m: False).notify(
        "Duruş Uyarısı", "Lütfen dik oturun."
    )

    assert calls[queue_key] and calls[queue_key][0][0] == expected_bin


def test_linux_audio_skips_missing_file_and_falls_back(recorder, monkeypatch):
    """Linux'ta paplay ses dosyası yoksa aplay'e, hiçbir dosya yoksa '\\a' yedeğine düşülmeli."""
    # 1) message.oga yok ama Front_Center.wav var -> paplay atlanıp aplay çalışmalı
    calls = recorder(
        "Linux",
        available=("paplay", "aplay"),
        existing_files=("/usr/share/sounds/alsa/Front_Center.wav",),
    )
    LocalNotifier(alert_mode="audio").notify("Başlık", "Mesaj")
    assert len(calls["popen"]) == 1
    assert calls["popen"][0][0] == "aplay"

    # 2) Hiçbir ses dosyası yok -> harici komut çalışmamalı, terminal zili ('\a') yazılmalı
    buf = io.StringIO()
    monkeypatch.setattr(notifier_module.sys, "stdout", buf)
    calls2 = recorder("Linux", available=("paplay", "aplay"), existing_files=())
    LocalNotifier(alert_mode="audio").notify("Başlık", "Mesaj")
    assert calls2["popen"] == []
    assert buf.getvalue() == "\a"


def test_unix_build_script_exists_and_is_executable_shell():
    script = ROOT / "scripts" / "build_unix.sh"
    assert script.exists()
    text = script.read_text(encoding="utf-8")
    assert text.startswith("#!/usr/bin/env bash")
    # Her üç derleme modu da desteklenmeli
    assert "onedir|onefile|both" in text
