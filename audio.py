"""Audio device detection and default-device switching via Windows COM."""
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


def apply(audio_config):
    """Set the default playback device. Returns an error string or None."""
    device_id = audio_config.get('id', '')
    if not device_id:
        return 'No device ID stored in audio config.'
    last_exc = None
    for clsid in _POLICY_CONFIG_CLSIDS:
        try:
            policy = comtypes.client.CreateObject(
                clsid,
                interface=_IPolicyConfig,
                clsctx=comtypes.CLSCTX_ALL,
            )
            for role in (_eConsole, _eMultimedia, _eCommunications):
                policy.SetDefaultEndpoint(device_id, role)
            return None
        except Exception as exc:
            last_exc = exc
    return f'Failed to set audio device: {last_exc}'
