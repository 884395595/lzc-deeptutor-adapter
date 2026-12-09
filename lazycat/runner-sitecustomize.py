"""Keep numerical libraries usable within the runner's 512 MiB address limit.

The runner filters its own environment before spawning commands, so container
ENV values do not reach Python children. Python loads this file at startup.
Explicit per-command settings still take precedence.
"""

import os

for name in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ.setdefault(name, "1")
