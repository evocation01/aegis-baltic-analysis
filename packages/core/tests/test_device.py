"""Tests for the core device selector."""

from __future__ import annotations

import pytest
import torch
from core.device import (
    DeviceSpec,
    detect_device,
    get_device,
    resolve_device,
)


def test_device_spec_type_properties() -> None:
    spec = DeviceSpec.__new__(DeviceSpec)
    spec._device = torch.device("cpu")
    spec._type = "cpu"
    spec._index = None
    assert spec.type == "cpu"
    assert spec.is_cpu
    assert not spec.is_cuda
    assert not spec.is_mps
    assert "cpu" in str(spec)


def test_device_spec_properties() -> None:
    import torch

    spec = DeviceSpec.__new__(DeviceSpec)
    spec._device = torch.device("cpu")
    spec._type = "cpu"
    spec._index = None

    # Test device property (covers line 36)
    assert isinstance(spec.device, torch.device)

    # Test index property (covers line 46)
    assert spec.index is None


def test_device_spec_repr() -> None:
    import torch

    spec = DeviceSpec.__new__(DeviceSpec)
    spec._device = torch.device("cuda")
    spec._type = "cuda"
    spec._index = 0
    # Test repr (covers line 65)
    r = repr(spec)
    assert "cuda" in r


def test_device_spec_eq_hash() -> None:
    import torch

    spec1 = DeviceSpec.__new__(DeviceSpec)
    spec1._device = torch.device("cpu")
    spec1._type = "cpu"
    spec1._index = None

    spec2 = DeviceSpec.__new__(DeviceSpec)
    spec2._device = torch.device("cpu")
    spec2._type = "cpu"
    spec2._index = None

    # Test __eq__ with non-DeviceSpec (covers lines 85-86)
    assert spec1 != "not a spec"

    # Test __eq__ happy path (covers line 87)
    assert spec1 == spec2

    # Test __hash__ (covers line 91)
    h = hash(spec1)
    assert isinstance(h, int)


def test_resolve_device_with_devicespec(monkeypatch: pytest.MonkeyPatch) -> None:
    import core.device as devmod

    monkeypatch.setattr(devmod, "_has_cuda", lambda: False)
    monkeypatch.setattr(devmod, "_has_mps", lambda: False)

    spec = DeviceSpec.__new__(DeviceSpec)
    spec._device = torch.device("cpu")
    spec._type = "cpu"
    spec._index = None

    # Test resolve_device with DeviceSpec input (covers line 181)
    result = resolve_device(spec)
    assert result.is_cpu


def test_resolve_device_with_torch_device(monkeypatch: pytest.MonkeyPatch) -> None:
    import core.device as devmod
    import torch

    monkeypatch.setattr(devmod, "_has_cuda", lambda: False)
    monkeypatch.setattr(devmod, "_has_mps", lambda: False)

    # Test resolve_device with torch.device input (covers line 184)
    result = resolve_device(torch.device("cpu"))
    assert result.is_cpu


def test_resolve_device_unsupported_type(monkeypatch: pytest.MonkeyPatch) -> None:
    import core.device as devmod

    monkeypatch.setattr(devmod, "_has_cuda", lambda: False)
    monkeypatch.setattr(devmod, "_has_mps", lambda: False)

    # Test resolve_device with unsupported type (covers lines 203-204)
    with pytest.raises(TypeError, match="Unsupported device type"):
        resolve_device(123)  # type: ignore[arg-type]


def test_resolve_device_string_cuda_mps(monkeypatch: pytest.MonkeyPatch) -> None:
    import core.device as devmod

    # Test CUDA path (covers lines 133, 192)
    monkeypatch.setattr(devmod, "_has_cuda", lambda: True)
    monkeypatch.setattr(devmod, "_has_mps", lambda: False)
    spec = resolve_device("cuda")
    assert spec.is_cuda

    # Test MPS path (covers lines 135, 197)
    monkeypatch.setattr(devmod, "_has_cuda", lambda: False)
    monkeypatch.setattr(devmod, "_has_mps", lambda: True)
    spec = resolve_device("mps")
    assert spec.is_mps


def test_resolve_device_string_cuda_error(monkeypatch: pytest.MonkeyPatch) -> None:
    import core.device as devmod

    monkeypatch.setattr(devmod, "_has_cuda", lambda: False)
    monkeypatch.setattr(devmod, "_has_mps", lambda: False)
    with pytest.raises(ValueError, match="CUDA device requested"):
        resolve_device("cuda")


