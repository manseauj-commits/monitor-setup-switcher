"""Monitor configuration capture and apply via win32api."""
import ctypes
import winreg

import win32api
import win32con

# These constants are not always present in win32con; use raw values.
_DM_POSITION           = 0x00000020
_DM_DISPLAYORIENTATION = 0x00000080
_DM_PELSWIDTH          = 0x00080000
_DM_PELSHEIGHT         = 0x00100000
_DM_DISPLAYFREQUENCY   = 0x00400000

_DISP_CHANGE_SUCCESSFUL = 0
_DISP_CHANGE_RESTART = 1


def get_current():
    """Return {device_name: settings_dict} for every enumerated monitor.

    Active monitors use live settings; disconnected ones use their last
    registry-stored settings (so profiles can restore them when reconnected
    and explicitly disable them when switching to a profile that omits them).
    """
    result = {}
    i = 0
    while True:
        try:
            dev = win32api.EnumDisplayDevices(None, i)
        except Exception:
            break
        i += 1
        attached = bool(dev.StateFlags & win32con.DISPLAY_DEVICE_ATTACHED_TO_DESKTOP)
        if attached:
            try:
                dm = win32api.EnumDisplaySettings(dev.DeviceName, win32con.ENUM_CURRENT_SETTINGS)
            except Exception:
                continue
        else:
            try:
                dm = win32api.EnumDisplaySettings(dev.DeviceName, win32con.ENUM_REGISTRY_SETTINGS)
                if not dm.PelsWidth:
                    continue  # never been configured, skip
            except Exception:
                continue
        result[dev.DeviceName] = {
            'description': dev.DeviceString,
            'x': dm.Position_x,
            'y': dm.Position_y,
            'width': dm.PelsWidth,
            'height': dm.PelsHeight,
            'refresh': dm.DisplayFrequency,
            'orientation': dm.DisplayOrientation,
            'primary': bool(dev.StateFlags & win32con.DISPLAY_DEVICE_PRIMARY_DEVICE),
            'active': attached,
        }

    # Normalize so the primary is always at (0, 0).  Windows can report the
    # virtual desktop with an offset origin; correcting here keeps saved
    # positions stable across apply/save cycles.
    primary = next((m for m in result.values() if m.get('primary')), None)
    if primary and (primary['x'] != 0 or primary['y'] != 0):
        ox, oy = primary['x'], primary['y']
        for m in result.values():
            m['x'] -= ox
            m['y'] -= oy

    return result


def get_dpi():
    """Snapshot HKCU\\Control Panel\\Desktop\\PerMonitorSettings."""
    result = {}
    try:
        base = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                              r'Control Panel\Desktop\PerMonitorSettings')
        i = 0
        while True:
            try:
                sub_name = winreg.EnumKey(base, i)
                sub = winreg.OpenKey(base, sub_name)
                vals = {}
                j = 0
                while True:
                    try:
                        name, data, typ = winreg.EnumValue(sub, j)
                        vals[name] = [data, typ]
                        j += 1
                    except OSError:
                        break
                result[sub_name] = vals
                winreg.CloseKey(sub)
                i += 1
            except OSError:
                break
        winreg.CloseKey(base)
    except (FileNotFoundError, OSError):
        pass
    return result


def _restore_dpi(dpi_data):
    try:
        base = winreg.CreateKey(winreg.HKEY_CURRENT_USER,
                                r'Control Panel\Desktop\PerMonitorSettings')
        for sub_name, vals in dpi_data.items():
            sub = winreg.CreateKey(base, sub_name)
            for val_name, (data, typ) in vals.items():
                winreg.SetValueEx(sub, val_name, 0, typ, data)
            winreg.CloseKey(sub)
        winreg.CloseKey(base)
    except Exception:
        pass


