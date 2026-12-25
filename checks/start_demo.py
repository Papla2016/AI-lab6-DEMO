"""Compose entry point. Never replace existing demo data."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import uvicorn

from checks.demo_workspace import generate


def main():
    home = Path(os.environ["OPORA_HOME"])
    if not home.exists():
        with TemporaryDirectory(dir=home.parent) as tmp:
            package = Path(tmp) / "demo"
            generate(package)
            package.rename(home)
    uvicorn.run("opora.app:app", host="0.0.0.0", port=8017, access_log=False)


if __name__ == "__main__":
    main()
