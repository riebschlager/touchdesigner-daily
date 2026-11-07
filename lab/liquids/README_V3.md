# Fluid Solver V3 — movie characters in liquid

V3 accepts an external RGBA TOP and preserves a moving character while its colors shed into the fluid. Source motion drives local currents. The character and dye share a height field, surface normals, lighting, and reflections. V1 and V2 files are separate and unchanged.

## Start with the demo

Load **fluid_movie_demo_v3.tox** into TouchDesigner, play the timeline, and view `out1`. The default is an articulated cartoon figure on transparent black, generated entirely on the GPU. No media download is needed.

Alternatively, paste **create_fluid_movie_demo_v3.py** into a Text DAT and Run Script. Every run creates a new component. The demo embeds the complete solver builder and runtime.

On the outer component's **Movie Demo** page:

1. Set **Movie with Alpha** to a local alpha-bearing movie, or assign **External TOP Override**.
2. Use **Pause**, **Step One Tick**, and **Reset Fluid and Playback** to control both movie and simulation.
3. Select the nested `fluid_solver_v3` for **Character**, **Media Fluid**, **Media Input**, and **Surface** controls.

The Movie File In TOP uses Specify Index in seconds and explicitly premultiplies its output. The procedural example is also premultiplied. For an external TOP carrying straight RGBA, change the nested solver's **Source Alpha** to **Straight**. The override takes precedence over the movie file.

For standalone use, load **fluid_solver_v3.tox**, or run **create_fluid_solver_v3.py** from a Text DAT. Assign **Media Input → Source RGBA TOP**. Dragging a TOP onto the parameter avoids path ambiguity. Custom TOP parameters resolve relative strings from the component's parent network: a sibling named `CHARACTER` is `CHARACTER`, rather than `../CHARACTER`.

The standalone solver starts with its CHOP dropper **Emit** off, no media binding, and residue off. Enable Emit to combine the original CHOP droppers with the movie. **Media Dye Density** and **Motion Drives Fluid** control media independently of Emit.

## How it works

```text
external RGBA → placement / alpha preparation → captured current source
                 ├─ reduced source → three-scale motion matching → bounded forces
                 │                                                  ↓
                 │                                        pressure projection
                 ├─ edge-weighted pigment injection → advected dye ← velocity
                 └─ high-resolution appearance → fluid advection + source refresh

character appearance + fresh source + dye density
    → combined height → smoothed normals → shared liquid shading → premultiplied display
```

The appearance field and pigment field have different purposes. Appearance is high-resolution premultiplied RGBA, continually refreshed from the current pose. Pigment is the existing low-resolution fluid dye: RGB color densities and A total density. Pigment leaves the figure and persists as independent wakes.

**Fresh Character Detail** blends current source detail into the transported appearance under the source's alpha. High values preserve facial and clothing details. Lower values expose more transported distortion. **Interior Refresh** and **Edge Refresh** pull the transported field toward the source at rates in simulation seconds. Appearance outside the figure decays at **Appearance Fade**.

Appearance advection uses the pressure-projected fluid velocity, bounded separately by **Interior Warp** and **Edge Warp**, measured in display pixels per simulation second. A protection mask reduces local advection and strengthens refresh. Protection R=1 protects; R=0 leaves the normal character controls in effect.

The combined character coverage and dye density generate a bounded artistic thickness. This is the V2 top-down 2.5D material model, not a 3D surface or physically conserved liquid volume. **Character Density for Height** controls the figure's relief. **Character Lighting Blend** reduces lighting's effect on character color while retaining the same normal field as surrounding liquid.

## Inputs and alpha

| Input | Contract |
| --- | --- |
| Source RGBA TOP | Linear working-space RGB with alpha coverage. Choose Straight or Premultiplied explicitly. Blank means transparent black. |
| Optional Motion TOP | Signed R/G velocity in domain UV per **simulation second**, A confidence in 0–1. B is ignored. Data must already be aligned with the placed source and use a floating-point format. |
| Optional Protection TOP | R protection mask, 0–1, in source-image coordinates. It follows source placement and rotation. |
| Existing Source / Color CHOP | Same droppers and channel layouts as V1/V2. Enable Emit to use them. |

The source is fitted inside the display without stretching, then offset, scaled, and rotated. The external motion TOP is sampled in **domain coordinates**, so any source placement or rotation must also be reflected in the supplied motion vectors. Its vector units are not assumed to match a particular optical-flow operator. Convert pixels/frame or other units before assigning it.

Fully transparent source pixels are cleared to zero RGB, nonfinite input values are discarded, and alpha is clamped. HDR RGB is allowed. The display output remains HDR; downstream tone mapping may be useful.

The source and protection mask remain frozen while the solver is paused. Surface/material controls still update the rendered view. Avoid feeding the solver's outputs back into any source, protection, motion, or Matcap binding. Direct media bindings to the solver's internal TOPs are rejected before cooking; indirect external dependency cycles are the caller's responsibility.

## Motion estimation

The portable estimator compares alpha and premultiplied RGB in three coarse-to-fine block searches, at strides of 4, 2, and 1 simulation cells. It estimates displacement at the current image location and converts it to velocity using the time between source captures. Alpha makes silhouette movement visible even for a flat-colored character.

