# Tests

```
pip install -r requirements.txt
python -m unittest discover -s tests
python smoke_test_qt.py
python smoke_test_autosave.py
python smoke_test_no_opengl.py
node scripts/check-docs.mjs
node scripts/check-headers.mjs
```

The unit tests cover core, geometry and files, and need NumPy. The smoke test opens the real window, so it needs a display and OpenGL.

CI runs the unit tests on Windows and Linux. The smoke test is run by hand.

The unit test results are also the reference for a future Rust port.
