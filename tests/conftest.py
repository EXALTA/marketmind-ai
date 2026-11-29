import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))  # so "import guardrails" and "import marketmind" work
os.environ.setdefault("MARKETMIND_PROVIDER", "fake")  # tests never call a paid model
os.environ.setdefault("MARKETMIND_TOOLS", "local")  # in-process tools; tests/test_x_mcp_servers.py covers real MCP

import shutil
import tempfile

_TMP = Path(tempfile.mkdtemp(prefix="marketmind_test_"))  # tests write traces and databases here, not in data_output
shutil.copy(ROOT / "data_output" / "knowledge_base.json", _TMP / "knowledge_base.json")
os.environ["DATA_DIR"] = str(_TMP)
