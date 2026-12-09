"""Native failure injection, not HIL and not a substitute for RTL tests."""
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class STMRuntimeTests(unittest.TestCase):
    def test_transport_recovery_and_exclusive_maintenance(self):
        with tempfile.TemporaryDirectory() as d:
            binary = Path(d) / 'runtime'
            subprocess.run(['g++', '-std=c++17', '-Wall', '-Wextra', '-Werror',
                            '-I'+str(ROOT/'firmware/stm-runtime/include'),
                            '-I'+str(ROOT/'firmware/fabric_v2'),
                            str(ROOT/'tests/stm_runtime_test.cpp'), '-o', str(binary)],
                           check=True, capture_output=True)
            subprocess.run([str(binary)], check=True, timeout=5)
