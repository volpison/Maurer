# Maurer

A small proof-of-concept BIM tool in Python, Qt 6 and NumPy. Draw walls, doors, windows and slabs on several levels in a 2D plan and see them in 3D.

**Version 0.10:** walls, doors, windows, levels, named rooms with their areas, slabs of any shape, location and north, sun and shadows on any date and time, sunlight through windows, a first heat estimate for each room with the sun on windows, walls and roof, editing an element as text, autosave and a warning before saving over outside changes.

## Run it

Python 3.10 or newer:

Windows (PowerShell):

```
pip install -r requirements.txt
python -m maurer
```

Linux Mint or Ubuntu (first `sudo apt install python3-venv`):

```
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m maurer
```

On Linux Mint or Ubuntu, if the window does not open, install one system library: `sudo apt install libxcb-cursor0`.

## More

- [Getting started](docs/user-guide/getting-started.md)
- [Roadmap](ROADMAP.md)
- [Documentation](docs/index.md)
- [License: MIT](LICENSE)
