from pathlib import Path

import pytest

from dajuzhi.autostart import (
    RUN_KEY,
    VALUE_NAME,
    StartupRegistration,
    WindowsRunRegistry,
)


class MemoryRegistry:
    def __init__(self, values=None):
        self.values = dict(values or {})
        self.reads = []
        self.writes = []
        self.deletes = []

    def read_value(self, name):
        self.reads.append(name)
        if name not in self.values:
            raise FileNotFoundError(name)
        return self.values[name]

    def write_value(self, name, value):
        self.writes.append((name, value))
        self.values[name] = value

    def delete_value(self, name):
        self.deletes.append(name)
        if name not in self.values:
            raise FileNotFoundError(name)
        del self.values[name]


def test_enable_writes_exact_quoted_absolute_executable_and_query_is_true(
    tmp_path,
):
    executable = tmp_path / "Da JuZi" / "DaJuZi.exe"
    registry = MemoryRegistry()
    registration = StartupRegistration(executable, frozen=True, registry=registry)

    registration.enable()

    expected = f'"{executable.resolve()}"'
    assert registration.executable == executable.resolve()
    assert registration.is_supported is True
    assert registry.values == {VALUE_NAME: expected}
    assert registration.is_enabled() is True


def test_unquoted_executable_value_is_not_enabled(tmp_path):
    executable = (tmp_path / "DaJuZi.exe").resolve()
    registry = MemoryRegistry({VALUE_NAME: str(executable)})

    registration = StartupRegistration(executable, True, registry)

    assert registration.is_enabled() is False


def test_disable_removes_only_dajuzhi_and_keeps_unrelated_value(tmp_path):
    registry = MemoryRegistry(
        {VALUE_NAME: '"C:\\Old\\DaJuZi.exe"', "KeepMe": "other command"}
    )
    registration = StartupRegistration(tmp_path / "DaJuZi.exe", True, registry)

    registration.disable()

    assert registry.values == {"KeepMe": "other command"}
    assert registry.deletes == [VALUE_NAME]


def test_source_mode_is_unsupported_and_cannot_touch_registry(tmp_path):
    registry = MemoryRegistry({VALUE_NAME: "leave this unchanged"})
    registration = StartupRegistration(tmp_path / "DaJuZi.exe", False, registry)

    assert registration.is_supported is False
    assert registration.is_enabled() is False
    with pytest.raises(RuntimeError, match="frozen"):
        registration.enable()
    with pytest.raises(RuntimeError, match="frozen"):
        registration.disable()
    assert registry.values == {VALUE_NAME: "leave this unchanged"}
    assert registry.reads == []
    assert registry.writes == []
    assert registry.deletes == []


def test_stale_value_is_false_and_enable_replaces_only_it(tmp_path):
    registry = MemoryRegistry(
        {VALUE_NAME: '"C:\\Old\\DaJuZi.exe"', "KeepMe": "other command"}
    )
    executable = (tmp_path / "DaJuZi.exe").resolve()
    registration = StartupRegistration(executable, True, registry)

    assert registration.is_enabled() is False

    registration.enable()

    assert registry.values == {
        VALUE_NAME: f'"{executable}"',
        "KeepMe": "other command",
    }


def test_disable_is_idempotent_when_value_is_missing(tmp_path):
    registry = MemoryRegistry({"KeepMe": "other command"})
    registration = StartupRegistration(tmp_path / "DaJuZi.exe", True, registry)

    registration.disable()
    registration.disable()

    assert registry.values == {"KeepMe": "other command"}
    assert registry.deletes == [VALUE_NAME, VALUE_NAME]


@pytest.mark.parametrize("executable", ["", "DaJuZi.exe", object()])
def test_invalid_or_relative_executable_is_rejected(executable):
    error = ValueError if isinstance(executable, str) else TypeError

    with pytest.raises(error, match="executable"):
        StartupRegistration(executable, True, MemoryRegistry())


def test_exe_text_in_parent_directory_is_a_valid_executable_path():
    executable = Path(r"C:\Apps\bundle.exe data\DaJuZi.exe")

    registration = StartupRegistration(executable, True, MemoryRegistry())

    assert registration.executable == executable.resolve(strict=False)


