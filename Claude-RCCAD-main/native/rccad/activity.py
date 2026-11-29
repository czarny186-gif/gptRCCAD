"""Ślad ostatnich czynności programu (activity.log obok crash.log): po awarii widać, jakie zadania w tle i tryby pracy były uruchomione tuż przed nią.
Zapis jest tani (jedna linia, bez blokowania okna) i nigdy nie zgłasza błędu."""
import os
import threading
import time

_lock = threading.Lock()
_file = None
_LIMIT = 300_000


def start(folder):
    """Otwiera activity.log w folderze (poprzedni, jeśli jest duży, zostaje jako activity.old)."""
    global _file
    try:
        path = os.path.join(folder, 'activity.log')
        if os.path.exists(path) and os.path.getsize(path) > _LIMIT:
            os.replace(path, os.path.join(folder, 'activity.old'))
        _file = open(path, 'a', buffering=1, encoding='utf-8')
        note('=== start ===')
    except Exception:
        _file = None


def note(text):
    if _file is None:
        return
    try:
        with _lock:
            _file.write(f"{time.strftime('%H:%M:%S')}.{int(time.time() * 1000) % 1000:03d} [{threading.get_ident() % 100000}] {text}\n")
    except Exception:
        pass
