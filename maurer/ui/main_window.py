# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
"""The main window: plan on the left, 3D on the right."""

import os
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QActionGroup, QKeySequence
from PySide6.QtWidgets import (
    QFileDialog,
    QInputDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QSplitter,
    QToolBar,
)

from maurer.core import levels, openings, room_names, slabs, sun, walls
from maurer.core.history import History
from maurer.core.model import Project
from maurer.storage import element_text, project_file, recovery
from maurer.ui.autosave import Autosave
from maurer.ui.heat_dialog import DEFAULTS as HEAT_DEFAULTS
from maurer.ui.heat_dialog import HeatDialog
from maurer.ui.level_bar import LevelBar
from maurer.ui.plan_view import PlanView
from maurer.ui.properties_bar import PropertiesBar
from maurer.ui.site_dialog import SiteDialog
from maurer.ui.sun_bar import SunBar
from maurer.ui.sunlight_dialog import SunlightDialog
from maurer.ui.text_dialog import TextDialog
from maurer.ui.view3d import create_view

FILTER = "Maurer project (*.maurer)"


def _saved_since(original: str | None, copy: Path) -> bool:
    """Whether the project file may hold work newer than the recovery copy."""
    if original is None:
        return False
    try:
        # Some drives (FAT) keep times in 2 s steps, so a close call counts as newer.
        return Path(original).stat().st_mtime > copy.stat().st_mtime - 2
    except FileNotFoundError:
        return False
    except OSError:  # it is there but cannot be checked, so do not aim Save at it
        return True


def _same_file(first, second) -> bool:
    """True when both names lead to one file, however they are spelled."""
    try:
        return os.path.samefile(first, second)
    except OSError:  # one is not there to compare
        return Path(first) == Path(second)


def _mark_if_readable(path) -> str | None:
    try:
        return project_file.mark(path)
    except OSError:
        return None  # unknown, so saving will ask


