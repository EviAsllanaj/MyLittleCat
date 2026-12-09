from dataclasses import dataclass, field
from importlib import import_module
from os import PathLike, fspath
from pathlib import Path
from typing import Any, Protocol


RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "MyLittleCat"


class RunRegistry(Protocol):
    def read_value(self, name: str) -> object: ...

    def write_value(self, name: str, value: str) -> None: ...

    def delete_value(self, name: str) -> None: ...


class WindowsRunRegistry:
    def __init__(self, winreg_module: Any | None = None) -> None:
        self._winreg_module = winreg_module

    @property
    def _winreg(self) -> Any:
        if self._winreg_module is None:
            self._winreg_module = import_module("winreg")
        return self._winreg_module

    def read_value(self, name: str) -> object:
        winreg = self._winreg
        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            RUN_KEY,
            0,
            winreg.KEY_READ,
        )
        try:
            value, _value_type = winreg.QueryValueEx(key, name)
            return value
        finally:
            winreg.CloseKey(key)

    def write_value(self, name: str, value: str) -> None:
        winreg = self._winreg
        key = winreg.CreateKeyEx(
            winreg.HKEY_CURRENT_USER,
            RUN_KEY,
            0,
            winreg.KEY_SET_VALUE,
        )
        try:
            winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)
        finally:
            winreg.CloseKey(key)

    def delete_value(self, name: str) -> None:
        winreg = self._winreg
        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            RUN_KEY,
            0,
            winreg.KEY_SET_VALUE,
        )
        try:
            winreg.DeleteValue(key, name)
        finally:
            winreg.CloseKey(key)


@dataclass(frozen=True, init=False)
class StartupRegistration:
    executable: Path
    frozen: bool
    _registry: RunRegistry = field(repr=False)

    def __init__(
        self,
        executable: str | PathLike[str],
        frozen: bool,
        registry: RunRegistry | None = None,
    ) -> None:
        if type(frozen) is not bool:
            raise TypeError("frozen must be a bool")

        if not isinstance(executable, (str, PathLike)):
            raise TypeError("executable must be a path-like value")
        raw_executable = fspath(executable)
        if not isinstance(raw_executable, str):
            raise TypeError("executable must resolve to a string path")
        if not raw_executable.strip():
            raise ValueError("executable must not be empty")
        if '"' in raw_executable:
            raise ValueError("executable must be an unquoted path")

        path = Path(raw_executable)
        if not path.is_absolute():
            raise ValueError("executable must be an absolute path")
        if path.suffix.lower() != ".exe":
            raise ValueError("executable must end with .exe")

        normalized = path.resolve(strict=False)
        if len(f'"{normalized}"') > 260:
            raise ValueError(
                "quoted startup command must be at most 260 characters"
            )

        object.__setattr__(self, "executable", normalized)
        object.__setattr__(self, "frozen", frozen)
        object.__setattr__(
            self,
            "_registry",
            registry if registry is not None else WindowsRunRegistry(),
        )

    @property
    def is_supported(self) -> bool:
        return self.frozen

    @property
    def _command(self) -> str:
        return f'"{self.executable}"'

    def is_enabled(self) -> bool:
        if not self.is_supported:
            return False
        try:
            value = self._registry.read_value(VALUE_NAME)
        except FileNotFoundError:
            return False
        return value == self._command

    def enable(self) -> None:
        self._require_supported()
        self._registry.write_value(VALUE_NAME, self._command)

    def disable(self) -> None:
        self._require_supported()
        try:
            self._registry.delete_value(VALUE_NAME)
        except FileNotFoundError:
            pass

    def _require_supported(self) -> None:
        if not self.is_supported:
            raise RuntimeError("startup registration requires a frozen executable")
