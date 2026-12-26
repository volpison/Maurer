# Tests

```
python -m unittest discover -s tests   # core, geometry, files (needs NumPy)
python smoke_test_qt.py                # opens the real window (needs a display and OpenGL)
node scripts/check-docs.mjs
node scripts/check-headers.mjs
```

CI runs the unit tests on Windows and Linux. The smoke test is run by hand.

The unit test results are also the reference for a future Rust port.
