"""Profile management window (tkinter)."""
import threading
import time
import tkinter as tk

from PIL import Image, ImageDraw, ImageTk

import audio
import hotkeys
import monitors
import profiles
import startup

_window = None

# ── Palette ───────────────────────────────────────────────────────────────────
_BG      = '#1A1A1A'   # window / outer background
_PANEL   = '#242424'   # listbox / detail panels
_SURFACE = '#2E2E2E'   # button surface
_HOV     = '#3A3A3A'   # button hover
_PRESS   = '#0078D4'   # accent / pressed
_BORDER  = '#3A3A3A'   # panel border
_TEXT    = '#F0F0F0'
_DIM     = '#888888'
_OK      = '#3DDC6A'
_WARN    = '#FFA040'
_ACCENT  = '#0078D4'
_SEL_BG  = '#0078D4'
_SEL_FG  = '#FFFFFF'


# ── Reusable styled button ────────────────────────────────────────────────────

def _button(parent, text, command, accent=False):
    bg = _PRESS if accent else _SURFACE
    hv = '#1A6BBF' if accent else _HOV
    lbl = tk.Label(
        parent, text=text, font=('Segoe UI', 9),
        bg=bg, fg=_TEXT, padx=12, pady=5,
        cursor='hand2', relief='flat',
    )
    lbl.bind('<Button-1>', lambda _e: command())
    lbl.bind('<Enter>',    lambda _e: lbl.configure(bg=hv))
    lbl.bind('<Leave>',    lambda _e: lbl.configure(bg=bg))
    return lbl


# ── Console log ───────────────────────────────────────────────────────────────
# Messages and warnings go to a console under the buttons instead of pop-ups.
# History is kept here so it survives closing and reopening the window.

_LOG_MAX = 500
_log_lines = []        # (timestamp, message, color)
_log_widget = [None]   # the console Text widget while the window is open


def _write_line(widget, stamp, message, color):
    widget.configure(state='normal')
    widget.insert('end', f'{stamp}  ', ('time',))
    tag = f'c{color}'
    widget.tag_configure(tag, foreground=color)
    widget.insert('end', message.rstrip() + '\n', (tag,))
    widget.configure(state='disabled')
    widget.see('end')


def log(message, color=None):
    """Add a line to the console. Call from the Tk thread only."""
    color = color or _DIM
    stamp = time.strftime('%H:%M:%S')
    _log_lines.append((stamp, message, color))
    del _log_lines[:-_LOG_MAX]
    w = _log_widget[0]
    if w is not None:
        try:
            _write_line(w, stamp, message, color)
        except tk.TclError:
            _log_widget[0] = None


def show_error(title, message, parent=None):
    """Kept for callers outside this file: logs instead of opening a pop-up."""
    log(f'{title}: {message}' if title else message, _WARN)


# ── Main window ───────────────────────────────────────────────────────────────

