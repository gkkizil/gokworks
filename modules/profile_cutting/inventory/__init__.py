"""Profile stock inventory: catalogue, bars, numbered offcuts, reservations and a movement ledger.

Pure Python on the standard-library ``sqlite3``; no Qt. ``service.Inventory`` is the
only entry point the UI and optimizer use, so the storage can later move to a
shared server without changing callers.
"""
from .service import Inventory, InventoryError, default_path  # noqa: F401
