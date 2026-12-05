"""Entry point for Python and PyInstaller; never starts a web browser/server."""
import argparse
import json
import logging
import os
from pathlib import Path
import sys
import traceback

# Wersja okienkowa (PyInstaller --windowed) nie ma konsoli: sys.stdout / sys.stderr są puste, a procesy pomocnicze (multiprocessing)
# i biblioteki piszące na nie kończą się wtedy błędem „'NoneType' object has no attribute 'write'", który przesłania prawdziwy.
for _name in ('stdout', 'stderr'):
    if getattr(sys, _name) is None:
        setattr(sys, _name, open(os.devnull, 'w', encoding='utf-8'))
    if getattr(sys, '__' + _name + '__', None) is None:
        setattr(sys, '__' + _name + '__', getattr(sys, _name))


def main():
    parser=argparse.ArgumentParser(description='RCCAD Desktop')
    parser.add_argument('--self-test',action='store_true')
    parser.add_argument('--report')
    parser.add_argument('--demo',action='store_true')
    parser.add_argument('--classic',action='store_true',help='stare okno z panelem bocznym')
    parser.add_argument('project',nargs='?',help='plik projektu .rccadx (dwuklik w plik w Eksploratorze)')
    args,_unknown=parser.parse_known_args()
    # Application caches must be writable in a portable install as well.
    cache=Path(os.environ.get('LOCALAPPDATA') or os.environ.get('XDG_CACHE_HOME') or Path.home()/'.cache')/'RCCAD'
    try:
        cache.mkdir(parents=True,exist_ok=True)
        os.environ.setdefault('XDG_CACHE_HOME',str(cache))
    except OSError:
        import tempfile
        os.environ.setdefault('XDG_CACHE_HOME',tempfile.gettempdir())
    if args.self_test:
        from rccad.selftest import run
        result=run(args.report)
        if sys.stdout is not None:
            print(json.dumps(result,ensure_ascii=False,indent=2))
        return 0
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication, QMessageBox
    from PySide6.QtGui import QFont, QIcon, QSurfaceFormat
    format=QSurfaceFormat();format.setDepthBufferSize(24);format.setStencilBufferSize(8);format.setSamples(4)
    QSurfaceFormat.setDefaultFormat(format)
    QApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
    app=QApplication(sys.argv[:1]);app.setApplicationName('RCCAD Desktop');app.setOrganizationName('RCCAD');app.setFont(QFont('Segoe UI',10))
    icon_path=Path(__file__).resolve().parent/'rccad'/'assets'/'rccad.png'
    if icon_path.exists():app.setWindowIcon(QIcon(str(icon_path)))
    splash=None
    try:
        from rccad.splash import Splash, run_with_splash
        splash=Splash(str(icon_path));splash.show();app.processEvents()
    except Exception:
        run_with_splash=None
    def exception_hook(kind,value,tb):
        text=''.join(traceback.format_exception(kind,value,tb))
        try:(cache/'error.log').write_text(text,encoding='utf-8')
        except OSError:pass
        QMessageBox.critical(None,'RCCAD — błąd',f'Wystąpił błąd: {value}\n\nDotychczasowy zapis projektu nie został nadpisany.\nSzczegóły: {cache / "error.log"}')
    sys.excepthook=exception_hook
    try:
        import faulthandler, threading, time as _time
        crash_file=open(cache/'crash.log','a',buffering=1,encoding='utf-8')      # awaria natywna (np. OCC) zostawia ślad zamiast cichego zamknięcia
        crash_file.write(f"\n=== start {_time.strftime('%Y-%m-%d %H:%M:%S')} ===\n")
        faulthandler.enable(crash_file,all_threads=True)
        from rccad import activity
        activity.start(str(cache))
        def thread_hook(args):
            crash_file.write(''.join(traceback.format_exception(args.exc_type,args.exc_value,args.exc_traceback))+'\n')
        threading.excepthook=thread_hook
        from PySide6.QtCore import QTimer
        beat=[_time.monotonic()]          # uzbrojone od razu: zawieszenie podczas uruchamiania (ładowanie modułów, budowa okna) też zostawia stosy w crash.log
        heart=QTimer();heart.setInterval(250);heart.timeout.connect(lambda:beat.__setitem__(0,_time.monotonic()) if beat[0] is not None else None);heart.start()
        started=[False]
        def watchdog():                      # okno nie reaguje >8 s: zapisz stosy wszystkich wątków (do diagnozy zawieszeń)
            reported=0.0
            while True:
                _time.sleep(2)
                if beat[0] is None:
                    continue
                gap=_time.monotonic()-beat[0]
                if gap>(8 if started[0] else 25) and _time.monotonic()-reported>60:      # przy starcie dłuższy próg: zimne ładowanie bibliotek bywa wolne
                    reported=_time.monotonic()
                    crash_file.write(f"\n--- brak reakcji okna od {gap:.0f} s ({_time.strftime('%H:%M:%S')}) ---\n")
                    faulthandler.dump_traceback(crash_file,all_threads=True)
        threading.Thread(target=watchdog,daemon=True).start()
        app._rccad_heart=heart
    except Exception:
        pass
    def build():
        if args.classic:
            from rccad.window import MainWindow
            return MainWindow()
        from rccad.studio import StudioWindow
        return StudioWindow()
    if splash is not None:
        window=run_with_splash(app,splash,build)
        try:activity.note('okno zbudowane')
        except Exception:pass
    else:
        window=build()
    if args.demo:
        from rccad import kernel as k
        from rccad.document import Body
        shape=k.hole(k.box(40,40,30),6,20,20)
        shape=k.blend(shape,range(len(shape.Edges())),2)
        window.document.commit([Body('Przykład — otwór i zaokrąglenia',shape).prepared()])
        window.refresh(True)
    window.show()
    if splash is not None:splash.close()
    if args.project and Path(args.project).suffix.lower()=='.rccadx' and hasattr(window,'open_path'):
        from PySide6.QtCore import QTimer
        QTimer.singleShot(0,lambda:window.open_path(Path(args.project)))      # projekt kliknięty w Eksploratorze
    try:
        from rccad.fileassoc import register
        register()          # Windows: pliki .rccadx otwierają się w RCCAD dwuklikiem (dla bieżącego użytkownika)
    except Exception:
        pass
    try:
        beat[0]=_time.monotonic();started[0]=True
        activity.note('okno gotowe')
    except Exception:
        pass
    try:
        from rccad import workers as _w
        app.aboutToQuit.connect(_w.close)        # procesy liczące kończą się razem z oknem (nie blokują folderu programu)
    except Exception:
        pass
    return app.exec()


if __name__=='__main__':
    import multiprocessing
    multiprocessing.freeze_support()      # procesy liczące w spakowanym programie (Windows): proces potomny nie otwiera drugiego okna
    try:
        _code=main()
        try:
            from rccad import workers as _w
            _w.close()
            logging.shutdown()
            sys.stdout.flush()
            sys.stderr.flush()
        except Exception:
            pass
        if '--report' not in sys.argv and '--self-test' not in sys.argv:
            os._exit(int(_code or 0))          # żaden wątek ani proces w tle nie przeżywa zamknięcia okna
        raise SystemExit(_code)
    except Exception as exc:
        # CI can inspect startup errors even for a --windowed Windows executable.
        if '--report' in sys.argv:
            target=Path(sys.argv[sys.argv.index('--report')+1])
            target.write_text(json.dumps(dict(passed=False,error=str(exc),traceback=traceback.format_exc()),indent=2),encoding='utf-8')
        raise
