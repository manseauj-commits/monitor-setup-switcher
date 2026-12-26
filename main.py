"""
Setup Switcher — entry point.

Architecture:
  - tkinter mainloop runs on the main thread (required by tkinter on Windows).
  - pystray icon runs in a daemon thread via run_detached().
  - Cross-thread communication goes through a queue polled by root.after().
"""
import queue
import threading
import tkinter as tk

import pystray
from PIL import Image, ImageDraw

import audio
import hotkeys
import monitors
import profiles
import ui

_q = queue.Queue()
_icon = None
_root = None


# ── Tray icon image ──────────────────────────────────────────────────────────

def _make_icon():
    SIZE = 256
    img = Image.new('RGBA', (SIZE, SIZE), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # ── Left monitor ──────────────────────────────────────────────────────────
    d.rectangle([8, 40, 108, 148], fill='#0D1117', outline='#0078D4', width=6)
    d.rectangle([16, 48, 100, 132], fill='#0F2A45')   # screen
    d.rectangle([50, 148, 66, 172], fill='#555555')   # neck
    d.rectangle([34, 172, 82, 180], fill='#555555')   # base

    # ── Right monitor ─────────────────────────────────────────────────────────
    d.rectangle([148, 40, 248, 148], fill='#0D1117', outline='#0078D4', width=6)
    d.rectangle([156, 48, 240, 132], fill='#0F2A45')  # screen
    d.rectangle([190, 148, 206, 172], fill='#555555') # neck
    d.rectangle([174, 172, 222, 180], fill='#555555') # base

    # ── Switching arrows (⇄) between the monitors ────────────────────────────
    cx, cy = 128, 94
    # Right-pointing arrow (top)
    d.polygon([(114, cy - 20), (142, cy - 20), (142, cy - 30), (158, cy - 10),
               (142, cy + 10), (142, cy),      (114, cy)],
              fill='#0078D4')
    # Left-pointing arrow (bottom)
    d.polygon([(142, cy + 20), (114, cy + 20), (114, cy + 30), (98, cy + 10),
               (114, cy - 10), (114, cy),      (142, cy)],
              fill='#3A9FE8')

    return img


# ── Profile application (called from tray thread) ────────────────────────────

def _apply_profile(name):
    # Runs in its own thread: a failed switch can mean several seconds of
    # waiting for graphics driver resets, which must not block the tray or
    # the keyboard hook thread that delivers hotkeys.
    threading.Thread(target=_apply_profile_worker, args=(name,), daemon=True).start()


def _apply_profile_worker(name):
    p = profiles.load()
    if name not in p:
        return
    prof = p[name]
    errs = []
    if 'monitors' in prof:
        result = monitors.apply_with_recovery(prof['monitors'], prof.get('dpi'))
        if result is None:
            return  # another switch is already in progress
        errs.extend(result)
    if 'audio' in prof:
        err = audio.apply(prof['audio'])
        if err:
            errs.append(err)
    if errs:
        _q.put(('error', f'Applied "{name}" with warnings:\n' + '\n'.join(errs)))


# ── Tray menu ────────────────────────────────────────────────────────────────

def _make_audio_action(dev):
    def action(_icon, _item):
        err = audio.apply(dev)
        if err:
            _q.put(('error', f'Audio error: {err}'))
    return action


def _audio_menu_items():
    devices = audio.get_all_playback()
    if not devices:
        return (pystray.MenuItem('(no devices found)', None, enabled=False),)
    current_id = audio.get_current().get('id', '')
    return tuple(
        pystray.MenuItem(
            d['name'],
            _make_audio_action(d),
            checked=lambda _item, did=d['id']: audio.get_current().get('id') == did,
            radio=True,
        )
        for d in devices
    )


def _build_menu():
    p = profiles.load()
    items = []
    def _make_action(n):
        return lambda _icon, _item: _apply_profile(n)

    for name in sorted(p):
        items.append(pystray.MenuItem(name, _make_action(name)))
    if items:
        items.append(pystray.Menu.SEPARATOR)
    items.append(pystray.MenuItem('Audio', pystray.Menu(_audio_menu_items)))
    items.append(pystray.Menu.SEPARATOR)
    items.append(
        pystray.MenuItem('Manage profiles...', lambda _i, _it: _q.put(('open_window', None)))
    )
    items.append(pystray.Menu.SEPARATOR)
    items.append(
        pystray.MenuItem('Quit', lambda _i, _it: _q.put(('quit', None)))
    )
    return pystray.Menu(*items)


def _refresh_menu():
    global _icon
    if _icon is not None:
        _icon.menu = _build_menu()
        _icon.update_menu()
    hotkeys.register_all(_apply_profile)


# ── Main-thread queue poller ─────────────────────────────────────────────────

def _poll():
    try:
        while True:
            event, data = _q.get_nowait()
            if event == 'open_window':
                ui.show_window(_root, on_profiles_changed=_refresh_menu,
                               on_quit=lambda: _q.put(('quit', None)))
            elif event == 'error':
                # Problems from the tray or a hotkey go in the main window's
                # console; open the window so they're seen.
                for i, line in enumerate(data.splitlines()):
                    ui.log(line if i == 0 else f'  {line}', ui._WARN)
                ui.show_window(_root, on_profiles_changed=_refresh_menu,
                               on_quit=lambda: _q.put(('quit', None)))
            elif event == 'quit':
                if _icon:
                    _icon.stop()
                _root.quit()
                return
    except queue.Empty:
        pass
    _root.after(100, _poll)


# ── Entry point ──────────────────────────────────────────────────────────────

def main():
    global _icon, _root

    _root = tk.Tk()
    _root.withdraw()  # Hidden; only the tray icon and Toplevel windows are visible.
    _root.title('Setup Switcher')

    # Keep the process alive even when no Toplevel windows are open.
    _root.protocol('WM_DELETE_WINDOW', lambda: None)

    _icon = pystray.Icon(
        'SetupSwitcher',
        _make_icon(),
        'Setup Switcher',
        menu=_build_menu(),
    )
    # run_detached() starts the tray in a background thread and returns immediately.
    _icon.run_detached()
    hotkeys.register_all(_apply_profile)

    # Open the management window on first launch so the user isn't left confused.
    _root.after(200, lambda: ui.show_window(_root, on_profiles_changed=_refresh_menu,
                                            on_quit=lambda: _q.put(('quit', None))))
    _root.after(100, _poll)
    _root.mainloop()

    if _icon:
        _icon.stop()


if __name__ == '__main__':
    main()
