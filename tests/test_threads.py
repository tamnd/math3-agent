"""mhb runs the figure programs with one BLAS thread, unless the environment has another number (issue #92)."""

import json
import os
import subprocess
import sys

from mhb import THREAD_VARS

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# loads a figure program as `mhb figs` does, in this process and in a spawned worker, and prints what each one saw
RUN = """
import json, multiprocessing, sys
from concurrent.futures import ProcessPoolExecutor
from mhb import figs

def seen(path):
    return figs._load(path, "Z0")[0].SEEN

if __name__ == "__main__":
    with ProcessPoolExecutor(1, mp_context=multiprocessing.get_context("spawn")) as ex:
        print(json.dumps([seen(sys.argv[1]), ex.submit(seen, sys.argv[1]).result()]))
"""
PROGRAM = f"import os\nSEEN = [os.environ.get(k) for k in {THREAD_VARS!r}]\n"


def seen(tmp_path, **env):
    # the program has its own folder, since figs._load drops the modules of that folder from sys.modules
    run, program = tmp_path / "run.py", tmp_path / "figs" / "z0-threads.py"
    program.parent.mkdir()
    run.write_text(RUN)
    program.write_text(PROGRAM)
    r = subprocess.run([sys.executable, str(run), str(program)], capture_output=True, text=True,
                       env={"PATH": os.environ["PATH"], "PYTHONPATH": ROOT} | env)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_one_thread_by_default(tmp_path):
    assert seen(tmp_path) == [["1", "1", "1"]] * 2


def test_the_value_of_the_user_wins(tmp_path):
    assert seen(tmp_path, OPENBLAS_NUM_THREADS="4") == [["4", "1", "1"]] * 2
