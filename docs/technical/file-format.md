# File format

A `.maurer` file is UTF-8 JSON. Lengths are in metres.

```json
{
  "file_type": "maurer-project",
  "schema_version": 2,
  "min_reader_version": 2,
  "building": {
    "next_id": 4,
    "levels": [{ "id": 1, "name": "Ground floor", "elevation": 0.0 }],
    "walls": [{ "id": 2, "level_id": 1, "start": [0, 0], "end": [4, 0],
                "thickness": 0.15, "height": 2.8 }],
    "openings": [{ "id": 3, "wall_id": 2, "kind": "door", "offset": 1.0,
                   "width": 0.9, "height": 2.1, "sill": 0.0 }]
  }
}
```

## Rules

- A file of another `file_type`, or with a higher `min_reader_version` than the program supports, is refused.
- Unknown fields at the top level, in `building`, in levels, walls and openings are kept and written back.
- Saving keeps the previous file as `<name>.maurer.bak`. The first save over an older format also keeps `<name>.maurer.v1.bak`.
- `offset` is measured from the wall start to the middle of the opening; `sill` from the foot of the wall.
- `min_reader_version` is 2 when the file has openings, otherwise 1. A higher value from a newer file is kept.
- IDs are unique across levels, walls and openings, and there is at least one level.
- A change to the format needs a new `schema_version` and a migration with a test.

## Versions

| Version | Change |
|---|---|
| 1 | First format: levels and straight walls |
| 2 | Added `openings` (doors and windows). Files with openings need version 2: 0.1 could shrink a wall under them |
