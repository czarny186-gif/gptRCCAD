"""Skróty klawiszowe do funkcji programu (ikona klawiatury na dolnym pasku).

Skrót to kombinacja (opcjonalne Ctrl / Alt / Shift + klawisz). Przypisania zapisuje plik „Ustawienia/shortcuts.json”.
Skróty nie mogą kolidować z klawiszami, których program już używa (zestaw RESERVED), ani ze sobą nawzajem, i nie działają,
gdy wpisujesz dane (pola tekstowe i liczbowe, pole wymiaru, okna dialogowe) - nie włączą się przypadkiem.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeyEvent, QKeySequence
from PySide6.QtWidgets import (QAbstractSpinBox, QApplication, QComboBox, QLineEdit, QPlainTextEdit, QTextEdit)

from . import settings

NAME = 'shortcuts'

# klawisze i kombinacje używane już przez program (edycja, szkic, historia, wpisywanie wymiarów) - nie do przypisania
RESERVED = {
    'Esc', 'Return', 'Enter', 'Tab', 'Backtab', 'Space', 'Backspace', 'Del', 'Left', 'Right', 'Up', 'Down', 'Home', 'End', 'PgUp', 'PgDown',
    'Ins', 'Shift+Tab', 'Alt+Left', 'Alt+Right', 'Alt+Home', 'Alt+End', 'Ctrl+Z', 'Ctrl+Y', 'Ctrl+Shift+Z', 'Ctrl+S', 'Ctrl+O', 'Ctrl+N',
    'Ctrl+C', 'Ctrl+X', 'Ctrl+V', 'Ctrl+A', 'Ctrl+Shift+S', 'Alt+F4', 'F1', 'F11',
    '.', ',', '-', '+', '=', '*', '/',
    *[str(d) for d in range(10)],
}
RESERVED_BASE = {'Esc', 'Return', 'Enter', 'Tab', 'Backtab', 'Space', 'Backspace', 'Del', 'Ins', 'Left', 'Right', 'Up', 'Down', 'Home', 'End',
                 'PgUp', 'PgDown', '.', ',', '-', '+', '=', '*', '/', *[str(d) for d in range(10)]}
MODIFIER_KEYS = {Qt.Key_Control, Qt.Key_Shift, Qt.Key_Alt, Qt.Key_Meta, Qt.Key_AltGr, Qt.Key_CapsLock, Qt.Key_NumLock, Qt.Key_ScrollLock}


def sequence_of(event: QKeyEvent):
    """Tekst skrótu (np. „Ctrl+Shift+K”) z naciśnięcia klawisza albo None, gdy to sam modyfikator."""
    key = event.key()
    if key in MODIFIER_KEYS or key == Qt.Key_unknown:
        return None
    text = QKeySequence(event.keyCombination()).toString(QKeySequence.PortableText)
    return text or None


def base_key(seq: str) -> str:
    return seq.split('+')[-1] if seq != '+' else '+'


def check(seq: str, assigned: dict, own: str | None = None):
    """(czy można, powód). assigned: {id funkcji: skrót}; own - funkcja, której skrót ustawiamy."""
    if not seq:
        return False, 'Nie rozpoznano klawisza.'
    if seq in RESERVED:
        return False, f'„{seq}” jest zajęty przez program.'
    mods = seq.split('+')[:-1]
    if not mods and base_key(seq) in RESERVED_BASE:
        return False, f'„{seq}” jest używany do wpisywania i nawigacji.'
    if mods == ['Shift'] and (base_key(seq) in RESERVED_BASE or len(base_key(seq)) == 1 and not base_key(seq).isalpha()):
        return False, f'„{seq}” jest używany do wpisywania.'
    for other, value in assigned.items():
        if other != own and value == seq:
            return False, f'„{seq}” jest już przypisany do: {other}.'
    return True, ''


def typing_focus():
    """Czy kursor stoi w polu, do którego wpisuje się dane (wtedy skróty są wyłączone)."""
    w = QApplication.focusWidget()
    if isinstance(w, (QLineEdit, QPlainTextEdit, QTextEdit, QAbstractSpinBox)):
        return True
    if isinstance(w, QComboBox) and w.isEditable():
        return True
    parent = w.parent() if w is not None else None
    return isinstance(parent, (QAbstractSpinBox, QLineEdit))


def load():
    values = settings.read(NAME) or {}
    out = {}
    for key, seq in (values.get('keys') or {}).items() if isinstance(values, dict) else ():
        if isinstance(key, str) and isinstance(seq, str) and seq:
            out[key] = seq
    return out


def save(assigned: dict):
    settings.write(NAME, dict(keys={k: v for k, v in assigned.items() if v}))