def build_editor(host, profile_name, on_saved, on_close):
    """Form for editing every field of a saved profile, built inside `host`
    (a frame in the main window). Calls on_close() when it should go away."""
    p = profiles.load()
    if profile_name not in p:
        on_close()
        return
    prof = p[profile_name]

    dlg = host
    tk.Label(dlg, text=f'EDIT  ·  {profile_name}', font=('Segoe UI', 7, 'bold'),
             bg=_PANEL, fg=_DIM, padx=10, pady=8).pack(side='top', anchor='w')

    # ── Scrollable body ───────────────────────────────────────────────────────
    body = tk.Frame(dlg, bg=_BG)
    body.pack(fill='both', expand=True)

    canvas = tk.Canvas(body, bg=_BG, bd=0, highlightthickness=0)
    vsb = tk.Scrollbar(body, orient='vertical', command=canvas.yview)
    canvas.configure(yscrollcommand=vsb.set)
    vsb.pack(side='right', fill='y')
    canvas.pack(side='left', fill='both', expand=True)

    inner = tk.Frame(canvas, bg=_BG)
    cw = canvas.create_window((0, 0), window=inner, anchor='nw')
    inner.bind('<Configure>', lambda _e: canvas.configure(scrollregion=canvas.bbox('all')))
    canvas.bind('<Configure>', lambda e: canvas.itemconfig(cw, width=e.width))
    canvas.bind('<MouseWheel>', lambda e: canvas.yview_scroll(int(-1 * e.delta / 120), 'units'))

    # ── Helpers ───────────────────────────────────────────────────────────────
    _ORIENT_NAMES = ['Landscape', 'Portrait', 'Landscape (flipped)', 'Portrait (flipped)']
    _ORIENT_IDX   = {n: i for i, n in enumerate(_ORIENT_NAMES)}

    def _lbl(parent, text, small=False):
        return tk.Label(parent, text=text, bg=_PANEL, fg=_DIM,
                        font=('Segoe UI', 8 if small else 9))

    def _entry(parent, var, width=7):
        return tk.Entry(parent, textvariable=var, width=width,
                        bg=_SURFACE, fg=_TEXT, insertbackground=_TEXT,
                        relief='flat', font=('Segoe UI', 9),
                        highlightbackground=_BORDER, highlightthickness=1)

    def _option_menu(parent, var, options):
        om = tk.OptionMenu(parent, var, *options)
        om.configure(bg=_SURFACE, fg=_TEXT, activebackground=_HOV,
                     activeforeground=_TEXT, relief='flat', bd=0,
                     font=('Segoe UI', 9), highlightthickness=0)
        om['menu'].configure(tearoff=0, bg=_SURFACE, fg=_TEXT,
                             activebackground=_PRESS, activeforeground='#FFFFFF')
        return om

    # ── Monitor cards ─────────────────────────────────────────────────────────
    mon_vars   = {}   # dev_name -> field vars
    primary_var = tk.StringVar()

    if 'monitors' in prof:
        tk.Label(inner, text='MONITORS', font=('Segoe UI', 8, 'bold'),
                 bg=_BG, fg=_DIM).pack(anchor='w', padx=14, pady=(12, 4))

        for dev_name, m in prof['monitors'].items():
            if m.get('primary'):
                primary_var.set(dev_name)

            card = tk.Frame(inner, bg=_PANEL,
                            highlightbackground=_BORDER, highlightthickness=1)
            card.pack(fill='x', padx=12, pady=4)

            tk.Label(card, text=dev_name, font=('Segoe UI', 8, 'bold'),
                     bg=_PANEL, fg=_DIM).pack(anchor='w', padx=10, pady=(8, 0))
            tk.Label(card, text=m.get('description', ''),
                     font=('Segoe UI', 9), bg=_PANEL, fg=_TEXT).pack(anchor='w', padx=10)

            grid = tk.Frame(card, bg=_PANEL)
            grid.pack(fill='x', padx=10, pady=6)

            v = {}
            # Row 0 labels / Row 1 fields: Width, Height, Refresh
            for col, (label, key) in enumerate([('Width', 'width'), ('Height', 'height'), ('Refresh Hz', 'refresh')]):
                pad_l = 0 if col == 0 else 10
                _lbl(grid, label, small=True).grid(row=0, column=col, sticky='w', padx=(pad_l, 2))
                sv = tk.StringVar(value=str(m.get(key, '')))
                _entry(grid, sv).grid(row=1, column=col, sticky='w', padx=(pad_l, 2), pady=(2, 6))
                v[key] = sv

            # Row 2 labels / Row 3 fields: Pos X, Pos Y, Orientation
            for col, (label, key) in enumerate([('Pos X', 'x'), ('Pos Y', 'y')]):
                pad_l = 0 if col == 0 else 10
                _lbl(grid, label, small=True).grid(row=2, column=col, sticky='w', padx=(pad_l, 2))
                sv = tk.StringVar(value=str(m.get(key, '0')))
                _entry(grid, sv).grid(row=3, column=col, sticky='w', padx=(pad_l, 2), pady=(2, 6))
                v[key] = sv

            orient_sv = tk.StringVar(value=_ORIENT_NAMES[m.get('orientation', 0)])
            _lbl(grid, 'Orientation', small=True).grid(row=2, column=2, sticky='w', padx=(10, 2))
            _option_menu(grid, orient_sv, _ORIENT_NAMES).grid(
                row=3, column=2, sticky='w', padx=(10, 0), pady=(2, 6))
            v['orientation_var'] = orient_sv

            # Primary radio + Active checkbox
            checks = tk.Frame(card, bg=_PANEL)
            checks.pack(fill='x', padx=10, pady=(0, 10))
            tk.Radiobutton(checks, text='Primary', variable=primary_var, value=dev_name,
                           bg=_PANEL, fg=_TEXT, selectcolor=_SURFACE,
                           activebackground=_PANEL, activeforeground=_TEXT,
                           font=('Segoe UI', 9)).pack(side='left', padx=(0, 16))
            active_bv = tk.BooleanVar(value=m.get('active', True))
            tk.Checkbutton(checks, text='Active', variable=active_bv,
                           bg=_PANEL, fg=_TEXT, selectcolor=_SURFACE,
                           activebackground=_PANEL, activeforeground=_TEXT,
                           font=('Segoe UI', 9)).pack(side='left')
            v['active_var'] = active_bv
            mon_vars[dev_name] = v

    # ── Audio card ────────────────────────────────────────────────────────────
    audio_device_var = tk.StringVar()
    audio_devices    = []

    if 'audio' in prof:
        tk.Label(inner, text='AUDIO', font=('Segoe UI', 8, 'bold'),
                 bg=_BG, fg=_DIM).pack(anchor='w', padx=14, pady=(8, 4))

        acard = tk.Frame(inner, bg=_PANEL,
                         highlightbackground=_BORDER, highlightthickness=1)
        acard.pack(fill='x', padx=12, pady=4)

        audio_devices = audio.get_all_playback()
        current_id   = prof['audio'].get('id', '')
        names        = [d['name'] for d in audio_devices] or ['(no devices found)']
        matched      = next((d['name'] for d in audio_devices if d['id'] == current_id),
                            prof['audio'].get('name', names[0]))
        audio_device_var.set(matched if matched in names else names[0])

        arow = tk.Frame(acard, bg=_PANEL)
        arow.pack(fill='x', padx=10, pady=10)
        _lbl(arow, 'Default playback device', small=True).pack(anchor='w', pady=(0, 4))
        _option_menu(arow, audio_device_var, names).pack(fill='x')

    # ── Save / Cancel ─────────────────────────────────────────────────────────
    # Packed ahead of the body so the buttons stay visible in a short window.
    btn_bar = tk.Frame(dlg, bg=_PANEL)
    btn_bar.pack(side='bottom', fill='x', padx=12, pady=8, before=body)
    tk.Frame(dlg, height=1, bg=_BORDER).pack(side='bottom', fill='x', before=body)

    def _save():
        new_mons = {}
        if 'monitors' in prof:
            prim = primary_var.get()
            for dev_name, v in mon_vars.items():
                try:
                    new_mons[dev_name] = {
                        'description': prof['monitors'][dev_name].get('description', ''),
                        'width':       int(v['width'].get()),
                        'height':      int(v['height'].get()),
                        'refresh':     int(v['refresh'].get()),
                        'x':           int(v['x'].get()),
                        'y':           int(v['y'].get()),
                        'orientation': _ORIENT_IDX.get(v['orientation_var'].get(), 0),
                        'primary':     dev_name == prim,
                        'active':      v['active_var'].get(),
                    }
                except ValueError:
                    err_var.set(f'{dev_name}: numbers only, please.')
                    return

        latest = profiles.load()
        latest[profile_name] = {k: v for k, v in prof.items()}  # preserve dpi etc.
        if new_mons:
            latest[profile_name]['monitors'] = new_mons
        if 'audio' in prof and audio_devices:
            chosen = audio_device_var.get()
            dev = next((d for d in audio_devices if d['name'] == chosen), None)
            if dev:
                latest[profile_name]['audio'] = {'id': dev['id'], 'name': dev['name']}
        profiles.save(latest)
        on_close()
        on_saved()

    _button(btn_bar, 'Cancel', on_close).pack(side='left')
    _button(btn_bar, 'Save', _save, accent=True).pack(side='right')
    err_var = tk.StringVar()
    tk.Label(btn_bar, textvariable=err_var, font=('Segoe UI', 9),
             bg=_PANEL, fg=_WARN).pack(side='right', padx=10)


