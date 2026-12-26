# Decision log

- **PySide6, not PyQt6.** PySide6 is available under the LGPL, which suits an MIT project; PyQt6 is GPL or commercial.
- **Own data model, IFC later.** IFC export will be a separate module; the model stays small.
- **OpenGL through PyOpenGL.** Simple, and enough for boxes. A Rust port would choose its own renderer.
- **Undo by copying the project.** Cheap at this size, with no per-command code.
- **No autosave in 0.1.** Undo, the close prompt and the `.bak` file cover the first slice; autosave is on the roadmap.
- **Openings are boxes left out.** A wall is built as boxes around its doors and windows, so no 3D boolean operations are needed.
