"""Keep the historical Nesting engine import bound to the calculation module."""

import sys
from .core import engine

sys.modules[__name__] = engine
