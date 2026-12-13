"""Strict device selection for MPS (Apple Silicon), CUDA (Linux cloud), and CPU.

This module never hardcodes device strings outside this module; all device
resolution goes through :func:`detect_device`, :func:`resolve_device`, and
:func:`get_device`.
"""

from __future__ import annotations

import torch

__all__ = ["DeviceSpec", "detect_device", "get_device", "resolve_device"]


class DeviceSpec:
    """Immutable device specification with availability checks."""

    __slots__ = ("_device", "_index", "_type")

    def __init__(self, device: torch.device) -> None:
        """Initialize the device specification.

        Parameters
        ----------
        device:
            Target torch.device.

        """
        self._device = device
        self._type = device.type
        self._index = device.index

    @property
    def device(self) -> torch.device:
        """Return the underlying torch.device."""
        return self._device

    @property
    def type(self) -> str:
        """Return the device type string ('cuda', 'mps', or 'cpu')."""
        return self._type

    @property
    def index(self) -> int | None:
        """Return the device index, or None for the default device."""
        return self._index

    @property
    def is_cuda(self) -> bool:
        """Return True when the device is CUDA."""
        return self._type == "cuda"

    @property
    def is_mps(self) -> bool:
        """Return True when the device is MPS (Apple Silicon)."""
        return self._type == "mps"

    @property
    def is_cpu(self) -> bool:
        """Return True when the device is CPU."""
        return self._type == "cpu"

    def __repr__(self) -> str:
        """Return a developer-friendly representation."""
        return f"DeviceSpec(type={self._type!r}, index={self._index!r})"

    def __str__(self) -> str:
        """Return the string form of the underlying device."""
        return str(self._device)

    def __eq__(self, other: object) -> bool:
        """Compare DeviceSpec instances for equality.

        Parameters
        ----------
        other:
            Object to compare against.

        Returns
        -------
        bool
            True when both are DeviceSpec with the same device.

        """
        if not isinstance(other, DeviceSpec):
            return NotImplemented
        return self._device == other._device

    def __hash__(self) -> int:
        """Return the hash of the underlying device."""
        return hash(self._device)


def _has_cuda() -> bool:
    """Return True when a CUDA-capable device is available."""
    return torch.cuda.is_available()


def _has_mps() -> bool:
    """Return True when an MPS device is available (Apple Silicon)."""
    return getattr(torch.backends, "mps", None) is not None and torch.backends.mps.is_available()


def detect_device(preferred: str | None = None) -> DeviceSpec:
    """Detect the best available device.

    Resolution order:
    1. Explicit ``preferred`` if valid and available.
    2. CUDA on Linux cloud.
    3. MPS on Apple Silicon macOS.
    4. CPU fallback.

    Parameters
    ----------
    preferred:
        Optional device type hint ('cuda', 'mps', or 'cpu'). If the
        requested type is unavailable, falls back through the default order.

    Returns
    -------
    DeviceSpec
        Resolved device specification.

    Raises
    ------
    ValueError
        Never raised; invalid preferred hints fall back to the default order.

    """
    if preferred is not None:
        normalized = preferred.lower()
        if normalized == "cuda" and _has_cuda():
            return DeviceSpec(torch.device("cuda"))
        if normalized == "mps" and _has_mps():
            return DeviceSpec(torch.device("mps"))
        if normalized == "cpu":
            return DeviceSpec(torch.device("cpu"))

    # Default resolution: CUDA -> MPS -> CPU
    if _has_cuda():
        return DeviceSpec(torch.device("cuda"))
    if _has_mps():
        return DeviceSpec(torch.device("mps"))
    return DeviceSpec(torch.device("cpu"))


def get_device() -> DeviceSpec:
    """Return the last-resolved device, detecting on first call."""
    return detect_device()


def resolve_device(device: str | torch.device | DeviceSpec | None = None) -> DeviceSpec:
    """Resolve a device input into a :class:`DeviceSpec`.

    Accepts a device string, :class:`torch.device`, :class:`DeviceSpec`,
    or ``None`` (auto-detect). Validates that CUDA/MPS requests are
    actually available before returning.

    Parameters
    ----------
    device:
        Device specification to resolve.

    Returns
    -------
    DeviceSpec
        Validated device specification.

    Raises
    ------
    ValueError
        If a requested CUDA or MPS device is unavailable.
    TypeError
        If the device input is of an unsupported type.

    """
    if device is None:
        return detect_device()

    if isinstance(device, DeviceSpec):
        return device

    if isinstance(device, torch.device):
        return DeviceSpec(device)

    if isinstance(device, str):  # pyright: ignore[reportUnnecessaryIsInstance]
        lower = device.lower()
        if lower in ("cuda", "cuda:0"):
            if not _has_cuda():
                msg = "CUDA device requested but torch.cuda.is_available() is False"
                raise ValueError(msg)
            return DeviceSpec(torch.device("cuda"))
        if lower in ("mps", "mps:0"):
            if not _has_mps():
                msg = "MPS device requested but torch.backends.mps.is_available() is False"
                raise ValueError(msg)
            return DeviceSpec(torch.device("mps"))
        if lower == "cpu":
            return DeviceSpec(torch.device("cpu"))
        msg = f"Unknown device string: {device!r}"
        raise ValueError(msg)

    # This is technically unreachable due to type narrowing, but kept for safety
    msg = f"Unsupported device type: {type(device)!r}"  # pyright: ignore[reportUnreachable]
    raise TypeError(msg)
