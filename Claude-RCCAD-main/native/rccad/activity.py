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


def memory_mb():
    """Zajętość pamięci procesu w MB (Windows: GetProcessMemoryInfo, Linux: /proc); None, gdy nie da się ustalić."""
    try:
        if os.name == 'nt':
            import ctypes
            from ctypes import wintypes

            class Counters(ctypes.Structure):
                _fields_ = [('cb', wintypes.DWORD), ('PageFaultCount', wintypes.DWORD), ('PeakWorkingSetSize', ctypes.c_size_t),
                            ('WorkingSetSize', ctypes.c_size_t), ('QuotaPeakPagedPoolUsage', ctypes.c_size_t), ('QuotaPagedPoolUsage', ctypes.c_size_t),
                            ('QuotaPeakNonPagedPoolUsage', ctypes.c_size_t), ('QuotaNonPagedPoolUsage', ctypes.c_size_t),
                            ('PagefileUsage', ctypes.c_size_t), ('PeakPagefileUsage', ctypes.c_size_t)]
            counters = Counters()
            counters.cb = ctypes.sizeof(counters)
            ctypes.windll.psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
            handle = ctypes.windll.kernel32.GetCurrentProcess()
            if ctypes.windll.psapi.GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.cb):
                return round(counters.WorkingSetSize / 1048576)
            return None
        with open('/proc/self/statm') as f:
            return round(int(f.read().split()[1]) * os.sysconf('SC_PAGE_SIZE') / 1048576)
    except Exception:
        return None


def scene(bodies):
    """Jedna linia opisu modelu: liczba brył według rodzaju i łączna liczba trójkątów siatek (tanio, bez przeliczania geometrii)."""
    try:
        kinds, triangles = {}, 0
        for body in bodies:
            kinds[body.kind] = kinds.get(body.kind, 0) + 1
            mesh = getattr(body, 'mesh', None)
            if mesh is not None:
                triangles += len(mesh.triangles)
        return ' '.join(f'{k}={v}' for k, v in sorted(kinds.items())) + f' trójkąty={triangles}'
    except Exception:
        return '?'


def operation(kind, label, bodies, selected=()):
    """Zapis przed ciężką operacją (wyciągnięcie, wycięcie, operacje logiczne, podglądy): co liczymy, na jakim modelu i ile pamięci zajmuje program."""
    note(f"{kind}: {label} | {scene(bodies)} | zaznaczone={len(selected)} | pamięć={memory_mb()} MB")


def finished(kind, label, started, ok=True, detail=''):
    note(f"{kind} koniec: {label} | {'ok' if ok else 'BŁĄD'} | {time.monotonic() - started:.2f} s | pamięć={memory_mb()} MB{' | ' + detail if detail else ''}")
