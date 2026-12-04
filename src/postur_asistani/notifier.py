"""İşlem 5: Uyarı gönderme.

Önce işletim sisteminin bildirim sistemi denenir (Linux'ta ``notify-send``).
Bulunamazsa sistem tepsisi simgesinin balon bildirimi kullanılır (Windows 10/11'de
bu, işlem merkezinde görünen yerel bildirime dönüşür).
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from typing import Callable, Optional

from . import APP_NAME

TepsiGosterici = Callable[[str, str], None]


class Bildirici:
    def __init__(self, tepsi: Optional[TepsiGosterici] = None, ses_acik: bool = True):
        self.tepsi = tepsi
        self.ses_acik = ses_acik
        self._notify_send = shutil.which("notify-send") if sys.platform.startswith("linux") else None

    def gonder(self, baslik: str, mesaj: str) -> None:
        gonderildi = False
        if self._notify_send:
            try:
                subprocess.run([self._notify_send, "-a", APP_NAME, "-u", "normal", baslik, mesaj],
                               check=False, timeout=3)
                gonderildi = True
            except (OSError, subprocess.SubprocessError):
                gonderildi = False
        if not gonderildi and self.tepsi is not None:
            self.tepsi(baslik, mesaj)
        if self.ses_acik:
            self._ses()

    @staticmethod
    def _ses() -> None:
        if sys.platform == "win32":
            try:
                import winsound
                winsound.MessageBeep(winsound.MB_ICONASTERISK)
                return
            except Exception:  # pragma: no cover - yalnızca Windows
                pass
        try:
            from PyQt6.QtWidgets import QApplication
            QApplication.beep()
        except Exception:
            pass
