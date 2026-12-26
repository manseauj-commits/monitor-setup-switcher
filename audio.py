"""Audio device detection and default-device switching via Windows COM."""
import threading
import time

import comtypes
import comtypes.client
from pycaw.pycaw import AudioUtilities, IMMDeviceEnumerator

_CLSID_MMDeviceEnumerator = comtypes.GUID('{BCDE0395-E52F-467C-8E3D-C4579291692E}')

# Two known CLSIDs for IPolicyConfig across Windows versions.
_POLICY_CONFIG_CLSIDS = [
    comtypes.GUID('{870AF99C-171D-4F9E-AF0D-E63DF40C2BC9}'),  # Windows 10/11
    comtypes.GUID('{294935CE-F637-4E7C-A41B-AB255460B862}'),  # older Windows
]

# EDataFlow / ERole raw values (avoids dependency on pycaw enum type).
_eRender = 0
_eConsole = 0
_eMultimedia = 1
_eCommunications = 2
_DEVICE_STATE_ACTIVE = 1

# IPolicyConfig vtable (positions 3-14 after IUnknown's 3 methods):
#   3 GetMixFormat  4 GetDeviceFormat  5 ResetDeviceFormat  6 SetDeviceFormat
#   7 GetProcessingPeriod  8 SetProcessingPeriod  9 GetShareMode  10 SetShareMode
#  11 GetPropertyValue  12 SetPropertyValue  13 SetDefaultEndpoint  14 SetEndpointVisibility


class _IPolicyConfig(comtypes.IUnknown):
    _iid_ = comtypes.GUID('{f8679f50-850a-41cf-9c72-430f290290c8}')
    _methods_ = [
        comtypes.COMMETHOD([], comtypes.HRESULT, 'GetMixFormat',
            (['in'], comtypes.c_wchar_p, 'pwstrDeviceId'),
            (['out'], comtypes.POINTER(comtypes.c_void_p), 'ppFormat')),
        comtypes.COMMETHOD([], comtypes.HRESULT, 'GetDeviceFormat',
            (['in'], comtypes.c_wchar_p, 'pwstrDeviceId'),
            (['in'], comtypes.c_int, 'bDefault'),
            (['out'], comtypes.POINTER(comtypes.c_void_p), 'ppFormat')),
        comtypes.COMMETHOD([], comtypes.HRESULT, 'ResetDeviceFormat',
            (['in'], comtypes.c_wchar_p, 'pwstrDeviceId')),
        comtypes.COMMETHOD([], comtypes.HRESULT, 'SetDeviceFormat',
            (['in'], comtypes.c_wchar_p, 'pwstrDeviceId'),
            (['in'], comtypes.c_void_p, 'pEndpointFormat'),
            (['in'], comtypes.c_void_p, 'pMixFormat')),
        comtypes.COMMETHOD([], comtypes.HRESULT, 'GetProcessingPeriod',
            (['in'], comtypes.c_wchar_p, 'pwstrDeviceId'),
            (['in'], comtypes.c_int, 'bDefault'),
            (['out'], comtypes.POINTER(comtypes.c_long), 'pmftDefaultPeriod'),
            (['out'], comtypes.POINTER(comtypes.c_long), 'pmftMinimumPeriod')),
        comtypes.COMMETHOD([], comtypes.HRESULT, 'SetProcessingPeriod',
            (['in'], comtypes.c_wchar_p, 'pwstrDeviceId'),
            (['in'], comtypes.c_void_p, 'pmftPeriod')),
        comtypes.COMMETHOD([], comtypes.HRESULT, 'GetShareMode',
            (['in'], comtypes.c_wchar_p, 'pwstrDeviceId'),
            (['out'], comtypes.POINTER(comtypes.c_void_p), 'ppMode')),
        comtypes.COMMETHOD([], comtypes.HRESULT, 'SetShareMode',
            (['in'], comtypes.c_wchar_p, 'pwstrDeviceId'),
            (['in'], comtypes.c_void_p, 'pMode')),
        comtypes.COMMETHOD([], comtypes.HRESULT, 'GetPropertyValue',
            (['in'], comtypes.c_wchar_p, 'pwstrDeviceId'),
            (['in'], comtypes.c_int, 'bFxStore'),
            (['in'], comtypes.c_void_p, 'pKey'),
            (['out'], comtypes.POINTER(comtypes.c_void_p), 'pValue')),
        comtypes.COMMETHOD([], comtypes.HRESULT, 'SetPropertyValue',
            (['in'], comtypes.c_wchar_p, 'pwstrDeviceId'),
            (['in'], comtypes.c_int, 'bFxStore'),
            (['in'], comtypes.c_void_p, 'pKey'),
            (['in'], comtypes.POINTER(comtypes.c_void_p), 'pValue')),
        comtypes.COMMETHOD([], comtypes.HRESULT, 'SetDefaultEndpoint',
            (['in'], comtypes.c_wchar_p, 'pwstrDeviceId'),
            (['in'], comtypes.c_uint, 'role')),
        comtypes.COMMETHOD([], comtypes.HRESULT, 'SetEndpointVisibility',
            (['in'], comtypes.c_wchar_p, 'pwstrDeviceId'),
            (['in'], comtypes.c_int, 'bVisible')),
    ]


