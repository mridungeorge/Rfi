"""Every figure in web/public/data/site.json must match an independent recalculation from the supplier's file."""
import subprocess
import sys
from pathlib import Path


def test_every_shown_figure_matches_an_independent_recalculation():
    script = Path(__file__).with_name("verify_site.py")
    done = subprocess.run([sys.executable, str(script)], capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr
