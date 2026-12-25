"""Reconcile a restored, stopped demo against the standalone emulator."""
import argparse
import os
from pathlib import Path

import httpx

from .archive import validate
from .exchange import reconcile


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("home", type=Path)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    url = os.getenv("OPORA_MOCK_BANK", "http://127.0.0.1:8090")
    if url not in ("http://bank:8090", "http://127.0.0.1:8090"):
        raise ValueError("Разрешён только эмулятор")
    validate(args.home)
    with httpx.Client(base_url=url, trust_env=False, timeout=5) as client:
        result = reconcile(args.home, client, resume=args.resume)
    print(result)
    if result["unknown"] or result["unresolved"]:
        raise SystemExit("Требуется ручная сверка. Отправка остаётся выключенной")


if __name__ == "__main__":
    main()
