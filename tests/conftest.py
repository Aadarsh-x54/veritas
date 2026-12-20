import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
os.environ.setdefault("VERITAS_USE_LLM", "0")  # tests never depend on a running Ollama
SAMPLES = ROOT / "samples"