def show_window(root, on_profiles_changed=None, on_quit=None):
    global _window
    if _window is not None:
        try:
            if _window.winfo_exists():
                _window.lift()
                _window.focus_force()
                return
        except Exception:
            pass
    _window = _build_window(root, on_profiles_changed, on_quit)


def _draw_monitor_diagram(canvas, mon_config):
    """Render a scaled monitor-layout diagram onto *canvas*."""
    canvas.delete('all')
    canvas.update_idletasks()
    cw, ch = canvas.winfo_width(), canvas.winfo_height()
    if cw <= 1 or ch <= 1:
        return

    active = {k: v for k, v in mon_config.items() if v.get('active', True)}
    if not active:
        canvas.create_text(cw // 2, ch // 2, text='No active monitors',
                           fill=_DIM, font=('Segoe UI', 9))
        return

    min_x = min(m['x'] for m in active.values())
    min_y = min(m['y'] for m in active.values())
    max_x = max(m['x'] + m['width']  for m in active.values())
    max_y = max(m['y'] + m['height'] for m in active.values())
    span_x, span_y = max_x - min_x or 1, max_y - min_y or 1

    pad = 20
    scale = min((cw - 2 * pad) / span_x, (ch - 2 * pad) / span_y)
    ox = pad + ((cw - 2 * pad) - span_x * scale) / 2 - min_x * scale
    oy = pad + ((ch - 2 * pad) - span_y * scale) / 2 - min_y * scale

    for m in sorted(active.values(), key=lambda x: not x.get('primary')):
        x1 = ox + m['x'] * scale
        y1 = oy + m['y'] * scale
        x2 = x1 + m['width']  * scale
        y2 = y1 + m['height'] * scale
        bw, bh = x2 - x1, y2 - y1

        primary = m.get('primary', False)
        fill    = '#1B3A5C' if primary else '#232323'
        stroke  = '#3A8FD8' if primary else '#404040'

        # Drop shadow
        canvas.create_rectangle(x1 + 3, y1 + 3, x2 + 3, y2 + 3,
                                 fill='#0D0D0D', outline='')
        # Monitor body
        canvas.create_rectangle(x1, y1, x2, y2, fill=fill, outline=stroke, width=1)

        # Stand (only if tall enough to draw)
        if bh > 24 and bw > 20:
            sw = max(bw * 0.15, 6)
            canvas.create_rectangle(
                (x1 + x2) / 2 - sw / 2, y2,
                (x1 + x2) / 2 + sw / 2, y2 + max(bh * 0.08, 3),
                fill=stroke, outline='')
            canvas.create_rectangle(
                (x1 + x2) / 2 - sw, y2 + max(bh * 0.08, 3),
                (x1 + x2) / 2 + sw, y2 + max(bh * 0.08, 3) + 2,
                fill=stroke, outline='')

        mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        if bw > 36 and bh > 18:
            res = f"{m['width']}×{m['height']}"
            hz  = f"{m['refresh']} Hz"
            canvas.create_text(mx, my - (7 if bh > 32 else 0),
                               text=res, fill=_TEXT, font=('Segoe UI', 7), anchor='center')
            if bh > 32:
                canvas.create_text(mx, my + 7,
                                   text=hz, fill='#6699BB', font=('Segoe UI', 6), anchor='center')