@pytest.mark.parametrize(
    "command",
    [
        r"C:\Apps\DaJuZi.com --silent",
        r"C:\Apps\DaJuZi --silent",
    ],
)
def test_non_exe_command_line_is_rejected(command):
    with pytest.raises(ValueError, match=r"\.exe"):
        StartupRegistration(command, True, MemoryRegistry())


def test_executable_suffix_is_case_insensitive():
    registration = StartupRegistration(
        Path(r"C:\Apps\DAJUZHI.EXE"), True, MemoryRegistry()
    )

    assert registration.executable.suffix == ".EXE"


def test_quoted_executable_path_is_rejected():
    with pytest.raises(ValueError, match="unquoted"):
        StartupRegistration(r'"C:\Apps\DaJuZi.exe"', True, MemoryRegistry())


@pytest.mark.parametrize("frozen", [0, 1, None, "yes"])
def test_frozen_must_be_a_bool(tmp_path, frozen):
    with pytest.raises(TypeError, match="frozen"):
        StartupRegistration(tmp_path / "DaJuZi.exe", frozen, MemoryRegistry())


def executable_for_command_length(command_length):
    prefix = "C:\\run\\"
    suffix = ".exe"
    stem_length = command_length - 2 - len(prefix) - len(suffix)
    executable = Path(f"{prefix}{'x' * stem_length}{suffix}")
    assert len(f'"{executable}"') == command_length
    return executable


def test_quoted_run_command_of_exactly_260_characters_is_accepted():
    registry = MemoryRegistry()
    registration = StartupRegistration(
        executable_for_command_length(260), True, registry
    )

    registration.enable()

    assert len(registry.values[VALUE_NAME]) == 260


def test_quoted_run_command_of_261_characters_is_rejected():
    with pytest.raises(ValueError, match="260"):
        StartupRegistration(
            executable_for_command_length(261), True, MemoryRegistry()
        )


class FakeKey:
    def __init__(self, access):
        self.access = access
        self.closed = False


class FakeWinreg:
    HKEY_CURRENT_USER = object()
    KEY_READ = 0x01
    KEY_WRITE = 0x02
    KEY_SET_VALUE = 0x04
    REG_SZ = 0x08

    def __init__(self):
        self.values = {}
        self.keys = []
        self.set_calls = []

    def _key(self, access):
        key = FakeKey(access)
        self.keys.append(key)
        return key

    def OpenKey(self, root, path, reserved, access):
        assert root is self.HKEY_CURRENT_USER
        assert path == RUN_KEY
        assert reserved == 0
        return self._key(access)

    def CreateKeyEx(self, root, path, reserved, access):
        assert root is self.HKEY_CURRENT_USER
        assert path == RUN_KEY
        assert reserved == 0
        return self._key(access)

    def QueryValueEx(self, key, name):
        if name not in self.values:
            raise FileNotFoundError(name)
        return self.values[name], self.REG_SZ

    def SetValueEx(self, key, name, reserved, value_type, value):
        self.set_calls.append((name, reserved, value_type, value))
        self.values[name] = value

    def DeleteValue(self, key, name):
        if name not in self.values:
            raise FileNotFoundError(name)
        del self.values[name]

    def CloseKey(self, key):
        key.closed = True


def test_windows_adapter_uses_narrow_access_reg_sz_and_closes_every_key(
    tmp_path,
):
    winreg = FakeWinreg()
    registry = WindowsRunRegistry(winreg)
    executable = (tmp_path / "DaJuZi.exe").resolve()
    registration = StartupRegistration(executable, True, registry)

    assert registration.is_enabled() is False
    registration.enable()
    assert registration.is_enabled() is True
    registration.disable()

    assert [key.access for key in winreg.keys] == [
        winreg.KEY_READ,
        winreg.KEY_SET_VALUE,
        winreg.KEY_READ,
        winreg.KEY_SET_VALUE,
    ]
    assert all(key.closed for key in winreg.keys)
    assert winreg.set_calls == [
        (VALUE_NAME, 0, winreg.REG_SZ, f'"{executable}"')
    ]


def test_windows_adapter_closes_key_when_registry_operation_fails():
    winreg = FakeWinreg()
    registry = WindowsRunRegistry(winreg)

    with pytest.raises(FileNotFoundError):
        registry.read_value(VALUE_NAME)
    with pytest.raises(FileNotFoundError):
        registry.delete_value(VALUE_NAME)

    assert len(winreg.keys) == 2
    assert all(key.closed for key in winreg.keys)
