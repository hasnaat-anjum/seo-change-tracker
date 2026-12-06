"""Configuration for the SEO Change Tracker.

Settings live inside the JSON store (``store["config"]``) so they travel
with the data and survive reinstalls. Every key has a validated default;
``config set`` rejects unknown keys and out-of-range values instead of
silently storing nonsense.
"""

from __future__ import annotations

# window_days: how long after the skip period the "after" snapshot may be.
# skip_days: days after a change before Google has recrawled and the new
#   version can plausibly affect rankings — data inside this window is ignored.
# improve_threshold / hurt_threshold: percent click change that counts as a
#   real improvement / real harm (both default 10%).
# site: optional base URL shown in the dashboard/report header.
DEFAULT_CONFIG: dict = {
    "window_days": 28,
    "skip_days": 7,
    "improve_threshold": 10,
    "hurt_threshold": 10,
    "site": "",
}

# key -> (type, minimum, maximum). None means no bound.
_CONFIG_SPEC: dict[str, tuple[type, int | None, int | None]] = {
    "window_days": (int, 1, 365),
    "skip_days": (int, 0, 90),
    "improve_threshold": (int, 1, 100),
    "hurt_threshold": (int, 1, 100),
    "site": (str, None, None),
}


def config_keys() -> list[str]:
    """Return the sorted list of known config keys."""
    return sorted(_CONFIG_SPEC)


def validate_config_value(key: str, raw: str) -> int | str:
    """Validate and coerce a config value from the CLI.

    Raises ValueError for unknown keys, non-integer numbers, or values
    outside the allowed range.
    """
    if key not in _CONFIG_SPEC:
        raise ValueError(
            f"Unknown config key {key!r}. Known keys: "
            + ", ".join(config_keys())
        )
    kind, minimum, maximum = _CONFIG_SPEC[key]
    if kind is int:
        try:
            value = int(raw)
        except (ValueError, TypeError):
            raise ValueError(f"{key} must be a whole number, got {raw!r}")
        if minimum is not None and value < minimum:
            raise ValueError(f"{key} must be at least {minimum}, got {value}")
        if maximum is not None and value > maximum:
            raise ValueError(f"{key} must be at most {maximum}, got {value}")
        return value
    return str(raw)
