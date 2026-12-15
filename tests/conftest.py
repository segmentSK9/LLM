"""Test configuration: shorter CP-SAT time limits (tests check correctness, not optimality)."""
import os
from pathlib import Path

os.environ.setdefault('REWEAR_CONFIG', str(Path(__file__).parent / 'rewear_test.toml'))
