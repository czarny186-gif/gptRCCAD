"""Okno „Skróty klawiszowe”: lista funkcji ze wszystkich zakładek; najechanie zaznacza wiersz, klik czeka na klawisz."""
from __future__ import annotations

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QBrush, QColor, QFont
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout

from . import shortcuts as sc


class ShortcutsDialog(QDialog):
    """entries: [(grupa, id, nazwa)]; assigned: {id: skrót}. Wynik w .assigned po zamknięciu (zapis robi wywołujący)."""

    def __init__(self, entries, assigned, parent=None):
        super().__init__(parent)
        self.setWindowTitle('Skróty klawiszowe')
        self.resize(520, 640)
        self.assigned = dict(assigned)
        self.names = {key: name for _, key, name in entries}
        self.capture = None
        lay = QVBoxLayout(self)
        hint = QLabel('Najedź na funkcję i kliknij lewym przyciskiem, potem naciśnij klawisz (z Ctrl / Alt / Shift lub bez). '
                      'Delete usuwa skrót, Esc anuluje przypisywanie. Skróty nie działają podczas wpisywania danych.')
        hint.setWordWrap(True)
        hint.setStyleSheet('color:#4d6479;')
        lay.addWidget(hint)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText('Szukaj funkcji…')
        self.filter.textChanged.connect(self._apply_filter)
        lay.addWidget(self.filter)
        self.tree = QTreeWidget()
        self.tree.setColumnCount(2)
        self.tree.setHeaderLabels(['Funkcja', 'Skrót'])
        self.tree.setMouseTracking(True)
        self.tree.setRootIsDecorated(False)
        self.tree.setUniformRowHeights(True)
        self.tree.setSelectionMode(QTreeWidget.SingleSelection)
        self.tree.header().setStretchLastSection(False)
        self.tree.setColumnWidth(1, 150)
        self.tree.header().setSectionResizeMode(0, self.tree.header().ResizeMode.Stretch)
        self.tree.itemEntered.connect(self._hover)
        self.tree.itemClicked.connect(self._clicked)
        self.tree.installEventFilter(self)
        lay.addWidget(self.tree, 1)
        self.status = QLabel('')
        self.status.setWordWrap(True)
        self.status.setStyleSheet('color:#187ac1;font-weight:700;')
        lay.addWidget(self.status)
        row = QHBoxLayout()
        clear = QPushButton('Usuń wszystkie skróty')
        clear.clicked.connect(self._clear_all)
        close = QPushButton('Zamknij i zapisz')
        close.setDefault(False)
        close.setAutoDefault(False)
        close.clicked.connect(self.accept)
        row.addWidget(clear)
        row.addStretch(1)
        row.addWidget(close)
        lay.addLayout(row)
        self.items = {}
        group_item = None
        last = None
        for group, key, name in entries:
            if group != last:
                group_item = QTreeWidgetItem([group, ''])
                group_item.setFlags(Qt.ItemIsEnabled)
                font = QFont(group_item.font(0))
                font.setBold(True)
                group_item.setFont(0, font)
                group_item.setBackground(0, QBrush(QColor('#e8eff6')))
                group_item.setBackground(1, QBrush(QColor('#e8eff6')))
                self.tree.addTopLevelItem(group_item)
                last = group
            item = QTreeWidgetItem([name, self.assigned.get(key, '')])
            item.setData(0, Qt.UserRole, key)
            group_item.addChild(item)
            self.items[key] = item
        self.tree.expandAll()
        self._fonts()

    def _fonts(self):
        for key, item in self.items.items():
            item.setText(1, self.assigned.get(key, ''))
            font = QFont(item.font(1))
            font.setBold(bool(self.assigned.get(key)))
            item.setFont(1, font)

    def _apply_filter(self, text):
        text = text.strip().lower()
        for i in range(self.tree.topLevelItemCount()):
            group = self.tree.topLevelItem(i)
            visible = 0
            for j in range(group.childCount()):
                child = group.child(j)
                hide = bool(text) and text not in child.text(0).lower() and text not in group.text(0).lower()
                child.setHidden(hide)
                visible += 0 if hide else 1
            group.setHidden(visible == 0)

    def _hover(self, item, _column):
        if item.parent() is not None and self.capture is None:
            self.tree.setCurrentItem(item)

    def _clicked(self, item, _column):
        if item.parent() is None:
            return
        self.capture = item.data(0, Qt.UserRole)
        item.setText(1, '… naciśnij klawisz')
        self.status.setText(f'Przypisuję: {self.names[self.capture]} — naciśnij klawisz (Delete usuwa, Esc anuluje).')
        self.tree.setFocus()

    def _finish_capture(self, message=''):
        self.capture = None
        self._fonts()
        self.status.setText(message)

    def eventFilter(self, obj, event):
        if obj is self.tree and event.type() == QEvent.ShortcutOverride and self.capture is not None:
            event.accept()
            return True
        if obj is self.tree and event.type() == QEvent.KeyPress and self.capture is not None:
            key = event.key()
            if key == Qt.Key_Escape:
                self._finish_capture('Anulowano.')
            elif key in (Qt.Key_Delete, Qt.Key_Backspace) and not event.modifiers():
                self.assigned.pop(self.capture, None)
                self._finish_capture('Skrót usunięty.')
            else:
                seq = sc.sequence_of(event)
                if seq is not None:
                    ok, reason = sc.check(seq, {self.names[k]: v for k, v in self.assigned.items() if k != self.capture}, None)
                    if ok:
                        self.assigned[self.capture] = seq
                        self._finish_capture(f'{self.names[self.capture]}: {seq}')
                    else:
                        self.status.setText(reason + ' Wybierz inny klawisz (Esc anuluje).')
            return True
        return super().eventFilter(obj, event)

    def keyPressEvent(self, event):
        if self.capture is not None:
            return                                        # klawisz idzie do przypisania, nie do okna
        super().keyPressEvent(event)

    def _clear_all(self):
        self.assigned.clear()
        self._finish_capture('Usunięto wszystkie skróty.')
