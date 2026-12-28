# File format

A `.maurer` file is UTF-8 JSON. Lengths are in metres.

```json
{
  "file_type": "maurer-project",
  "schema_version": 6,
  "min_reader_version": 4,
  "building": {
    "next_id": 6,
    "levels": [{ "id": 1, "name": "Ground floor", "elevation": 0.0 }],
    "walls": [{ "id": 2, "level_id": 1, "start": [0, 0], "end": [4, 0],
                "thickness": 0.15, "height": 2.8 }],
    "openings": [{ "id": 3, "wall_id": 2, "kind": "door", "offset": 1.0,
                   "width": 0.9, "height": 2.1, "sill": 0.0 }],
    "slabs": [{ "id": 4, "level_id": 1, "outline": [[0, 0], [4, 0], [4, 3], [0, 3]],
                "thickness": 0.15 }],
    "room_names": [{ "id": 5, "level_id": 1, "at": [2, 1], "name": "Kitchen" }],
    "site": { "latitude": -10.5, "longitude": -40.25, "utc_offset": -3, "north": 30 }
  }
}
```

## Rules

- A file of another `file_type`, or with a higher `min_reader_version` than the program supports, is refused.
- Unknown fields at the top level, in `building`, in levels, walls, openings and slabs are kept and written back.
- Saving keeps the previous file as `<name>.maurer.bak`. The first save over an older format also keeps `<name>.maurer.v<old schema>.bak`, such as `.v1.bak` or `.v2.bak`; a copy that already exists is not replaced.
- `offset` is measured from the wall start to the middle of the opening; `sill` from the foot of the wall.
- `min_reader_version` is 4 when the file has slabs, else 3 when it has several levels, else 2 when it has openings, else 1.
- A slab's `outline` is its corners in order, clockwise or not, at least three of them; its sides do not cross or touch. Its top is at the elevation of its level.
- From a file of a newer schema, `schema_version` and `min_reader_version` are kept when saving.
- A slab with `start` and `end` and no `outline` is read as a rectangle. 0.3 writes these into a version 4 file that had no slabs.
- A room name is pinned at `at` and belongs to the room that holds that spot; rooms themselves are not saved. Names of a level that no longer exists are dropped. They do not raise `min_reader_version`: versions 0.3 and 0.4 keep them without showing them.
- `site` is `null` until a location is entered. Degrees: latitude north and longitude east are positive; `north` is clockwise from the +y axis of the plan to true north. `utc_offset` is in hours. It does not raise `min_reader_version`: older versions keep it without showing it.
- IDs are unique across levels, walls and openings, and there is at least one level.
- A change to the format needs a new `schema_version` and a migration with a test.

## Versions

| Version | Change |
|---|---|
| 1 | First format: levels and straight walls |
| 2 | Added `openings` (doors and windows). Files with openings need version 2: 0.1 could shrink a wall under them |
| 3 | Added `slabs`. Files with slabs or several levels need version 3 |
| 4 | A slab's `start` and `end` became `outline`, so it can have any shape. Files with slabs need version 4 |
| 5 | Added `room_names` |
| 6 | Added `site` |

## Recovery copies

A `.recovery` file is JSON with `file_type` `maurer-recovery`, `original` (the project file it came from, or null) and `project` (the format above). It lives in the application data folder, not beside the project, and is deleted when the work is saved or deliberately thrown away. Only its owner can read it (on systems with permission bits). A damaged one is renamed to `.damaged` and kept. One that cannot be read now, or needs a newer Maurer, is left as it is and offered again later.

## Noticing outside changes

When a project is opened or saved, Maurer remembers a SHA-256 of the file's bytes and compares it before saving over the same path. A recovery copy stores it as `original_mark`.