Matching confidence depends on local image variation and match error. **Minimum Motion Confidence** suppresses unreliable estimates. **Maximum Source Speed** caps source velocity, and **Maximum Media Acceleration** caps its force. Motion is sampled at the staggered velocity faces and applied before viscosity and pressure projection. Its force scales with substep seconds; source motion is not re-estimated per substep.

This is an artistic local-motion estimator, with an approximately ±11-cell search range per source update. It can misidentify motion on repeating patterns, fast limbs, large jumps, occlusions, or untextured interiors. It does not infer skeletons or semantic body parts. Start at modest gains; use an external motion TOP for authored vectors or a more advanced estimator. The simulation has no GPU-to-CPU readback during normal operation.

## Timing and discontinuities

**Simulation Driven** captures the source once per fluid tick. **Media Playback Seconds** is updated to the end of that tick before source capture. Drive a Movie File In TOP's Specify Index from that parameter, as the demo does. Substeps reuse the same captured image and motion field. More substeps therefore do not multiply dye emission or force.

**External Source Seconds** mode captures at most once per application frame. Assign External Source Seconds to a monotonically increasing timestamp for the source; its default expression is `absTime.seconds`. Align its time scale with simulation seconds. Catch-up ticks within one application frame reuse the same captured image/motion. This mode is for externally clocked TOPs; it cannot reconstruct source frames that were never delivered.

**Optional Actual Source Seconds** can describe the actual movie position independently of the driving clock; -1 disables it. The demo supplies the Movie File In's actual frame index divided by movie FPS, so a loop or backward seek invalidates motion history. This marker is evaluated after source capture. A backward timestamp, source gap larger than **Maximum Source Gap**, new source binding, clock change, pause/resume, or **Reset Source Motion History** also suppresses the next motion estimate.

For external playback, connect the actual movie time or pulse Reset Source Motion History when seeking. Source image changes without a timestamp discontinuity cannot always be distinguished from legitimate fast motion.

**Reset All** clears fluid, appearance, source/motion history, residue, and playback time. Display/grid resizing and boundary changes also reset state. **Clear Dye** preserves the character appearance, velocity, and residue. TOX load restarts simulation history rather than resuming a saved fluid snapshot.

## Controls to try

| Goal | Controls |
| --- | --- |
| Preserve the face and pose | Keep Fresh Character Detail around .85–1; use a face protection mask if needed. |
| Melt the silhouette | Lower Edge Refresh; raise Edge Warp and Media Dye Density. |
| Add longer colored wakes | Lower fluid Dye Decay; increase Media Dye Density. |
| Make motion stir more strongly | Raise Motion Force Gain gradually. Inspect Source Motion first. |
| Reduce noisy motion | Raise Minimum Motion Confidence or lower Motion Match Error Limit. |
| Emphasize raised paint | Raise Maximum Height or Character Density for Height; tune Roughness and lighting. |
| Avoid old pose imprints | Leave Residue off, as in the defaults. Enabling it records all wet pigment, including movie pigment. |

The fluid grid defaults to **384 × 256**. The appearance/display defaults to **960 × 640**. Both are adjustable independently; matching aspect ratios are recommended. Height smoothing is specified in simulation cells and scaled to display resolution. A larger display increases appearance-cache, shading, and normal-generation cost without increasing pressure-solve resolution. Start with the defaults before attempting 1080p or larger displays.

## Nine outputs

| Output | Content / resolution |
| --- | --- |
| `out1` | Final display or selected diagnostic. Display resolution. Transparent mode is premultiplied RGBA. |
| `out2` | Raw dye: RGB color densities, A total density. Simulation resolution. |
| `out3` | Reconstructed signed UV velocity per simulation second in RG; B=0, A=1. Simulation resolution. |
| `out4` | Smoothed combined character/fluid height in R. Display resolution. |
| `out5` | Combined surface normals encoded as `n*.5+.5`; A height. Display resolution. |
| `out6` | Stationary residue: straight RGB, A coverage. Simulation resolution. |
| `out7` | Transported character appearance before Fresh Character Detail blending. Premultiplied RGBA, display resolution. |
| `out8` | Source motion: signed RG UV/s, B confidence, A=1. Simulation resolution. **Output confidence is B; external input confidence is A.** |
| `out9` | Captured placed source, premultiplied RGBA. Display resolution. |

Existing outputs 1–6 retain their meanings; height/normals now include the character and use display resolution. Appearance diagnostics add Character, Source Motion, and Source RGBA.

## Validation

Tested in TouchDesigner **2025.33230 on macOS**. All **103 recorded behavioral checks passed** (52 media, 24 core fluid, 15 demo/movie, 12 TOX reload). See `validation/v3/` for measured results, a preview, checks, and file hashes. Builders are self-contained; they use TDAPI if installed and retain the existing project's native-API fallback.

Run `validate_media_td.py` in a Text DAT and call `module.validate(test_solver, output_directory)`. It changes controls, creates fixtures beside the test component, and leaves the test paused with automatic clock/control callbacks disabled. Use a fresh disposable test copy. Tests cover source capture, alpha, resolution separation, motion direction and units, confidence, source discontinuities, force, refresh, protection, emission rates, pause/step, diagnostics, and error handling.

The original core fluid validator is also run against V3 with CHOP emission enabled and media unbound. Demo validation covers movie decoding with alpha, source selection, playback control, and standalone/demo TOX save/reload. Synthetic footage provides reproducible checks; final tuning for a particular character clip remains artistic work.