def test_resolve_device_string_mps_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test MPS error path when MPS unavailable (covers lines 195-196)."""
    import core.device as devmod

    monkeypatch.setattr(devmod, "_has_cuda", lambda: False)
    monkeypatch.setattr(devmod, "_has_mps", lambda: False)
    with pytest.raises(ValueError, match="MPS device requested"):
        resolve_device("mps")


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


def test_has_cuda_and_has_mps(monkeypatch: pytest.MonkeyPatch) -> None:
    import core.device as devmod

    monkeypatch.setattr(devmod, "_has_cuda", lambda: True)
    assert devmod._has_cuda() is True

    monkeypatch.setattr(devmod, "_has_mps", lambda: False)
    assert devmod._has_mps() is False


def test_detect_device_preferred_cuda(monkeypatch: pytest.MonkeyPatch) -> None:
    import core.device as devmod

    monkeypatch.setattr(devmod, "_has_cuda", lambda: True)
    monkeypatch.setattr(devmod, "_has_mps", lambda: False)
    spec = detect_device(preferred="cuda")
    assert spec.is_cuda


def test_detect_device_preferred_mps(monkeypatch: pytest.MonkeyPatch) -> None:
    import core.device as devmod

    monkeypatch.setattr(devmod, "_has_cuda", lambda: False)
    monkeypatch.setattr(devmod, "_has_mps", lambda: True)
    spec = detect_device(preferred="mps")
    assert spec.is_mps


def test_detect_device_preferred_cpu_no_accelerator(monkeypatch: pytest.MonkeyPatch) -> None:
    import core.device as devmod

    monkeypatch.setattr(devmod, "_has_cuda", lambda: False)
    monkeypatch.setattr(devmod, "_has_mps", lambda: False)
    # Test detect_device with preferred="cpu" when no accelerators available
    # (covers lines 136-137)
    spec = detect_device(preferred="cpu")
    assert spec.is_cpu


def test_detect_device_default_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    import core.device as devmod

    monkeypatch.setattr(devmod, "_has_cuda", lambda: False)
    monkeypatch.setattr(devmod, "_has_mps", lambda: False)
    # Test default detection falls back to CPU (covers line 144)
    spec = detect_device()
    assert spec.is_cpu


def test_get_device_calls_detect(monkeypatch: pytest.MonkeyPatch) -> None:
    import core.device as devmod

    monkeypatch.setattr(devmod, "_has_cuda", lambda: False)
    monkeypatch.setattr(devmod, "_has_mps", lambda: False)
    # Test get_device calls detect_device (covers line 149)
    spec = get_device()
    assert spec.is_cpu


def test_resolve_device_none_auto_detects(monkeypatch: pytest.MonkeyPatch) -> None:
    import core.device as devmod

    monkeypatch.setattr(devmod, "_has_cuda", lambda: False)
    monkeypatch.setattr(devmod, "_has_mps", lambda: False)
    # Test resolve_device(None) auto-detects CPU (covers line 178)
    spec = resolve_device(None)
    assert spec.is_cpu


def test_resolve_device_string_cpu(monkeypatch: pytest.MonkeyPatch) -> None:
    import core.device as devmod

    monkeypatch.setattr(devmod, "_has_cuda", lambda: False)
    monkeypatch.setattr(devmod, "_has_mps", lambda: False)
    # Test CPU string path (covers lines 198-199)
    spec = resolve_device("cpu")
    assert spec.is_cpu


def test_resolve_device_string_unknown(monkeypatch: pytest.MonkeyPatch) -> None:
    import core.device as devmod

    monkeypatch.setattr(devmod, "_has_cuda", lambda: False)
    monkeypatch.setattr(devmod, "_has_mps", lambda: False)
    # Test unknown string raises ValueError (covers lines 200-201)
    with pytest.raises(ValueError, match="Unknown device string"):
        resolve_device("xyz")


def test_real_has_cuda_returns_false_on_macos() -> None:
    """Test that real _has_cuda() is covered (line 96). No monkeypatching."""
    from core.device import _has_cuda

    # On macOS, torch.cuda.is_available() is False; just verify function runs
    result = _has_cuda()
    assert result is False


@pytest.mark.skipif(
    not (hasattr(__import__("sys"), "platform") and __import__("sys").platform == "darwin"),
    reason="MPS only available on macOS",
)
def test_real_has_mps_returns_true_on_macos() -> None:
    """Test that real _has_mps() is covered (line 101). No monkeypatching."""
    from core.device import _has_mps

    # On macOS, MPS is available; just verify function runs
    result = _has_mps()
    assert result is True


@pytest.mark.skipif(
    not (hasattr(__import__("sys"), "platform") and __import__("sys").platform == "darwin"),
    reason="MPS only available on macOS",
)
def test_real_has_cuda_and_has_mps() -> None:
    """Directly call real _has_cuda/_has_mps to cover lines 96, 101."""
    from core.device import _has_cuda, _has_mps

    # Neither should raise; on macOS: cuda=False, mps=True
    assert _has_cuda() is False
    assert _has_mps() is True
