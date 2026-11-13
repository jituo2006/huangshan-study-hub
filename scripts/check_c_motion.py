"""Run actual C wrist detector with synthetic gesture events; no hardware claim."""
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as tmp:
    binary = Path(tmp) / "motion-check"
    subprocess.run([
        "cc", "-std=c99", "-Wall", "-Wextra", "-Werror",
        "-I" + str(root / "firmware/src/motion"),
        str(root / "firmware/src/motion/study_wrist_gate.c"),
        str(root / "firmware/tests/test_study_wrist.c"), "-lm", "-o", str(binary),
    ], check=True)
    subprocess.run([str(binary)], check=True)
