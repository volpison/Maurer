# Changelog

The format follows Keep a Changelog, and versions follow SemVer.

## [Unreleased]

## [0.10.0] - 2026-12-29

### Added

- **Edit → Edit as text…** changes one wall, door, window or slab as text, for exact values. The text is checked before it is applied, and one Undo takes it back.

## [0.9.0] - 2026-12-29

### Added

- The heat estimate counts the sun on outer walls and roofs, and the heat that passes through the roof. Choose the roof type, the wall colour and the roof colour. Results differ from 0.8.0 for rooms under a roof or with outer walls in the sun.

### Fixed

- The sunlight report shares a window that runs past a partition between the rooms. One room was given all of its energy.

## [0.8.0] - 2026-12-29

### Added

- **View → Heat estimate…** shows how warm each room gets over a clear day and how much heat it stores, for brick, concrete or lightweight walls, with a temperature curve.

### Fixed

- The sunlight report now includes an outside window whose middle falls on a partition. It was counted among the windows left out.

## [0.7.0] - 2026-12-28

### Added

- **View → Sunlight through windows…** estimates the hours of sun and the energy coming through each window on a date, and through each room month by month.

## [0.6.0] - 2026-12-28

### Added

- **View → Sun and shadows** shows where the sun is on any date and time, with its shadows in the 3D view.
- **Edit → Location and north…** records where the building stands; the plan then shows a north arrow.
- Projects from 0.5 open as before. The first save over one keeps a copy ending in `.v5.bak`, unless there is one already.

## [0.5.0] - 2026-12-28

### Added

- Saving warns you when the file was changed elsewhere since you opened it.
- Room names: choose **Room name** and click inside a room.
- Projects from 0.4 open as before. The first save over one keeps a copy ending in `.v4.bak`, unless there is one already.

## [0.4.0] - 2026-12-27

### Added

- Autosave: unsaved work is kept in a recovery copy and offered back after a crash.
- Rooms: closed spaces show their floor area, and the status bar adds them up.
- Slabs of any shape: click the corners one by one. Drag for a rectangle.
- Projects from 0.3 open as before. The first save over one keeps a copy ending in `.v3.bak`.

### Changed

- Slab corners also snap to the faces of walls, so a floor or roof can sit flush with the outside.

### Fixed

- With a graphics driver that is not working, the plan stays usable and the 3D view says why it is missing.

## [0.3.0] - 2026-12-27

### Added

- Levels: add, delete and switch between them; the level below shows faintly in the plan.
- Rectangular slabs for floors and roofs, with their count, area and volume.
- **Hide upper levels in 3D**, to look inside.
- Projects from 0.2 open as before. The first save over one keeps a copy ending in `.v2.bak`.

### Changed

- Walls now join cleanly: shared ends are mitred, and a wall that ends against another stops at its face.

### Known limitations

- Very sharp corners (under about 30°) and very short, thick walls are left overlapping.
- A door or window placed at the very end of a wall reaches into the corner, where the other wall partly covers it.

### Fixed

- A size still being typed is no longer lost when you change tools, undo or redo.
- A wall can no longer be given no thickness or height, which made the saved project fail to open.
- Projects with very long file names can be saved.

## [0.2.0] - 2026-12-26

### Added

- Place doors and windows on walls, with a preview that turns red where they do not fit.
- Select a door or window to change its size or delete it.
- Door and window counts; face area and volume now leave out the openings.
- Projects from 0.1 open as before. The first save over one keeps a copy ending in `.v1.bak`.

### Changed

- The sizes are in their own toolbar, and **Delete wall** is now **Delete**.

## [0.1.0] - 2026-12-26

### Added

- Draw straight walls on a 2D plan with snapping to wall ends and a 25 cm grid.
- A 3D view that updates as you draw.
- Select, resize and delete walls; undo and redo.
- Wall totals: count, length, face area and volume.
- Save and open `.maurer` projects, keeping the previous save as `.bak`.

### Known limitations

- Wall corners are not joined, so they show small notches.
- Totals are measured along wall centre lines.
- There is no autosave yet.
