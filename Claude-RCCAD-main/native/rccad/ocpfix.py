"""Naprawa importu OCP.IVtk*: pakiet cadquery-ocp ma w OCP/IVtkOCC/__init__.py `import vtk` w try/except, więc gdy vtk nie da się
załadować (np. brak biblioteki w spakowanym programie), moduł zostaje PUSTY, a cadquery kończy się błędem
„cannot import name 'IVtkOCC_Shape'”. Symbole istnieją w skompilowanym OCP.OCP — kopiujemy je do pustych modułów."""
import importlib
import sys
import traceback

NAMES = ('IVtk', 'IVtkOCC', 'IVtkTools', 'IVtkVTK')
_done = False


def repair():
    global _done
    if _done:
        return
    _done = True
    try:
        import OCP  # noqa: F401
    except Exception:
        return
    repaired = False
    for name in NAMES:
        try:
            module = importlib.import_module('OCP.' + name)
            probe = importlib.import_module('OCP.OCP.' + name)
        except Exception:
            continue
        missing = [n for n in dir(probe) if not n.startswith('__') and not hasattr(module, n)]
        for n in missing:
            try:
                setattr(module, n, getattr(probe, n))
            except Exception:
                pass
        if missing:
            repaired = True
            try:
                from . import activity
                activity.note(f'OCP.{name}: uzupełniono {len(missing)} symboli (vtk niedostępny w tym pakiecie)')
            except Exception:
                pass
    if repaired and 'vtk' not in sys.modules:
        try:
            import vtk  # noqa: F401
        except Exception:
            try:
                from . import activity
                activity.note('import vtk nie powiódł się:\n' + traceback.format_exc())
            except Exception:
                pass
