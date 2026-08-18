import json
import os

_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'profiles.json')


def load():
    if not os.path.exists(_FILE):
        return {}
    try:
        with open(_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}


def save(data):
    with open(_FILE, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2)
