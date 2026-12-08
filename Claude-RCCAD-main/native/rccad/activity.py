"""Ślad ostatnich czynności programu (activity.log obok crash.log): po awarii widać, jakie zadania w tle i tryby pracy były uruchomione tuż przed nią.
Zapis jest tani (jedna linia, bez blokowania okna) i nigdy nie zgłasza błędu."""
import os
import threading
import time

_lock = threading.Lock()
_file = None
_LIMIT = 300_000
folder = None            # folder z activity.log (ustawiany w start) - stąd raport wydajności bierze dzienniki
last_action = ''         # ostatnia zapisana czynność (do opisu zacięć okna)


def start(folder):
    """Otwiera activity.log w folderze (poprzedni, jeśli jest duży, zostaje jako activity.old)."""
    global _file
    try:
        globals()['folder'] = folder
        path = os.path.join(folder, 'activity.log')
        if os.path.exists(path) and os.path.getsize(path) > _LIMIT:
            os.replace(path, os.path.join(folder, 'activity.old'))
        _file = open(path, 'a', buffering=1, encoding='utf-8')
        note('=== start ===')
    except Exception:
        _file = None


def note(text):
    global last_action
    if _file is None:
        return
    try:
        if not text.startswith(('zacięcie', 'klatki', 'zadanie koniec')):
            last_action = text.split(' | ')[0][:90]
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


def system_info(gl=''):
    """Jedna linia o sprzęcie i środowisku (procesor, pamięć, system, wersje, karta graficzna) - na początku raportu wydajności."""
    try:
        import platform
        parts = [f'procesor={platform.processor() or platform.machine()}', f'rdzenie={os.cpu_count()}']
        try:
            if os.name == 'nt':
                import ctypes

                class Status(ctypes.Structure):
                    _fields_ = [('l', ctypes.c_ulong), ('load', ctypes.c_ulong), ('total', ctypes.c_ulonglong), ('free', ctypes.c_ulonglong),
                                ('tp', ctypes.c_ulonglong), ('fp', ctypes.c_ulonglong), ('tv', ctypes.c_ulonglong), ('fv', ctypes.c_ulonglong),
                                ('ex', ctypes.c_ulonglong)]
                status = Status()
                status.l = ctypes.sizeof(status)
                ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
                parts.append(f'RAM={status.total / 2 ** 30:.1f} GB')
            else:
                with open('/proc/meminfo') as f:
                    parts.append(f'RAM={int(f.readline().split()[1]) / 2 ** 20:.1f} GB')
        except Exception:
            pass
        try:
            from . import __version__
            parts.append(f'wersja={__version__}')
        except Exception:
            pass
        parts += [f'system={platform.platform()}', f'python={platform.python_version()}']
        if gl:
            parts.append(f'grafika={gl}')
        note('system: ' + ' | '.join(parts))
    except Exception:
        pass


class Watchdog:
    """Czuwa nad wątkiem okna: zegar co 50 ms; gdy zdarzenie spóźni się o ponad 250 ms, okno było zablokowane - zapis z czasem
    i ostatnią czynnością (np. ofset liczony w wątku okna). Zapis jest tani i nigdy nie zgłasza błędu."""
    LIMIT = .25

    def __init__(self, parent=None):
        from PySide6.QtCore import QTimer
        self._last = time.monotonic()
        self.timer = QTimer(parent)
        self.timer.setInterval(50)
        self.timer.timeout.connect(self._tick)

    def start(self):
        self._last = time.monotonic()
        self.timer.start()

    def _tick(self):
        now = time.monotonic()
        late = now - self._last - .05
        self._last = now
        if late > self.LIMIT:
            note(f'zacięcie okna: {late:.2f} s | po: {last_action}')


class Frames:
    """Czas klatek widoku (strona CPU, bez GPU) w oknach po 5 s; zapis tylko, gdy któraś klatka była wolna (>50 ms)."""
    WINDOW = 5.0
    SLOW = .05

    def __init__(self):
        self._t0 = time.monotonic()
        self._n = 0
        self._sum = 0.0
        self._max = 0.0

    def record(self, seconds, triangles=lambda: 0):
        self._n += 1
        self._sum += seconds
        self._max = max(self._max, seconds)
        now = time.monotonic()
        if now - self._t0 >= self.WINDOW:
            if self._max > self.SLOW:
                note(f'klatki: {self._n} w {now - self._t0:.1f} s | średnio {self._sum / self._n * 1000:.1f} ms | maks {self._max * 1000:.0f} ms | trójkąty={triangles()}')
            self._t0, self._n, self._sum, self._max = now, 0, 0.0, 0.0
