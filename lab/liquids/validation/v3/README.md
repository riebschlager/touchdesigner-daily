# V3 validation

Recorded on TouchDesigner 2025.33230, macOS. All 103 behavioral checks passed:

- `media_validation.json`: 52 source, alpha, motion, refresh, protection, timing, resize, and diagnostic checks.
- `core/validation.json`: 24 fluid/CHOP regression checks. The V2 core validator is adapted for V3's default-disabled CHOP dropper. Its transported-dye fixture uses an internal Select TOP, so it tests nonzero data rather than attempting a wire across component boundaries.
- `demo_validation.json`: 15 procedural-character, alpha-movie, playback, loop, and override checks.
- `reload_validation.json`: 12 standalone/demo TOX reload and binding checks.

`preview.png` shows the production defaults after one simulation second. `source.png` is the corresponding transparent character input. `manifest.json` identifies the delivered builders, TOX files, and movie fixture.

The small `fixtures/character_alpha.mov` is an Animation/qtrle alpha movie generated from the demo's own procedural character at 12 fps. It exists only to exercise actual movie decoding, frame changes, and loop boundaries. The demo itself requires no external assets.

Run validators inside TouchDesigner Text DATs. Use disposable copies: they create fixtures and change parameters. Disable clocks while testing.

```python
# Standalone solver copy:
op('validate_media').module.validate(op('fluid_solver_v3'), '/absolute/output')
op('validate_core').module.validate(op('another_solver_copy'), '/absolute/core_output')

# Movie demo copy; supply the included movie fixture:
op('validate_demo').module.validate(
    op('fluid_movie_demo_v3'), '/absolute/output',
    '/absolute/path/validation/v3/fixtures/character_alpha.mov')

# Load the saved TOX files into a test parent, disable their clocks, pause them,
# then wait at least one application frame before checking on-load behavior:
op('validate_reload').module.validate(demo_copy, standalone_copy, '/absolute/output')
```

The media validator deliberately freezes the solver's parameter callbacks during direct runtime calls, avoiding unrelated reset events while it changes grid sizes in one Python invocation. Demo callbacks are compiled by the builder before enabling interaction. Source vectors are validated using a known one-cell translation: measured median X velocity was 0.625 UV/s, equal to `(1/96)/(1/60)`.
