# Setup Switcher

A Windows tray app that saves your monitor and sound setup as named profiles, then switches between them in one click or with a hotkey. Handy if you go back and forth between a desk setup and a TV.

## Features

- Each profile remembers which monitors are on, their resolution, refresh rate, position and orientation, which one is the main display, display scaling, and the default playback device
- Switch from the tray icon, the main window or a global hotkey
- Checks that the new layout really took effect. If it didn't, the app restarts the graphics driver (the same as pressing Ctrl+Win+Shift+B) and tries again, up to twice
- Waits a few seconds for HDMI audio to appear after a screen turns on
- Change the default playback device from the tray without switching profile
- Edit a saved profile by hand
- Can start with Windows
- A small command line, so other programs can switch profiles

## Install

You need Windows and [Python 3](https://python.org), with **Add Python to PATH** checked during installation.

1. Clone this repo, or download it with **Code → Download ZIP** and extract it.
2. Run `install.bat` to install the Python packages it uses.
3. Run `run.bat` to start the app. Its window opens, and its icon appears in the system tray.

## Use

1. Set up your monitors and sound the way you want them in Windows.
2. Click **Save Current** and give the profile a name.
3. Repeat for each setup.
4. To switch, select a profile and click **Apply**, or pick it from the tray menu.

To switch from the keyboard, select a profile and use the hotkey button to assign a key.

The screens may go black for several seconds if the graphics driver has to restart.

Profiles are saved in `profiles.json`, next to the app. Git ignores that file because it describes your own hardware.

## Command line

```
python cli.py status          # list the profiles, and which one matches the current displays
python cli.py apply "TV"      # switch to a profile
```

Both print one line of JSON. `apply` exits with code 1 if the switch didn't work. [PC Console Turbo GT](https://github.com/manseauj-commits/pc-console-turbo-gt) can use this to switch profiles.

## License

[MIT](LICENSE)
