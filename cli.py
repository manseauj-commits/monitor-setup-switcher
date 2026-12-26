"""Command line for other programs (such as PC Console Turbo GT) to use Setup Switcher's profiles.

  python cli.py status          -> {"profiles": [...], "current": "TV" or null}
  python cli.py apply <name>    -> {"ok": true, "warnings": [...]}   (exit code 1 when it didn't apply)

Prints one line of JSON. "current" is the profile whose displays match what's on now (which
monitors are on, their resolution and which is main), the same check the switcher uses to confirm
a switch. Applying works like choosing the profile in the tray menu, driver-reset retries included.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import audio  # noqa: E402
import monitors  # noqa: E402
import profiles  # noqa: E402


def status():
    p = profiles.load()
    current = next((name for name, prof in sorted(p.items())
                    if prof.get('monitors') and not monitors.verify(prof['monitors'])), None)
    return {'profiles': sorted(p), 'current': current}


def apply(name):
    p = profiles.load()
    if name not in p:
        return {'ok': False, 'warnings': [f'No profile named "{name}"']}
    prof, warnings = p[name], []
    if 'monitors' in prof:
        result = monitors.apply_with_recovery(prof['monitors'], prof.get('dpi'))
        if result is None:
            return {'ok': False, 'warnings': ['Another switch is already running']}
        warnings.extend(result)
    if 'audio' in prof:
        err = audio.apply(prof['audio'])
        if err:
            warnings.append(err)
    ok = not monitors.verify(prof['monitors']) if 'monitors' in prof else True
    return {'ok': ok, 'warnings': warnings}


def main(argv):
    if len(argv) >= 1 and argv[0] == 'status':
        out = status()
    elif len(argv) >= 2 and argv[0] == 'apply':
        out = apply(argv[1])
    else:
        print(__doc__, file=sys.stderr)
        return 2
    print(json.dumps(out))
    return 0 if out.get('ok', True) else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
