"""``python -m postur_asistani`` ile uygulamayı başlatır."""

import sys


def main() -> int:
    from .ui.app import calistir
    return calistir()


if __name__ == "__main__":
    sys.exit(main())
