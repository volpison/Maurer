# Architecture

| Folder | What it does | May import |
|---|---|---|
| `maurer/core/` | Building data and rules | Standard library only |
| `maurer/geom/` | Data to vertices, camera matrices | `core`, NumPy |
| `maurer/storage/` | Project files | `core` |
| `maurer/ui/` | Qt windows and views | All of the above |

- Elements refer to each other by ID (`Wall.level_id`), which maps directly to Rust.
- `Level` and `Wall` are immutable. A change makes a new object, so undo only copies dictionaries.
- Geometry is derived from the data and never saved.
- The 3D view uses OpenGL 2.1 so that modest graphics chips can run it.
