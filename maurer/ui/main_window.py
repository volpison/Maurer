# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
"""The main window: plan on the left, 3D on the right."""

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QActionGroup, QKeySequence
from PySide6.QtWidgets import (
    QFileDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QSplitter,
    QToolBar,
)

from maurer.core import openings, walls
from maurer.core.history import History
from maurer.core.model import Project
from maurer.storage import project_file
from maurer.ui.plan_view import PlanView
from maurer.ui.properties_bar import PropertiesBar
from maurer.ui.view3d import View3D

FILTER = "Maurer project (*.maurer)"


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.history = History(Project())
        self.path = None
        self.plan = PlanView(self.history)
        self.view = View3D(self.history)
        self.wall_size = {"thickness": 0.15, "height": 2.80}
        splitter = QSplitter()
        splitter.addWidget(self.plan)
        splitter.addWidget(self.view)
        splitter.setSizes([600, 600])
        self.setCentralWidget(splitter)
        self.quantities = QLabel()
        self.statusBar().addPermanentWidget(self.quantities)
        self.statusBar().showMessage(
            "Plan: right-click selects, middle-drag pans, wheel zooms. 3D: drag turns.")
        self._build_toolbar()
        self.plan.wall_drawn.connect(self.draw_wall)
        self.plan.picked.connect(self.select)
        self.plan.opening_placed.connect(self.place_opening)
        self.properties.changed.connect(self.set_property)
        self.resize(1200, 700)
        self.refresh()

    def _build_toolbar(self):
        bar = QToolBar()
        bar.setMovable(False)
        self.addToolBar(bar)
        menu = self.menuBar()
        groups = {
            "File": [("New", QKeySequence.New, self.new),
                     ("Open…", QKeySequence.Open, self.open),
                     ("Save", QKeySequence.Save, self.save),
                     ("Save as…", QKeySequence.SaveAs, self.save_as)],
            "Edit": [("Undo", QKeySequence.Undo, self.undo),
                     ("Redo", QKeySequence.Redo, self.redo),
                     ("Delete", QKeySequence.Delete, self.delete),
                     ("Stop drawing", QKeySequence(Qt.Key_Escape), self.plan.cancel)],
            "View": [("Frame building in 3D", QKeySequence("F"), self.view.frame_all)],
        }
        for title, entries in groups.items():
            submenu = menu.addMenu(title)
            for text, shortcut, call in entries:
                action = QAction(text, self)
                action.setShortcut(shortcut)
                action.triggered.connect(lambda _checked=False, c=call: c())
                submenu.addAction(action)
                if text != "Stop drawing":
                    bar.addAction(action)
        bar.addSeparator()
        tools = QActionGroup(self)
        insert = menu.addMenu("Insert")
        for number, kind in enumerate(("wall", "door", "window"), 1):
            action = QAction(kind.title(), self, checkable=True, checked=kind == "wall")
            action.setShortcut(QKeySequence(str(number)))
            action.triggered.connect(lambda _checked=False, k=kind: self.choose_tool(k))
            tools.addAction(action)
            insert.addAction(action)
            bar.addAction(action)
        self.addToolBarBreak()
        self.properties = PropertiesBar()
        self.addToolBar(self.properties)

    def refresh(self):
        project = self.history.project
        if self.plan.selected not in project.walls and self.plan.selected not in project.openings:
            self.plan.selected = None
        total = walls.totals(project.walls.values(), project.openings.values())
        self.quantities.setText(
            f"Walls {total.count} | Doors {total.doors} | Windows {total.windows} | "
            f"{total.length:.2f} m | "
            f"face area {total.face_area:.2f} m² | volume {total.volume:.2f} m³")
        name = Path(self.path).name if self.path else "Untitled"
        self.setWindowTitle(f"{name}[*] - Maurer")
        self.setWindowModified(self.history.unsaved)
        self._show_properties()
        self.plan.update()
        self.view.refresh()

    def draw_wall(self, start, end):
        self.history.remember()
        self.plan.selected = None
        walls.add_wall(self.history.project, start, end,
                       self.wall_size["thickness"], self.wall_size["height"])
        self.refresh()

    def place_opening(self, draft):
        project = self.history.project
        reason = openings.problem(project.walls[draft.wall_id], draft,
                                  openings.in_wall(project, draft.wall_id))
        if reason:
            self.statusBar().showMessage(f"Not placed. {reason}", 5000)
            return
        self.history.remember()
        self.plan.selected = None
        openings.add(self.history.project, draft)
        self.refresh()

    def choose_tool(self, kind):
        self.properties.commit()
        self.plan.tool = kind
        self.plan.selected = None
        self.plan.cancel()
        self._show_properties()

    def select(self, element_id):
        self.plan.selected = element_id
        self._show_properties()
        self.plan.update()

    def _show_properties(self):
        """The selected element, or else the size of the next one to be placed."""
        project, selected = self.history.project, self.plan.selected
        if selected in project.openings:
            item = project.openings[selected]
            self.properties.show_element(f"Selected {item.kind}", item.kind, vars(item))
        elif selected in project.walls:
            self.properties.show_element("Selected wall", "wall", vars(project.walls[selected]))
        else:
            kind = self.plan.tool
            values = self.wall_size if kind == "wall" else self.plan.sizes[kind]
            self.properties.show_element(f"New {kind}", kind, values)

    def set_property(self, name, value):
        project, selected = self.history.project, self.plan.selected
        change = {name: value}
        if selected in project.openings:
            rules, reason = openings, openings.change_problem(project, selected, **change)
        elif selected in project.walls:
            rules, reason = walls, openings.wall_change_problem(project, selected, **change)
        else:
            values = self.wall_size if self.plan.tool == "wall" else self.plan.sizes[self.plan.tool]
            values[name] = value
            return
        if reason:
            self.statusBar().showMessage(f"Not changed. {reason}", 5000)
            self._show_properties()
            return
        self.history.remember()
        if rules is openings:
            openings.change(self.history.project, selected, **change)
        else:
            walls.change_wall(self.history.project, selected, **change)
        self.refresh()

    def delete(self):
        project, selected = self.history.project, self.plan.selected
        if selected is None:
            return
        self.history.remember()
        if selected in project.openings:
            del self.history.project.openings[selected]
        else:
            walls.remove_wall(self.history.project, selected)
        self.plan.cancel()
        self.refresh()

    def undo(self):
        self.properties.commit()
        self.plan.cancel()
        self.history.undo()
        self.refresh()

    def redo(self):
        self.properties.commit()
        self.plan.cancel()
        self.history.redo()
        self.refresh()

    def _may_discard(self) -> bool:
        """True when it is fine to throw the current project away."""
        self.properties.commit()
        if not self.history.unsaved:
            return True
        answer = QMessageBox.question(
            self, "Unsaved changes", "Save your changes first?",
            QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel, QMessageBox.Save)
        if answer == QMessageBox.Save:
            return self.save()
        return answer == QMessageBox.Discard

    def _replace(self, project, path):
        self.history = History(project)
        self.plan.history = self.view.history = self.history
        self.plan.selected = None
        self.plan.cancel()
        self.path = path
        self.refresh()
        self.view.frame_all()

    def new(self):
        if self._may_discard():
            self._replace(Project(), None)

    def open(self):
        if not self._may_discard():
            return
        path, _ = QFileDialog.getOpenFileName(self, "Open project", "", FILTER)
        if not path:
            return
        try:
            project = project_file.load(path)
        except project_file.ProjectFileError as error:
            QMessageBox.warning(self, "Could not open", str(error))
            return
        self._replace(project, path)

    def save(self) -> bool:
        self.properties.commit()
        return self._write(self.path) if self.path else self.save_as()

    def save_as(self) -> bool:
        self.properties.commit()
        # The dialog adds the suffix itself, so it asks before replacing the real file.
        dialog = QFileDialog(self, "Save project", "", FILTER)
        dialog.setAcceptMode(QFileDialog.AcceptSave)
        dialog.setDefaultSuffix("maurer")
        if not dialog.exec():
            return False
        return self._write(dialog.selectedFiles()[0])

    def _write(self, path) -> bool:
        try:
            project_file.save(self.history.project, path)
        except project_file.ProjectFileError as error:
            QMessageBox.warning(self, "Could not save", str(error))
            return False
        self.path = path
        self.history.mark_saved()
        self.refresh()
        return True

    def closeEvent(self, event):
        if self._may_discard():
            event.accept()
        else:
            event.ignore()
