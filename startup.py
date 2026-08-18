"""Manage Windows startup registry entry for Setup Switcher."""
import sys
import winreg
from pathlib import Path

_REG_KEY = r'Software\Microsoft\Windows\CurrentVersion\Run'
_REG_NAME = 'SetupSwitcher'


def _launch_command() -> str:
    main_py = Path(__file__).with_name('main.py').resolve()
    # Use pythonw.exe from the same installation as the running interpreter so
    # the registry path is stable regardless of what PATH looks like at login.
    pythonw = Path(sys.executable).with_name('pythonw.exe')
    exe = str(pythonw) if pythonw.exists() else sys.executable
    return f'"{exe}" "{main_py}"'


def is_enabled() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _REG_KEY) as key:
            winreg.QueryValueEx(key, _REG_NAME)
            return True
    except FileNotFoundError:
        return False


def enable():
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _REG_KEY, access=winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key, _REG_NAME, 0, winreg.REG_SZ, _launch_command())


def disable():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _REG_KEY, access=winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, _REG_NAME)
    except FileNotFoundError:
        pass
