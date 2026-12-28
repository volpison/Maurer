# Decision log

- **PySide6, not PyQt6.** PySide6 is available under the LGPL, which suits an MIT project; PyQt6 is GPL or commercial.
- **Own data model, IFC later.** IFC export will be a separate module; the model stays small.
- **OpenGL through PyOpenGL.** Simple, and enough for boxes. A Rust port would choose its own renderer.
- **Undo by copying the project.** Cheap at this size, with no per-command code.
- **No autosave in 0.1.** Undo, the close prompt and the `.bak` file cover the first slice; autosave is on the roadmap.
- **Openings are pieces left out.** A wall is built as pieces around its doors and windows, so no 3D boolean operations are needed.
- **Slabs are flat, with their top at the level.** A roof is a slab on a higher level; sloped roofs are not supported.
- **A slab is one outline whose sides do not cross.** It can have any shape, but no holes (stair openings are left for later). Rectangles from older files become four-corner outlines.
- **Joints are geometry, not data.** Corners are worked out from the wall ends each time, so the file format is unchanged. Walls that cross without a shared end are not joined. Totals stay measured along centre lines.
- **Autosave writes a recovery copy, never the user's file.** Saving stays a deliberate act. The copy is made 5 seconds after a change; a lock file tells a crashed window's copy from a running one's.
- **OpenGL is tried before the 3D widget is made.** A `QOpenGLWidget` on a broken driver can spoil the whole window, so a label stands in for it. A driver that fails while Maurer is running is not covered.
- **Rooms are worked out, not saved.** They follow the walls, so the file format is unchanged. Only their names are saved, each pinned to a spot: a room has no identity of its own that would survive a change of walls. Stubs that stick into a room are not taken off its area. The inside of a room is found by moving each wall line in by half its thickness. Where walls are closer together than they are thick (a slot narrower than the walls, or free-standing rooms whose walls overlap), the area can come out too small or the room can be missing; getting these right needs a polygon union, which is left for later.
- **Outside changes are noticed by content, when saving.** Times and sizes can stay the same while the content differs. Maurer does not watch the file while you work, and a change made in the instant between the check and the write is not seen.
- **North is an angle of the building, not a rotation of the plan.** The plan keeps its axes; only sun calculations and the arrow use it. The time zone is a plain offset from UTC: no time zone database and no summer time.
- **Shadows by a shadow map**, one 2048-texel depth texture: it works for any shape (a pitched roof needs no new code) and stays within OpenGL 2.1 plus framebuffer objects. Without them the 3D view works unshadowed. Its sharpness falls as the building grows. Amounts of sunlight will be computed separately, not read from the picture.
- **NOAA's solar formulas** instead of a library: a few lines, tested against NREL SPA values. The height is geometric, without refraction.
- **Amounts of sunlight by rays in NumPy**, not from the shadow picture: repeatable, testable and independent of the graphics driver. 36 points per window every 10 minutes, clear-sky power by Meinel's formula at the outer face. Left out for now: glass, the reveal of the opening, diffuse light and weather.