def _make_header_icon(size=28):
    img = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    s = size / 32
    # Left monitor
    lw = int(max(1, round(s)))
    d.rectangle([round(1*s), round(4*s), round(13*s), round(20*s)],
                fill='#0D1117', outline='#0078D4', width=lw)
    d.rectangle([round(2*s+lw), round(5*s+lw), round(13*s-lw), round(20*s-lw)],
                fill='#0F2A45')
    d.rectangle([round(6*s), round(20*s), round(8*s), round(24*s)], fill='#555555')
    d.rectangle([round(4*s), round(24*s), round(10*s), round(26*s)], fill='#555555')
    # Right monitor
    d.rectangle([round(19*s), round(4*s), round(31*s), round(20*s)],
                fill='#0D1117', outline='#0078D4', width=lw)
    d.rectangle([round(19*s+lw), round(5*s+lw), round(31*s-lw), round(20*s-lw)],
                fill='#0F2A45')
    d.rectangle([round(24*s), round(20*s), round(26*s), round(24*s)], fill='#555555')
    d.rectangle([round(22*s), round(24*s), round(28*s), round(26*s)], fill='#555555')
    return ImageTk.PhotoImage(img)


def _build_window(root, on_profiles_changed, on_quit=None):
    win = tk.Toplevel(root)
    win.title('Setup Switcher')
    win.geometry('760x620')
    win.minsize(560, 500)
    win.configure(bg=_BG)

    # ── Header ────────────────────────────────────────────────────────────────
    hdr = tk.Frame(win, bg='#111111')
    hdr.pack(side='top', fill='x')
    _hdr_icon = _make_header_icon(28)
    hdr_lbl = tk.Label(hdr, text='  Setup Switcher', image=_hdr_icon, compound='left',
                       font=('Segoe UI', 11, 'bold'),
                       bg='#111111', fg=_TEXT, padx=16, pady=10)
    hdr_lbl.image = _hdr_icon  # prevent GC
    hdr_lbl.pack(side='left')

    # ── Footer (packed before content so expand=True doesn't swallow it) ──────
    console_box = tk.Frame(win, bg=_BG)
    console_box.pack(side='bottom', fill='x', padx=12, pady=(0, 10))
    console = tk.Text(console_box, height=7, wrap='word', font=('Consolas', 9),
                      bg='#111111', fg=_TEXT, relief='flat', bd=0, padx=8, pady=6,
                      highlightthickness=1, highlightbackground=_BORDER,
                      cursor='arrow', state='disabled')
    console_sb = tk.Scrollbar(console_box, orient='vertical', command=console.yview)
    console.configure(yscrollcommand=console_sb.set)
    console_sb.pack(side='right', fill='y')
    console.pack(side='left', fill='both', expand=True)
    console.tag_configure('time', foreground='#5A5A5A')
    # Read-only, but text can still be selected and copied with Ctrl+C.
    console.bind('<Button-1>', lambda _e: console.focus_set())
    for _stamp, _msg, _color in _log_lines:
        _write_line(console, _stamp, _msg, _color)
    _log_widget[0] = console

    # Answer bar: questions (names, confirmations, hotkey capture) appear
    # here, between the buttons and the console, instead of in pop-ups.
    prompt = tk.Frame(win, bg='#1E2A36', highlightthickness=1,
                      highlightbackground=_ACCENT)
    _prompt_cancel = [None]

    def _prompt_close():
        cb = _prompt_cancel[0]
        _prompt_cancel[0] = None
        for w in prompt.winfo_children():
            w.destroy()
        prompt.pack_forget()
        if cb:
            cb()

    def _prompt_open(text, on_cancel=None):
        """Show the bar with `text`; returns the row to add controls to."""
        _prompt_close()
        _prompt_cancel[0] = on_cancel
        prompt.pack(side='bottom', fill='x', padx=12, pady=(0, 8), after=console_box)
        tk.Label(prompt, text=text, font=('Segoe UI', 9), bg='#1E2A36', fg=_TEXT,
                 padx=10, pady=8).pack(side='left')
        return prompt

    def _prompt_buttons(ok_text, on_ok, accent=True):
        _button(prompt, 'Cancel', _prompt_close).pack(side='right', padx=(0, 8), pady=6)
        _button(prompt, ok_text, on_ok, accent=accent).pack(side='right', padx=(0, 6), pady=6)

    def ask_text(question, initial, on_ok):
        _prompt_open(question)
        var = tk.StringVar(value=initial)
        ent = tk.Entry(prompt, textvariable=var, width=28, bg=_SURFACE, fg=_TEXT,
                       insertbackground=_TEXT, relief='flat', font=('Segoe UI', 9),
                       highlightbackground=_BORDER, highlightthickness=1)
        ent.pack(side='left', padx=(0, 8))

        def ok():
            value = var.get().strip()
            if not value:
                return
            _prompt_close()
            on_ok(value)

        _prompt_buttons('OK', ok)
        ent.bind('<Return>', lambda _e: ok())
        ent.bind('<Escape>', lambda _e: _prompt_close())
        ent.focus_set()
        ent.select_range(0, 'end')

    def confirm(question, ok_text, on_ok):
        _prompt_open(question)

        def ok():
            _prompt_close()
            on_ok()

        _prompt_buttons(ok_text, ok)
        prompt.focus_set()
        prompt.bind('<Return>', lambda _e: ok())
        prompt.bind('<Escape>', lambda _e: _prompt_close())

    bottom = tk.Frame(win, bg=_BG)
    bottom.pack(side='bottom', fill='x', padx=12, pady=(8, 8))

    tk.Frame(win, height=1, bg=_BORDER).pack(side='bottom', fill='x')

    def _set_status(msg, color=_DIM):
        log(msg, color)

    # ── Audio quick-select strip ──────────────────────────────────────────────
    tk.Frame(win, height=1, bg=_BORDER).pack(side='top', fill='x')
    astrip = tk.Frame(win, bg='#1E1E1E')
    astrip.pack(side='top', fill='x', padx=12, pady=5)

    tk.Label(astrip, text='AUDIO', font=('Segoe UI', 7, 'bold'),
             bg='#1E1E1E', fg=_DIM).pack(side='left', padx=(0, 10))

    _adevices    = audio.get_all_playback()
    _anames      = [d['name'] for d in _adevices] if _adevices else ['(no devices found)']
    _acur_id     = audio.get_current().get('id', '')
    _acur_name   = next((d['name'] for d in _adevices if d['id'] == _acur_id), _anames[0])
    audio_sel_var = tk.StringVar(value=_acur_name)

    aom = tk.OptionMenu(astrip, audio_sel_var, *_anames)
    aom.configure(bg=_SURFACE, fg=_TEXT, activebackground=_HOV, activeforeground=_TEXT,
                  relief='flat', bd=0, font=('Segoe UI', 9), highlightthickness=0)
    aom['menu'].configure(tearoff=0, bg=_SURFACE, fg=_TEXT,
                          activebackground=_PRESS, activeforeground='#FFFFFF')
    aom.pack(side='left', padx=(0, 8))

    def _apply_audio_strip():
        chosen = audio_sel_var.get()
        dev = next((d for d in _adevices if d['name'] == chosen), None)
        if dev:
            err = audio.apply(dev)
            _set_status(f'Audio error: {err}', _WARN) if err else _set_status(f'Audio → "{chosen}".', _OK)

    _button(astrip, 'Set', _apply_audio_strip).pack(side='left')
    tk.Frame(win, height=1, bg=_BORDER).pack(side='top', fill='x')

    _audio_poll_id = [None]

    def _poll_audio():
        new_devices = audio.get_all_playback()
        new_names = [d['name'] for d in new_devices] if new_devices else ['(no devices found)']
        if new_names != _anames:
            _adevices[:] = new_devices
            _anames[:] = new_names
            menu = aom['menu']
            menu.delete(0, 'end')
            for n in _anames:
                menu.add_command(label=n, command=lambda v=n: audio_sel_var.set(v))
            if audio_sel_var.get() not in _anames:
                audio_sel_var.set(_anames[0] if _anames else '')
        cur_id = audio.get_current().get('id', '')
        cur_name = next((d['name'] for d in _adevices if d['id'] == cur_id), '')
        if cur_name and cur_name != audio_sel_var.get():
            audio_sel_var.set(cur_name)
        _audio_poll_id[0] = win.after(2000, _poll_audio)

    _audio_poll_id[0] = win.after(2000, _poll_audio)

    # ── Content (left + right panes) ──────────────────────────────────────────
    content = tk.Frame(win, bg=_BG)
    content.pack(side='top', fill='both', expand=True, padx=10, pady=10)
    content.columnconfigure(1, weight=1)
    content.rowconfigure(0, weight=1)

    # ── Left: canvas-based profile list ───────────────────────────────────────
    left_panel = tk.Frame(content, bg=_PANEL,
                          highlightbackground=_BORDER, highlightthickness=1)
    left_panel.grid(row=0, column=0, sticky='nsew', padx=(0, 8))
    left_panel.rowconfigure(1, weight=1)
    left_panel.columnconfigure(0, weight=1)

    tk.Label(left_panel, text='PROFILES', font=('Segoe UI', 7, 'bold'),
             bg=_PANEL, fg=_DIM, padx=10, pady=8).grid(row=0, column=0,
             columnspan=2, sticky='w')

    _ITEM_H   = 56
    _items    = []          # sorted profile names
    _prof_db  = {}          # name -> prof dict
    _selected = [None]
    _hover    = [None]

    cv_list = tk.Canvas(left_panel, bg=_PANEL, bd=0, highlightthickness=0,
                        width=200)
    cv_list.grid(row=1, column=0, sticky='nsew', pady=(0, 4))

    _drawing = [False]

    def _list_draw():
        if _drawing[0]:
            return
        w = cv_list.winfo_width()
        if w <= 1:                      # not yet laid out — wait for Configure
            return
        _drawing[0] = True
        try:
            cv_list.delete('all')
            cv_list.configure(scrollregion=(0, 0, w, max(len(_items) * _ITEM_H, 1)))
            for i, name in enumerate(_items):
                y    = i * _ITEM_H
                sel  = name == _selected[0]
                hov  = name == _hover[0]
                bg   = '#2C2C2C' if sel else (_SURFACE if hov else _PANEL)
                cv_list.create_rectangle(0, y, w, y + _ITEM_H, fill=bg, outline='')
                if sel:
                    cv_list.create_rectangle(0, y + 6, 3, y + _ITEM_H - 6,
                                             fill=_ACCENT, outline='')
                cv_list.create_text(
                    14, y + _ITEM_H // 2 - 8, anchor='w', text=name,
                    fill=_TEXT, font=('Segoe UI', 10, 'bold' if sel else ''))
                prof  = _prof_db.get(name, {})
                n_m   = sum(1 for m in prof.get('monitors', {}).values() if m.get('active', True))
                aname = prof.get('audio', {}).get('name', '')
                short = (aname[:18] + '…') if len(aname) > 20 else aname
                sub   = f"{n_m} monitor{'s' if n_m != 1 else ''}"
                if short:
                    sub += f"  ·  {short}"
                cv_list.create_text(
                    14, y + _ITEM_H // 2 + 8, anchor='w', text=sub,
                    fill='#555555' if not sel else '#7799AA',
                    font=('Segoe UI', 8))
                cv_list.create_line(10, y + _ITEM_H - 1, w - 10, y + _ITEM_H - 1,
                                    fill=_BORDER)
        finally:
            _drawing[0] = False

    def _list_idx(y):
        return int(cv_list.canvasy(y) / _ITEM_H)

    def _list_click(e):
        idx = _list_idx(e.y)
        if 0 <= idx < len(_items):
            if _editing[0] and _editing[0] != _items[idx]:
                _close_editor()
            _selected[0] = _items[idx]
            _list_draw()
            _show_details(_selected[0])

    def _list_double(_e):
        cmd_apply()

    def _list_motion(e):
        idx    = _list_idx(e.y)
        new_hv = _items[idx] if 0 <= idx < len(_items) else None
        if new_hv != _hover[0]:
            _hover[0] = new_hv
            _list_draw()

    def _list_leave(_e):
        _hover[0] = None
        _list_draw()

    cv_list.bind('<Button-1>',        _list_click)
    cv_list.bind('<Double-Button-1>', _list_double)
    cv_list.bind('<Motion>',          _list_motion)
    cv_list.bind('<Leave>',           _list_leave)
    cv_list.bind('<Configure>',       lambda _e: cv_list.after_idle(_list_draw))
    cv_list.bind('<MouseWheel>',
                 lambda e: cv_list.yview_scroll(int(-1 * e.delta / 120), 'units'))

    def _selected_name():
        return _selected[0]

    # ── Right: detail panel ───────────────────────────────────────────────────
    right_panel = tk.Frame(content, bg=_PANEL,
                           highlightbackground=_BORDER, highlightthickness=1)
    right_panel.grid(row=0, column=1, sticky='nsew')

    tk.Label(right_panel, text='DETAILS', font=('Segoe UI', 7, 'bold'),
             bg=_PANEL, fg=_DIM, padx=10, pady=8).pack(anchor='w')

    # Monitor layout diagram
    diag = tk.Canvas(right_panel, height=140, bg='#111111',
                     bd=0, highlightthickness=0)
    diag.pack(fill='x', padx=8, pady=(0, 6))

    tk.Frame(right_panel, height=1, bg=_BORDER).pack(fill='x', padx=8)

    _ORIENT = {0: 'Landscape', 1: 'Portrait',
               2: 'Landscape (flipped)', 3: 'Portrait (flipped)'}

    detail_font = ('Cascadia Code', 9) if _font_exists('Cascadia Code') else ('Consolas', 9)
    detail = tk.Text(
        right_panel, font=detail_font, state='disabled',
        bg=_PANEL, fg=_TEXT, relief='flat', bd=0, highlightthickness=0,
        wrap='word', padx=12, pady=8, insertbackground=_TEXT,
    )
    detail.pack(fill='both', expand=True)

    # The edit form covers the details panel while it's open.
    edit_host = tk.Frame(right_panel, bg=_PANEL)
    _editing = [None]

    def _close_editor():
        _editing[0] = None
        for w in edit_host.winfo_children():
            w.destroy()
        edit_host.place_forget()

    # ── Helpers ───────────────────────────────────────────────────────────────
    def refresh_list(select_name=None):
        p = profiles.load()
        _items.clear()
        _prof_db.clear()
        for name in sorted(p):
            _items.append(name)
            _prof_db[name] = p[name]
        if select_name and select_name in _items:
            _selected[0] = select_name
            _show_details(select_name)
        else:
            _selected[0] = _selected[0] if _selected[0] in _items else None
            _show_details(_selected[0])
        _list_draw()

    def _show_details(name):
        # Clear diagram
        diag.delete('all')
        detail.configure(state='normal')
        detail.delete('1.0', 'end')
        if name is None:
            detail.configure(state='disabled')
            return
        prof = _prof_db.get(name, {})

        # Draw diagram
        if 'monitors' in prof:
            diag.update_idletasks()
            _draw_monitor_diagram(diag, prof['monitors'])

        # Text details
        detail.tag_configure('head',  font=('Segoe UI', 8, 'bold'), foreground=_DIM,
                             spacing1=6, spacing3=4)
        detail.tag_configure('row',   font=detail_font, foreground=_TEXT, spacing1=1)
        detail.tag_configure('sub',   font=('Segoe UI', 8), foreground='#666666',
                             spacing1=1, lmargin1=16, lmargin2=16)

        if 'monitors' in prof:
            detail.insert('end', 'MONITORS\n', 'head')
            for dev, m in prof['monitors'].items():
                pri  = '  ●' if m.get('primary') else ''
                tag  = '  [off]' if not m.get('active', True) else ''
                detail.insert('end', f"  {m.get('description', dev)}{pri}{tag}\n", 'row')
                if m.get('active', True):
                    orient = _ORIENT.get(m.get('orientation', 0), '')
                    detail.insert('end',
                        f"    {m['width']}×{m['height']} @ {m['refresh']} Hz"
                        f"    {orient}    ({m['x']}, {m['y']})\n", 'sub')

        if 'audio' in prof:
            a = prof['audio']
            detail.insert('end', '\nAUDIO\n', 'head')
            detail.insert('end', f"  {a.get('name', a.get('id', '—'))}\n", 'row')

        hk = prof.get('hotkey', '')
        detail.insert('end', '\nHOTKEY\n', 'head')
        detail.insert('end', f"  {hk if hk else '(none)'}\n", 'row')

        detail.configure(state='disabled')

    # ── Commands ──────────────────────────────────────────────────────────────
    def cmd_save():
        ask_text('Save current setup as:', _selected_name() or '', _do_save)

    def _do_save(name):
        p = profiles.load()
        p[name] = {'monitors': monitors.get_current(),
                   'dpi': monitors.get_dpi(), 'audio': audio.get_current()}
        profiles.save(p)
        refresh_list(select_name=name)
        if on_profiles_changed:
            on_profiles_changed()
        _set_status(f'Saved "{name}".', _DIM)

    def cmd_apply():
        name = _selected_name()
        if not name:
            _set_status('Select a profile first.', _DIM)
            return
        prof = _prof_db.get(name, {})
        # Work happens on a background thread (driver resets can take a while);
        # it reports through `state`, which this window polls on its own thread.
        state = {'done': False, 'errs': [], 'busy': False, 'reset': None}

        def _on_reset(attempt, _problems):
            state['reset'] = attempt

        def _work():
            try:
                if 'monitors' in prof:
                    result = monitors.apply_with_recovery(
                        prof['monitors'], prof.get('dpi'), on_reset=_on_reset)
                    if result is None:
                        state['busy'] = True
                        return
                    state['errs'].extend(result)
                if 'audio' in prof:
                    err = audio.apply(prof['audio'])
                    if err:
                        state['errs'].append(err)
            except Exception as exc:
                state['errs'].append(f'Error: {exc}')
            finally:
                state['done'] = True

        shown_reset = [None]

        def _check():
            if not win.winfo_exists():
                return
            if state['reset'] != shown_reset[0]:
                shown_reset[0] = state['reset']
                _set_status(f'"{name}" didn\'t switch. Resetting graphics driver '
                            f'(try {state["reset"]})...', _WARN)
            if not state['done']:
                win.after(200, _check)
                return
            if state['busy']:
                _set_status('A switch is already in progress.', _DIM)
            elif state['errs']:
                _set_status(f'"{name}" applied with warnings:', _WARN)
                for err in state['errs']:
                    _set_status(f'  {err}', _WARN)
            else:
                _set_status(f'"{name}" applied successfully.', _OK)

        _set_status(f'Applying "{name}"...', _DIM)
        threading.Thread(target=_work, daemon=True).start()
        win.after(200, _check)

    def cmd_rename():
        name = _selected_name()
        if not name:
            _set_status('Select a profile first.', _DIM)
            return

        def do(new):
            if new == name:
                return
            p = profiles.load()
            if new in p:
                _set_status(f'A profile called "{new}" already exists.', _WARN)
                return
            p[new] = p.pop(name)
            profiles.save(p)
            _close_editor()
            refresh_list(select_name=new)
            if on_profiles_changed:
                on_profiles_changed()
            _set_status(f'Renamed "{name}" to "{new}".', _DIM)

        ask_text(f'Rename "{name}" to:', name, do)

    def cmd_delete():
        name = _selected_name()
        if not name:
            _set_status('Select a profile first.', _DIM)
            return

        def do():
            p = profiles.load()
            p.pop(name, None)
            profiles.save(p)
            _close_editor()
            _selected[0] = None
            refresh_list()
            if on_profiles_changed:
                on_profiles_changed()
            _set_status(f'Deleted "{name}".', _DIM)

        confirm(f'Delete "{name}"?', 'Delete', do)

    def cmd_edit():
        name = _selected_name()
        if not name:
            _set_status('Select a profile first.', _DIM)
            return
        _close_editor()
        _prompt_close()
        _editing[0] = name
        edit_host.place(x=0, y=0, relwidth=1, relheight=1)
        build_editor(edit_host, name,
                     on_saved=lambda: (refresh_list(select_name=name),
                                       on_profiles_changed and on_profiles_changed(),
                                       _set_status(f'Saved changes to "{name}".', _OK)),
                     on_close=_close_editor)

    def cmd_hotkey():
        name = _selected_name()
        if not name:
            _set_status('Select a profile first.', _DIM)
            return
        if not hotkeys.is_available():
            _set_status('Hotkeys unavailable: the "keyboard" package is not installed. '
                        'Run: pip install keyboard', _WARN)
            return

        cancelled = [False]
        _prompt_open(f'Press a key for "{name}"…   (Esc to cancel · Delete to clear)',
                     on_cancel=lambda: cancelled.__setitem__(0, True))

        def _finish(after):
            # Called on the keyboard thread: hand back to the Tk thread.
            def run():
                if cancelled[0]:
                    return
                _prompt_cancel[0] = None
                _prompt_close()
                after()
            win.after(0, run)

        def _on_key(key_name):
            if cancelled[0] or key_name is None:
                return
            if key_name.lower() == 'escape':
                _finish(lambda: None)
                return
            if key_name.lower() == 'delete':
                hotkeys.assign(name, '')
                def _after_clear():
                    refresh_list(select_name=name)
                    _set_status(f'Hotkey cleared for "{name}".', _DIM)
                    if on_profiles_changed:
                        on_profiles_changed()
                _finish(_after_clear)
                return
            hotkeys.assign(name, key_name)
            def _after_assign(k=key_name):
                refresh_list(select_name=name)
                _set_status(f'Hotkey "{k}" assigned to "{name}".', _OK)
                if on_profiles_changed:
                    on_profiles_changed()
            _finish(_after_assign)

        _button(prompt, 'Cancel', _prompt_close).pack(side='right', padx=(0, 8), pady=6)
        hotkeys.capture_next_key(_on_key)

    for text, cmd, accent in [
        ('Save Current', cmd_save,     False),
        ('Apply',        cmd_apply,    True),
        ('Edit...',      cmd_edit,     False),
        ('Hotkey...',    cmd_hotkey,   False),
        ('Rename',       cmd_rename,   False),
        ('Delete',       cmd_delete,   False),
    ]:
        _button(bottom, text, cmd, accent=accent).pack(side='left', padx=(0, 6))

    if on_quit:
        def cmd_quit():
            def do():
                on_close()
                on_quit()
            confirm('Quit Setup Switcher?', 'Quit', do)
        _button(bottom, 'Quit', cmd_quit).pack(side='right', padx=(6, 0))

    startup_var = tk.BooleanVar(value=startup.is_enabled())

    def _toggle_startup():
        try:
            if startup_var.get():
                startup.enable()
            else:
                startup.disable()
        except Exception as exc:
            _set_status(f'Startup error: {exc}', _WARN)
            startup_var.set(not startup_var.get())

    tk.Checkbutton(
        bottom, text='Start with Windows',
        variable=startup_var, command=_toggle_startup,
        font=('Segoe UI', 9), bg=_BG, fg=_DIM, selectcolor=_SURFACE,
        activebackground=_BG, activeforeground=_TEXT, bd=0, highlightthickness=0,
    ).pack(side='right')

    # ── Cleanup ───────────────────────────────────────────────────────────────
    def on_close():
        global _window
        _window = None
        _log_widget[0] = None
        if _audio_poll_id[0]:
            win.after_cancel(_audio_poll_id[0])
        win.destroy()

    win.protocol('WM_DELETE_WINDOW', on_close)
    refresh_list()
    win.focus_force()
    # Redraw diagram once window is fully laid out
    win.after(50, lambda: _selected[0] and _show_details(_selected[0]))
    return win


def _font_exists(name):
    try:
        import tkinter.font as tkfont
        return name in tkfont.families()
    except Exception:
        return False
