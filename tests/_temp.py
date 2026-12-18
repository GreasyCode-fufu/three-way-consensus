"""测试用临时目录：不使用权限受限的 mkdtemp，便于在受限沙箱与常规环境运行。"""

from __future__ import annotations

import shutil
import tempfile
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator


@contextmanager
def temp_directory() -> Iterator[Path]:
    base = Path(tempfile.gettempdir()) / "three_way_consensus_unittest_tmp"
    base.mkdir(parents=True, exist_ok=True)
    path = base / f"case_{uuid.uuid4().hex}"
    path.mkdir()
    try:
        yield path
    finally:
        shutil.rmtree(path, ignore_errors=True)