def apply(monitor_config, dpi_config=None):
    """Apply saved monitor layout. Returns list of warning strings."""
    warnings = []

    # Enumerate all connected adapters (active or not).
    connected = {}
    i = 0
    while True:
        try:
            dev = win32api.EnumDisplayDevices(None, i)
        except Exception:
            break
        i += 1
        connected[dev.DeviceName] = dev

    def _disable(device_name):
        try:
            dm = win32api.EnumDisplaySettings(device_name, win32con.ENUM_CURRENT_SETTINGS)
            dm.PelsWidth = 0
            dm.PelsHeight = 0
            dm.Position_x = 0
            dm.Position_y = 0
            dm.Fields = _DM_PELSWIDTH | _DM_PELSHEIGHT | _DM_POSITION
            win32api.ChangeDisplaySettingsEx(
                device_name, dm,
                win32con.CDS_UPDATEREGISTRY | win32con.CDS_NORESET,
            )
        except Exception:
            pass

    def _get_devmode(device_name):
        """Return a DEVMODE to use as the base for changes.

        ENUM_CURRENT_SETTINGS fails for inactive displays, so fall back to
        ENUM_REGISTRY_SETTINGS (last known state stored by Windows).
        """
        try:
            return win32api.EnumDisplaySettings(device_name, win32con.ENUM_CURRENT_SETTINGS)
        except Exception:
            return win32api.EnumDisplaySettings(device_name, win32con.ENUM_REGISTRY_SETTINGS)

    # Normalize positions so the primary lands at (0, 0) when applied.
    active_monitors = {k: v for k, v in monitor_config.items() if v.get('active', True)}
    primary_entry = next((v for v in active_monitors.values() if v.get('primary')), None)
    pos_offset_x = primary_entry['x'] if primary_entry else 0
    pos_offset_y = primary_entry['y'] if primary_entry else 0

    # Primary monitor must be applied first — Windows rejects the sequence otherwise.
    ordered = sorted(monitor_config.items(), key=lambda kv: not kv[1].get('primary', False))

    # Apply or disable each monitor recorded in the profile.
    for device_name, m in ordered:
        should_be_active = m.get('active', True)  # old profiles have no 'active' key
        dev = connected.get(device_name)

        if not should_be_active:
            # Profile says this monitor was off — disable it if currently active.
            if dev and (dev.StateFlags & win32con.DISPLAY_DEVICE_ATTACHED_TO_DESKTOP):
                _disable(device_name)
            continue

        if dev is None:
            warnings.append(f"Monitor not connected: {m.get('description', device_name)}")
            continue

        try:
            dm = _get_devmode(device_name)
            dm.PelsWidth = m['width']
            dm.PelsHeight = m['height']
            dm.DisplayFrequency = m['refresh']
            dm.DisplayOrientation = m['orientation']
            dm.Position_x = m['x'] - pos_offset_x
            dm.Position_y = m['y'] - pos_offset_y
            dm.Fields = (
                _DM_PELSWIDTH
                | _DM_PELSHEIGHT
                | _DM_DISPLAYFREQUENCY
                | _DM_POSITION
                | _DM_DISPLAYORIENTATION
            )
            ret = win32api.ChangeDisplaySettingsEx(
                device_name, dm,
                win32con.CDS_UPDATEREGISTRY | win32con.CDS_NORESET,
            )
            if ret == -1 and (dm.Fields & _DM_DISPLAYORIENTATION):
                # Some drivers reject activation + orientation change in a single
                # call. Retry without the orientation flag so the display at
                # least comes online; the saved orientation will apply next time.
                dm.Fields &= ~_DM_DISPLAYORIENTATION
                ret = win32api.ChangeDisplaySettingsEx(
                    device_name, dm,
                    win32con.CDS_UPDATEREGISTRY | win32con.CDS_NORESET,
                )
            if ret not in (_DISP_CHANGE_SUCCESSFUL, _DISP_CHANGE_RESTART):
                warnings.append(
                    f"Mode change failed for {m.get('description', device_name)} (code {ret})"
                )
        except Exception as exc:
            warnings.append(f"Error configuring {device_name}: {exc}")

    # Disable any currently-active monitors that aren't in the profile at all
    # (handles profiles saved before the 'active' field was introduced).
    for device_name, dev in connected.items():
        if device_name in monitor_config:
            continue
        if not (dev.StateFlags & win32con.DISPLAY_DEVICE_ATTACHED_TO_DESKTOP):
            continue
        _disable(device_name)

    # Commit all pending display changes.
    try:
        ctypes.windll.user32.ChangeDisplaySettingsExW(None, None, None, 0, None)
    except Exception as exc:
        warnings.append(f"Error committing display changes: {exc}")

    if dpi_config:
        _restore_dpi(dpi_config)

    return warnings