class MainWindow(QMainWindow):
    def __init__(self, recovery_folder=None):
        super().__init__()
        self.autosave = Autosave(recovery_folder)
        self.autosave.failed.connect(lambda text: self.statusBar().showMessage(text, 10000))
        self.history = History(Project())
        self.path = None
        self.mark = None  # of the file as it was last read or written here
        self.plan = PlanView(self.history)
        self.view = create_view(self.history)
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
        self.plan.slab_drawn.connect(self.draw_slab)
        self.plan.name_asked.connect(self.name_room)
        self.plan.refused.connect(lambda text: self.statusBar().showMessage(text, 5000))
        self.level_bar.chosen.connect(self.choose_level)
        self.level_bar.add_asked.connect(self.add_level)
        self.level_bar.remove_asked.connect(self.remove_level)
        self.level_bar.elevation_changed.connect(self.set_elevation)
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
                     ("Edit as text…", QKeySequence(Qt.Key_F4), self.edit_as_text),
                     ("Location and north…", QKeySequence(), self.edit_site),
                     ("Stop drawing", QKeySequence(Qt.Key_Escape), self.plan.cancel)],
            "View": [("Frame building in 3D", QKeySequence("F"), self.view.frame_all)],
        }
        for title, entries in groups.items():
            submenu = menu.addMenu(title)
            if title == "View":
                view_menu = submenu
            for text, shortcut, call in entries:
                action = QAction(text, self)
                action.setShortcut(shortcut)
                action.triggered.connect(lambda _checked=False, c=call: c())
                submenu.addAction(action)
                if text not in ("Stop drawing", "Location and north…", "Edit as text…"):  # menu only
                    bar.addAction(action)
        bar.addSeparator()
        tools = QActionGroup(self)
        insert = menu.addMenu("Insert")
        for number, kind in enumerate(("wall", "door", "window", "slab", "room"), 1):
            title = "Room name" if kind == "room" else kind.title()
            action = QAction(title, self, checkable=True, checked=kind == "wall")
            action.setShortcut(QKeySequence(str(number)))
            action.triggered.connect(lambda _checked=False, k=kind: self.choose_tool(k))
            tools.addAction(action)
            insert.addAction(action)
            bar.addAction(action)
        self.addToolBarBreak()
        self.properties = PropertiesBar()
        self.addToolBar(self.properties)
        self.level_bar = LevelBar()
        self.addToolBar(self.level_bar)
        self.upper_hidden = QAction("Hide upper levels in 3D", self, checkable=True)
        self.upper_hidden.setShortcut(QKeySequence("H"))
        self.upper_hidden.toggled.connect(lambda _on: self.refresh())
        view_menu.addAction(self.upper_hidden)
        self.level_bar.addAction(self.upper_hidden)
        self.sun_shown = QAction("Sun and shadows", self, checkable=True)
        self.sun_shown.toggled.connect(self.show_sun_study)
        view_menu.addAction(self.sun_shown)
        bar.insertAction(tools.actions()[0], self.sun_shown)
        self.addToolBarBreak()
        self.sun_bar = SunBar()
        self.sun_bar.changed.connect(self._update_sun)
        self.addToolBar(self.sun_bar)
        self.sun_bar.hide()
        self.sun_bar.report_asked.connect(self.sunlight_report)
        report = QAction("Sunlight through windows…", self)
        report.triggered.connect(lambda _checked=False: self.sunlight_report())
        view_menu.addAction(report)
        self.sun_bar.heat_asked.connect(self.heat_estimate)
        estimate = QAction("Heat estimate…", self)
        estimate.triggered.connect(lambda _checked=False: self.heat_estimate())
        view_menu.addAction(estimate)
        self.heat_choices = HEAT_DEFAULTS  # kept while Maurer is open, not saved
        if hasattr(self.view, "shadows_unavailable"):  # found out while drawing
            self.view.shadows_unavailable.connect(self._update_sun, Qt.QueuedConnection)

    def refresh(self):
        project = self.history.project
        if self.plan.level not in project.levels:
            self.plan.level = levels.ordered(project)[0].id
        if not any(self.plan.selected in found
                   for found in (project.walls, project.openings, project.slabs)):
            self.plan.selected = None
        total = walls.totals(project.walls.values(), project.openings.values())
        floors = slabs.totals(project.slabs.values())
        found = [room for level in self.plan.rooms().values() for room in level]
        self.quantities.setText(
            f"Walls {total.count} | Doors {total.doors} | Windows {total.windows} | "
            f"{total.length:.2f} m | "
            f"face area {total.face_area:.2f} m² | volume {total.volume:.2f} m³ | "
            f"Rooms {len(found)}, {sum(room.area for room in found):.2f} m² | "
            f"Slabs {floors.count}, {floors.area:.2f} m², {floors.volume:.2f} m³")
        self.level_bar.show_levels(project, self.plan.level)
        self.view.top = (project.levels[self.plan.level].elevation
                         if self.upper_hidden.isChecked() else None)
        name = Path(self.path).name if self.path else "Untitled"
        self.setWindowTitle(f"{name}[*] - Maurer")
        self.setWindowModified(self.history.unsaved)
        self.autosave.changed(self.history, self.path, self.mark)
        self._show_properties()
        self.plan.update()
        self.view.refresh()
        self._update_sun()

    def show_sun_study(self, on):
        if on and self.history.project.site is None:
            self.edit_site(keep_drawing=True)  # turning on a view must not lose a drawing
            if self.history.project.site is None:
                self.sun_shown.setChecked(False)
                return
        self.sun_bar.setVisible(on)
        self._update_sun()

    def _ready_to_study(self):
        """The location, asked for if still missing; None when there is none."""
        self._commit()
        if self.history.project.site is None:
            self.edit_site(keep_drawing=True)
        site = self.history.project.site
        if site is not None:
            self.autosave.flush()  # copy unsaved work before a calculation that may take long
        return site

    def heat_estimate(self):
        site = self._ready_to_study()
        if site is None:
            return
        dialog = HeatDialog(self.history.project, site, self.sun_bar.moment().date(),
                            self.heat_choices, self)
        if not dialog.cancelled:
            dialog.exec()
            self.heat_choices = dialog.choices()
        dialog.deleteLater()

    def sunlight_report(self):
        site = self._ready_to_study()
        if site is None:
            return
        dialog = SunlightDialog(self.history.project, site, self.sun_bar.moment().date(), self)
        if dialog.cancelled:
            dialog.deleteLater()
            return
        before = self.plan.level, self.plan.selected
        dialog.window_chosen.connect(self._point_out)
        dialog.exec()
        dialog.deleteLater()
        self.plan.level, self.plan.selected = before
        self.refresh()

    def _point_out(self, opening_id):
        """Highlight one window in the plan, on its level."""
        self._show_level_of(opening_id)
        self.plan.selected = opening_id
        self.plan.update()

    def _update_sun(self):
        site = self.history.project.site
        if not self.sun_shown.isChecked() or site is None:
            self.view.set_sun(None)
            self.sun_bar.info.setText("Set the location in Edit → Location and north.")
            return
        azimuth, height = sun.position(site, self.sun_bar.moment())
        self.view.set_sun(sun.direction(azimuth, height, site.north))
        text = (f"Sun {height:.0f}° high, in the {sun.compass(azimuth)} (azimuth {azimuth:.0f}°)"
                if height > 0 else "The sun is below the horizon")
        if getattr(self.view, "shadows_failed", False):
            text += ". Shadows are not available with this graphics driver."
        self.sun_bar.info.setText(text)

    def draw_wall(self, start, end):
        self.history.remember()
        self.plan.selected = None
        walls.add_wall(self.history.project, start, end, self.wall_size["thickness"],
                       self.wall_size["height"], self.plan.level)
        self.refresh()

    def draw_slab(self, outline):
        self.history.remember()
        self.plan.selected = None
        slabs.add(self.history.project, self.plan.level, outline,
                  self.plan.sizes["slab"]["thickness"])
        self.refresh()

    def name_room(self, room, at):
        found = room_names.inside(self.history.project, self.plan.level, room)
        old = found[0].name if found else ""
        name, accepted = QInputDialog.getText(
            self, "Room name", "Name of this room (leave empty to remove it):", text=old)
        name = room_names.clean(name)
        if not accepted or name == old:
            return
        self.history.remember()
        room_names.give(self.history.project, self.plan.level, room, at, name)
        self.refresh()

    def edit_site(self, keep_drawing=False):
        self._commit()
        if not keep_drawing:
            self.plan.cancel()
        dialog = SiteDialog(self.history.project.site, self)
        if not dialog.exec() or dialog.site() == self.history.project.site:
            return
        self.history.remember()
        self.history.project.site = dialog.site()
        self.refresh()

    def choose_level(self, level_id):
        self._commit()
        self.plan.level = level_id
        self.plan.selected = None
        self.plan.cancel()
        self.refresh()

    def add_level(self):
        self._commit()
        self.history.remember()
        self.choose_level(levels.add(self.history.project).id)

    def remove_level(self):
        self._commit()
        reason = levels.remove_problem(self.history.project, self.plan.level)
        if reason:
            self.statusBar().showMessage(f"Not deleted. {reason}", 5000)
            return
        self.history.remember()
        levels.remove(self.history.project, self.plan.level)
        self.plan.cancel()
        self.refresh()

    def set_elevation(self, value):
        self.history.remember()
        levels.set_elevation(self.history.project, self.plan.level, value)
        self.refresh()

    def _commit(self):
        """Apply whatever size is still being typed."""
        self.properties.commit()
        self.level_bar.commit()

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
        self._commit()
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
        elif selected in project.slabs:
            self.properties.show_element("Selected slab", "slab", vars(project.slabs[selected]))
        else:
            kind = self.plan.tool
            values = self.wall_size if kind == "wall" else self.plan.sizes[kind]
            title = "Click in a room" if kind == "room" else f"New {kind}"
            self.properties.show_element(title, kind, values)

    def set_property(self, name, value):
        project, selected = self.history.project, self.plan.selected
        change = {name: value}
        if selected in project.openings:
            rules, reason = openings, openings.change_problem(project, selected, **change)
        elif selected in project.walls:
            rules, reason = walls, openings.wall_change_problem(project, selected, **change)
        elif selected in project.slabs:
            rules, reason = slabs, None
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
        elif rules is slabs:
            slabs.change(self.history.project, selected, **change)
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
        elif selected in project.slabs:
            del self.history.project.slabs[selected]
        else:
            walls.remove_wall(self.history.project, selected)
        self.plan.cancel()
        self.refresh()

    def edit_as_text(self):
        self._commit()
        project, selected = self.history.project, self.plan.selected
        if selected is None:
            self.statusBar().showMessage(
                "Select a wall, door, window or slab first: right-click it in the plan.", 5000)
            return
        kind = (project.openings[selected].kind if selected in project.openings
                else "wall" if selected in project.walls else "slab")
        self.plan.cancel()
        dialog = TextDialog(
            f"{kind} {selected}", element_text.text(project, selected),
            lambda written: element_text.apply(project, selected, written), self)
        accepted = dialog.exec()
        changed = dialog.result_project
        dialog.deleteLater()
        if not accepted or changed == project:
            return
        self.history.remember()
        self.history.project = changed
        self._show_level_of(selected)  # follow it if it moved to another level
        self.refresh()

    def _show_level_of(self, element_id):
        """Show the level the element is on; do nothing when there is no such element."""
        project = self.history.project
        if element_id in project.openings:
            element_id = project.openings[element_id].wall_id
        found = project.walls.get(element_id) or project.slabs.get(element_id)
        if found:
            self.plan.level = found.level_id

    def undo(self):
        self._commit()
        self.plan.cancel()
        self.history.undo()
        self._show_level_of(self.plan.selected)
        self.refresh()

    def redo(self):
        self._commit()
        self.plan.cancel()
        self.history.redo()
        self._show_level_of(self.plan.selected)
        self.refresh()

    def _may_discard(self) -> bool:
        """True when it is fine to throw the current project away."""
        self._commit()
        if not self.history.unsaved:
            return True
        answer = QMessageBox.question(
            self, "Unsaved changes", "Save your changes first?",
            QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel, QMessageBox.Save)
        if answer == QMessageBox.Save:
            return self.save()
        return answer == QMessageBox.Discard

    def _replace(self, project, path, mark=None):
        self.autosave.discard()
        self.history = History(project)
        self.plan.history = self.view.history = self.history
        self.plan.selected = None
        self.plan.level = levels.ordered(project)[0].id
        self.plan.cancel()
        self.path, self.mark = path, mark
        self.refresh()
        self.view.frame_all()

    def offer_recovery(self):
        """Offer the newest work left behind by a Maurer that did not close properly."""
        for copy, lock in self.autosave.left_behind():
            try:
                project, original = recovery.read(copy)
            except project_file.ProjectFileError as error:
                if not isinstance(error, recovery.KeepCopyError):
                    try:  # kept, but not asked about again
                        copy.replace(copy.with_suffix(".damaged"))
                    except OSError:
                        pass  # it stays, and is reported again next time
                lock.unlock()
                QMessageBox.warning(self, "Could not restore", str(error))
                continue
            newer = _saved_since(original, copy)
            answer = self._ask_recovery(original, newer)
            if answer == QMessageBox.Yes:
                # Never aim Save at a file that has moved on since these changes.
                # Checked again: another Maurer may have saved it while the question was open.
                if not newer and _saved_since(original, copy):
                    newer = True
                    self.statusBar().showMessage(
                        "The file changed meanwhile: restored as an untitled project.", 10000)
                based_on = None
                if not newer and original:
                    based_on = recovery.original_mark(copy) or _mark_if_readable(original)
                self._replace(project, None if newer else original, based_on)
                self.history.mark_unsaved()
                self.autosave.adopt(copy, lock, project, original)
                self.refresh()
                self.autosave.flush()  # if now untitled, the copy must say so too
                return
            if answer == QMessageBox.Discard:
                self.autosave.remove(copy)
            lock.unlock()
            if answer == QMessageBox.Cancel:
                return

    def _ask_recovery(self, original, newer):
        name = Path(original).name if original else "an untitled project"
        text = (f"Maurer did not close properly and {name} has unsaved changes. "
                "Restore them? Nothing is written over your file until you save.")
        if newer:
            text += ("\n\nThe file was saved again after these changes were made, or cannot be "
                     "checked, so they will open as an untitled project.")
        box = QMessageBox(QMessageBox.Question, "Restore unsaved work", text,
                          QMessageBox.Yes | QMessageBox.Discard | QMessageBox.Cancel, self)
        box.button(QMessageBox.Yes).setText("Restore")
        box.button(QMessageBox.Cancel).setText("Ask later")
        box.setDefaultButton(QMessageBox.Yes)
        box.setEscapeButton(QMessageBox.Cancel)
        return box.exec()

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
            project, mark = project_file.load_marked(path)
        except project_file.ProjectFileError as error:
            QMessageBox.warning(self, "Could not open", str(error))
            return
        self._replace(project, path, mark)

    def save(self) -> bool:
        self._commit()
        return self._write(self.path) if self.path else self.save_as()

    def save_as(self) -> bool:
        self._commit()
        # The dialog adds the suffix itself, so it asks before replacing the real file.
        dialog = QFileDialog(self, "Save project", "", FILTER)
        dialog.setAcceptMode(QFileDialog.AcceptSave)
        dialog.setDefaultSuffix("maurer")
        if not dialog.exec():
            return False
        return self._write(dialog.selectedFiles()[0])

    def _doubt_about(self, path) -> str | None:
        """Why saving here might write over changes this window has never seen."""
        if self.path is None or not _same_file(path, self.path):
            return None
        name = Path(path).name
        unsure = f"Maurer cannot tell whether {name} was changed by another program or window."
        try:
            found = project_file.mark(path)
        except OSError:
            return unsure
        if found is None or found == self.mark:
            return None
        if self.mark is None:  # restored work that does not say what it was based on
            return unsure
        return (f"{name} was changed by another program or window since you opened "
                "or saved it here.")

    def _ask_overwrite(self, doubt):
        box = QMessageBox(
            QMessageBox.Warning, "File changed on disk",
            f"{doubt} Saving over it removes any such changes from the file; they "
            "stay in the .bak copy only until the next save.",
            QMessageBox.Save | QMessageBox.SaveAll | QMessageBox.Cancel, self)
        box.button(QMessageBox.Save).setText("Save over it")
        box.button(QMessageBox.SaveAll).setText("Save as…")
        box.setDefaultButton(QMessageBox.Cancel)
        box.setEscapeButton(QMessageBox.Cancel)
        return box.exec()

    def _write(self, path) -> bool:
        doubt = self._doubt_about(path)
        if doubt:
            answer = self._ask_overwrite(doubt)
            if answer == QMessageBox.SaveAll:
                return self.save_as()
            if answer != QMessageBox.Save:
                return False
        try:
            mark = project_file.save(self.history.project, path)
        except project_file.ProjectFileError as error:
            QMessageBox.warning(self, "Could not save", str(error))
            return False
        self.path, self.mark = path, mark
        self.history.mark_saved()
        self.refresh()
        return True

    def closeEvent(self, event):
        if self._may_discard():
            self.autosave.discard()
            event.accept()
        else:
            event.ignore()
