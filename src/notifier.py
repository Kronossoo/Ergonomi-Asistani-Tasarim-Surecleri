"""
Platformdan bağımsız tamamen yerel görsel ve sesli bildirim katmanı (FR-04).

- Linux: PyQt6 sistem tepsisi veya notify-send (libnotify)
- Windows: PyQt6 sistem tepsisi veya arka plan PowerShell balon bildirimi (UTF-16LE EncodedCommand)
- macOS: PyQt6 sistem tepsisi veya osascript bildirim merkezi
- Sesli uyarı: işletim sistemi yerel bip / ses efekti (harici ağ bağlantısı YOK)
  Windows winsound, macOS afplay/osascript, Linux paplay/aplay (dosya varlık kontrollü)
"""

from __future__ import annotations

import base64
from pathlib import Path
import platform
import shutil
import subprocess
import sys
from typing import Callable, Optional


def _is_file(path: str) -> bool:
    """Ses dosyasının diskte gerçekten var olduğunu kontrol eder."""
    try:
        return Path(path).is_file()
    except OSError:
        return False


class LocalNotifier:
    def __init__(
        self,
        alert_mode: str = "both",
        tray_callback: Optional[Callable[[str, str], Optional[bool]]] = None,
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
                result = self.tray_callback(title, message)
                # Geriye dönük uyumluluk: eski None döndüren callback'ler başarılı sayılır;
                # yalnızca açıkça False döndüğünde işletim sistemi bildirim yedeğine düşülür.
                if result is not False:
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
                safe_title = title.replace("'", "''")
                safe_msg = message.replace("'", "''")
                ps_script = (
                    "[void][System.Reflection.Assembly]::LoadWithPartialName('System.Windows.Forms');"
                    "[void][System.Reflection.Assembly]::LoadWithPartialName('System.Drawing');"
                    "$n = New-Object System.Windows.Forms.NotifyIcon;"
                    "$n.Icon = [System.Drawing.SystemIcons]::Information;"
                    "$n.Visible = $true;"
                    f"$n.ShowBalloonTip(4000, '{safe_title}', '{safe_msg}', [System.Windows.Forms.ToolTipIcon]::Info);"
                    "Start-Sleep -Milliseconds 4500;"
                    "$n.Visible = $false;"
                    "$n.Dispose();"
                )
                encoded = base64.b64encode(ps_script.encode("utf-16-le")).decode("ascii")
                creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
                subprocess.Popen(
                    [
                        "powershell",
                        "-NoProfile",
                        "-NonInteractive",
                        "-WindowStyle",
                        "Hidden",
                        "-EncodedCommand",
                        encoded,
                    ],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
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
            mac_ping = "/System/Library/Sounds/Ping.aiff"
            if shutil.which("afplay") and _is_file(mac_ping):
                try:
                    subprocess.Popen(
                        ["afplay", mac_ping],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                    return
                except Exception:
                    pass
            if shutil.which("osascript"):
                try:
                    subprocess.Popen(
                        ["osascript", "-e", "beep"],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                    return
                except Exception:
                    pass
        elif system == "linux":
            for sound_cmd, sound_file in (
                (["paplay", "/usr/share/sounds/freedesktop/stereo/message.oga"], "/usr/share/sounds/freedesktop/stereo/message.oga"),
                (["aplay", "-q", "/usr/share/sounds/alsa/Front_Center.wav"], "/usr/share/sounds/alsa/Front_Center.wav"),
            ):
                if shutil.which(sound_cmd[0]) and _is_file(sound_file):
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
