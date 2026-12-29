# Architecture

| Folder | What it does | May import |
|---|---|---|
| `maurer/core/` | Building data and rules | Standard library only |
| `maurer/geom/` | Data to vertices, camera matrices | `core`, NumPy |
| `maurer/storage/` | Project files | `core` |
| `maurer/ui/` | Qt windows and views | All of the above |

- While there are unsaved changes, `ui/autosave.py` keeps a recovery copy in the user's application data folder, locked by the window that owns it.
- Elements refer to each other by ID (`Wall.level_id`), which maps directly to Rust.
- `Level`, `Wall`, `Opening` and `Slab` are frozen. A change makes a new object, so undo only copies dictionaries. This is shallow: undo snapshots share the elements, so never change an `extra` dictionary, or anything inside it, in place.
- Geometry is derived from the data and never saved.
- `core/rooms.py` finds rooms as the closed faces of the network of wall centre lines on one level, then moves each side in by half its wall's thickness.
- `core/sun.py` computes the sun's position; `geom/shadow.py` makes the ground and the sun's camera; `ui/sun_bar.py` picks the date and time. `ui/view3d.py` draws a depth map from the sun and then the scene, testing each pixel against it.
- `geom/sunlight.py` finds the windows between a room and the outdoors and casts rays from them to the sun; `ui/sunlight_dialog.py` shows the tables.
- `core/thermal.py` steps one room temperature through a repeating sunny day; `geom/heat.py` measures each room's walls, floor and windows and feeds it the sun from `geom/sunlight.py`, on the windows (`power`) and on outer walls and roofs (`on_surfaces`). `geom/regions.py` works out what is left of a face once its windows are cut out, or of a ceiling once the rooms above are, and where to sample it. `ui/heat_dialog.py` asks for the choices and shows the table; `ui/day_curve.py` paints the curve. The sunlight report uses `heat.views` and `heat.room_energy` to share windows between rooms in the same way. The slow part (`heat.prepare`) runs once; `heat.solve` follows each change.
- `core/site.py` holds the limits of the location; `ui/site_dialog.py` asks for it.
- `core/room_names.py` matches saved names to the rooms found, by the spot each was pinned to.
- `core/slabs.py` decides which outlines can be a slab; the plan asks it before accepting a corner.
- `storage/element_text.py` writes one element as it stands in the file, and puts edited text back by checking it with the file loader; `ui/text_dialog.py` shows it.
- The 3D view uses OpenGL 2.1 so that modest graphics chips can run it.
