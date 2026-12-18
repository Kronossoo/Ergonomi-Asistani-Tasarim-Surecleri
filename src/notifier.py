"""
Platformdan bağımsız tamamen yerel görsel ve sesli bildirim katmanı (FR-04).

- Linux: notify-send (libnotify) veya PyQt6 sistem tepsisi
- Windows: PyQt6 sistem tepsisi / PowerShell balon bildirimi
- macOS: PyQt6 sistem tepsisi / osascript bildirim merkezi
- Sesli uyarı: işletim sistemi yerel bip / ses efekti (harici ağ bağlantısı YOK)
  Windows winsound, macOS afplay, Linux paplay/aplay
"""

from __future__ import annotations

import platform
import shutil
import subprocess
import sys
from typing import Callable, Optional


class LocalNotifier:
    def __init__(
        self,
        alert_mode: str = "both",
        tray_callback: Optional[Callable[[str, str], None]] = None,
    ) -> None:
        self.alert_mode = alert_mode  # "visual", "audio", "both"
        self.tray_callback = tray_callback

    def set_mode(self, mode: str) -> None:
        if mode in ("visual", "audio", "both"):
            self.alert_mode = mode

    def notify(self, title: str, message: str) -> None:
        if self.alert_mode in ("visual", "both"):
            self._send_visual(title, message)
        if self.alert_mode in ("audio", "both"):
            self._play_audio()

    def _send_visual(self, title: str, message: str) -> None:
        if self.tray_callback is not None:
            try:
                self.tray_callback(title, message)
                return
            except Exception:
                pass

        system = platform.system().lower()
        if system == "linux" and shutil.which("notify-send"):
            try:
                subprocess.run(
                    ["notify-send", "-u", "normal", "-a", "Postür Ergonomisi Asistanı", title, message],
                    check=False,
                    timeout=3,
                )
                return
            except Exception:
                pass
        if system == "darwin":
            try:
                # Metinler argüman olarak geçilir; tırnak kaçışı gerekmez (enjeksiyon riski yok)
                subprocess.run(
                    [
                        "osascript",
                        "-e", "on run argv",
                        "-e", "display notification (item 1 of argv) with title (item 2 of argv)",
                        "-e", "end run",
                        message,
                        title,
                    ],
                    check=False,
                    timeout=5,
                )
                return
            except Exception:
                pass
        if system == "windows":
            try:
                ps_script = (
                    "[void][System.Reflection.Assembly]::LoadWithPartialName('System.Windows.Forms');"
                    "$n = New-Object System.Windows.Forms.NotifyIcon;"
                    "$n.Icon = [System.Drawing.SystemIcons]::Information;"
                    "$n.Visible = $true;"
                    f"$n.ShowBalloonTip(4000, '{title.replace(chr(39), '')}', '{message.replace(chr(39), '')}', 'Info');"
                )
                creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
                subprocess.run(
                    ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps_script],
                    check=False,
                    timeout=5,
                    creationflags=creationflags,
                )
                return
            except Exception:
                pass

        # Başsız/terminal ortamında temiz geri dönüş (windowed .exe'de stdout None olabilir)
        if sys.stdout is not None:
            try:
                print(f"[UYARI] {title}: {message}")
            except Exception:
                pass

    def _play_audio(self) -> None:
        system = platform.system().lower()
        if system == "windows":
            try:
                import winsound  # type: ignore

                winsound.MessageBeep(winsound.MB_ICONASTERISK)
                return
            except Exception:
                pass
        elif system == "darwin":
            for sound_cmd in (
                ["afplay", "/System/Library/Sounds/Ping.aiff"],
                ["osascript", "-e", "beep"],
            ):
                if shutil.which(sound_cmd[0]):
                    try:
                        subprocess.Popen(
                            sound_cmd,
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                        )
                        return
                    except Exception:
                        pass
        elif system == "linux":
            for sound_cmd in (
                ["paplay", "/usr/share/sounds/freedesktop/stereo/message.oga"],
                ["aplay", "-q", "/usr/share/sounds/alsa/Front_Center.wav"],
            ):
                if shutil.which(sound_cmd[0]):
                    try:
                        subprocess.Popen(
                            sound_cmd,
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                        )
                        return
                    except Exception:
                        pass
        # Güvenli ses geri dönüşü (windowed .exe modunda sys.stdout None olabilir)
        if sys.stdout is not None:
            try:
                sys.stdout.write("\a")
                sys.stdout.flush()
            except Exception:
                pass
