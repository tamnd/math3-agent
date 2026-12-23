"""mhb: the builder of Math 3.0."""

import os

__version__ = "0.2.46.1"

# One BLAS thread, unless the user asks for another number. The figure programs run inside mhb and in the worker
# processes that it starts, and numpy reads these variables once, when it is imported, so they are set here, before
# any module of mhb. On a host with a high load, 6 threads made one SVD take 12 s and not 0.06 s (issue #92).
THREAD_VARS = ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS")
for _name in THREAD_VARS:
    os.environ.setdefault(_name, "1")