def _enumerator():
    return comtypes.client.CreateObject(
        _CLSID_MMDeviceEnumerator,
        interface=IMMDeviceEnumerator,
        clsctx=comtypes.CLSCTX_ALL,
    )


def _build_name_map():
    """Build {device_id: friendly_name} from pycaw's high-level device list."""
    mapping = {}
    try:
        for d in AudioUtilities.GetAllDevices():
            dev_id = getattr(d, 'id', None)
            if dev_id:
                mapping[dev_id] = getattr(d, 'FriendlyName', None) or dev_id
    except Exception:
        pass
    return mapping


def get_all_playback():
    """Return [{'id': ..., 'name': ...}] for all active playback endpoints."""
    try:
        name_map = _build_name_map()
        coll = _enumerator().EnumAudioEndpoints(_eRender, _DEVICE_STATE_ACTIVE)
        count = coll.GetCount()
        result = []
        for i in range(count):
            dev = coll.Item(i)
            dev_id = dev.GetId()
            result.append({'id': dev_id, 'name': name_map.get(dev_id, dev_id)})
        return result
    except Exception:
        return []


def get_current():
    """Return {'id': ..., 'name': ...} for the current default playback device."""
    try:
        name_map = _build_name_map()
        dev = _enumerator().GetDefaultAudioEndpoint(_eRender, _eMultimedia)
        dev_id = dev.GetId()
        return {'id': dev_id, 'name': name_map.get(dev_id, dev_id)}
    except Exception:
        return {'id': '', 'name': 'Unknown'}


def _find_device(audio_config):
    """Return the connected device for this config, or None.

    Windows re-creates audio endpoints with new IDs (after a graphics driver
    reset, or when an HDMI screen reconnects), so a saved ID can go stale.
    Match by ID first, then fall back to the device's name.
    """
    devices = get_all_playback()
    want_id = audio_config.get('id', '')
    want_name = audio_config.get('name', '')
    for d in devices:
        if want_id and d['id'] == want_id:
            return d
    for d in devices:
        if want_name and d['name'] == want_name:
            return d
    return None


def _set_default(device_id):
    """Make device_id the default for every role. Raises on failure."""
    errors = []
    for clsid in _POLICY_CONFIG_CLSIDS:
        try:
            policy = comtypes.client.CreateObject(
                clsid,
                interface=_IPolicyConfig,
                clsctx=comtypes.CLSCTX_ALL,
            )
        except Exception as exc:
            errors.append(exc)
            continue  # this Windows version doesn't have this class; try the next
        # The class exists: a failure here is the real error, so don't mask it.
        for role in (_eConsole, _eMultimedia, _eCommunications):
            policy.SetDefaultEndpoint(device_id, role)
        return
    raise errors[-1]


def apply(audio_config, wait=6.0):
    """Set the default playback device. Returns an error string or None.

    Waits up to `wait` seconds for the device to appear, since HDMI audio
    shows up a moment after its screen turns on.
    """
    if not audio_config.get('id') and not audio_config.get('name'):
        return 'No audio device stored in this profile.'
    # Called from background threads too; make sure COM is set up on this one.
    com_init = threading.current_thread() is not threading.main_thread()
    if com_init:
        try:
            comtypes.CoInitialize()
        except OSError:
            com_init = False
    try:
        deadline = time.monotonic() + wait
        dev = _find_device(audio_config)
        while dev is None and time.monotonic() < deadline:
            time.sleep(0.5)
            dev = _find_device(audio_config)
        name = audio_config.get('name') or audio_config.get('id')
        if dev is None:
            return f'Audio device "{name}" not found. Is it plugged in and turned on?'
        try:
            _set_default(dev['id'])
        except Exception as exc:
            return f'Failed to set audio device "{name}": {exc}'
        return None
    finally:
        if com_init:
            comtypes.CoUninitialize()
