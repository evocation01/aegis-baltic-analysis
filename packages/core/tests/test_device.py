"""Tests for the core device selector."""

from __future__ import annotations

import pytest
from core.device import (
    DeviceSpec,
    detect_device,
    get_device,
    resolve_device,
)

__all__ = [
    "test_detect_device_defaults_to_cpu_when_no_accelerator",
    "test_detect_device_preferred_valid",
    "test_device_spec_type_properties",
    "test_get_device_returns_devicespec",
    "test_resolve_device_cuda_unavailable",
    "test_resolve_device_mps_unavailable",
    "test_resolve_device_none_auto_detects",
    "test_resolve_device_string_invalid",
]


def test_device_spec_type_properties() -> None:
    spec = DeviceSpec.__new__(DeviceSpec)
    spec._device = __import__("torch").device("cpu")
    spec._type = "cpu"
    spec._index = None
    assert spec.type == "cpu"
    assert spec.is_cpu
    assert not spec.is_cuda
    assert not spec.is_mps
    assert "cpu" in str(spec)


def test_detect_device_defaults_to_cpu_when_no_accelerator(monkeypatch: pytest.MonkeyPatch) -> None:
    import core.device as devmod

    monkeypatch.setattr(devmod, "_has_cuda", lambda: False)
    monkeypatch.setattr(devmod, "_has_mps", lambda: False)
    spec = detect_device()
    assert spec.is_cpu


def test_detect_device_cuda_when_available(monkeypatch: pytest.MonkeyPatch) -> None:
    import core.device as devmod

    monkeypatch.setattr(devmod, "_has_cuda", lambda: True)
    monkeypatch.setattr(devmod, "_has_mps", lambda: False)
    spec = detect_device()
    assert spec.is_cuda


def test_detect_device_mps_when_cuda_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    import core.device as devmod

    monkeypatch.setattr(devmod, "_has_cuda", lambda: False)
    monkeypatch.setattr(devmod, "_has_mps", lambda: True)
    spec = detect_device()
    assert spec.is_mps


def test_resolve_device_none_auto_detects(monkeypatch: pytest.MonkeyPatch) -> None:
    import core.device as devmod

    monkeypatch.setattr(devmod, "_has_cuda", lambda: False)
    monkeypatch.setattr(devmod, "_has_mps", lambda: False)
    spec = resolve_device(None)
    assert spec.is_cpu


def test_resolve_device_string_cpu() -> None:
    spec = resolve_device("cpu")
    assert spec.is_cpu


def test_resolve_device_string_invalid() -> None:
    with pytest.raises(ValueError, match="Unknown device string"):
        resolve_device("invalid-device")


def test_resolve_device_cuda_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    import core.device as devmod

    monkeypatch.setattr(devmod, "_has_cuda", lambda: False)
    with pytest.raises(ValueError, match="CUDA device requested"):
        resolve_device("cuda")


def test_resolve_device_mps_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    import core.device as devmod

    monkeypatch.setattr(devmod, "_has_mps", lambda: False)
    with pytest.raises(ValueError, match="MPS device requested"):
        resolve_device("mps")


def test_detect_device_preferred_valid(monkeypatch: pytest.MonkeyPatch) -> None:
    import core.device as devmod

    monkeypatch.setattr(devmod, "_has_cuda", lambda: True)
    monkeypatch.setattr(devmod, "_has_mps", lambda: False)
    spec = detect_device(preferred="cpu")
    assert spec.is_cpu


def test_get_device_returns_devicespec() -> None:
    spec = get_device()
    assert isinstance(spec, DeviceSpec)
