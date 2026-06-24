"""appcore — runtime glue (settings, DB, adapter construction) shared by `api` and `worker`.

Kept separate from `grounding` (which is pure/dependency-light) because this layer touches the
environment and the database.
"""

from .settings import Settings, get_settings

__all__ = ["Settings", "get_settings"]
