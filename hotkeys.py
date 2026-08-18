"""Global hotkey registration for profile activation (e.g. Corsair K100 G keys)."""
import threading

import profiles

try:
    import keyboard as _kb
    _AVAILABLE = True
except ImportError:
    _AVAILABLE = False

_registered = {}   # hotkey_str -> profile_name
_lock = threading.Lock()
_apply_cb = None


def is_available():
    return _AVAILABLE


def register_all(apply_callback):
    """Read profiles.json and register every profile that has a 'hotkey' field."""
    global _apply_cb
    _apply_cb = apply_callback
    if not _AVAILABLE:
        return
    unregister_all()
    p = profiles.load()
    with _lock:
        for name, prof in p.items():
            hk = prof.get('hotkey', '').strip()
            if not hk:
                continue
            try:
                _kb.add_hotkey(hk, lambda n=name: apply_callback(n))
                _registered[hk] = name
            except Exception:
                pass


def unregister_all():
    if not _AVAILABLE:
        return
    with _lock:
        for hk in list(_registered):
            try:
                _kb.remove_hotkey(hk)
            except Exception:
                pass
        _registered.clear()


_MODIFIER_NAMES = {
    'shift', 'left shift', 'right shift',
    'ctrl', 'left ctrl', 'right ctrl',
    'alt', 'left alt', 'right alt',
    'windows', 'left windows', 'right windows',
}


def capture_next_key(callback):
    """
    Start a background thread that waits for one non-modifier key press,
    then calls callback(key_name: str).  Calls callback(None) on error.
    Pure modifier key presses are skipped.
    """
    if not _AVAILABLE:
        callback(None)
        return

    def _wait():
        try:
            while True:
                key = _kb.read_key(suppress=False)
                if key.lower() not in _MODIFIER_NAMES:
                    callback(key)
                    return
        except Exception:
            callback(None)

    threading.Thread(target=_wait, daemon=True).start()


def assign(profile_name, hotkey_str):
    """
    Persist hotkey_str to profiles.json for the given profile and
    re-register all hotkeys.  Pass an empty string to clear the binding.
    """
    p = profiles.load()
    if profile_name not in p:
        return
    if hotkey_str:
        p[profile_name]['hotkey'] = hotkey_str
    else:
        p[profile_name].pop('hotkey', None)
    profiles.save(p)
    if _apply_cb is not None:
        register_all(_apply_cb)
