"""Old option names that still work."""

from __future__ import annotations

import warnings


def ephemeris_path_from(ephemeris_path, old, old_name="de440", *, stacklevel=3):
    """``ephemeris_path``, or ``old``, what the caller passed under the name the option had
    before 0.9, with a DeprecationWarning."""
    if old is None:
        return ephemeris_path
    if ephemeris_path != "de440.bsp":
        raise TypeError(f"pass ephemeris_path=, not both it and its old name {old_name}=")
    warnings.warn(f"{old_name}= is now ephemeris_path=", DeprecationWarning, stacklevel=stacklevel)
    return old
