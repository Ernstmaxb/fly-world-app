# Fly World for Mac · 3D flight

I must warn you: this project was in fact coded by Codex

First, set it up once by following [Source and verification](#source-and-verification).
That creates **Fly World.app** beside the project folder. Double-click it to
start, and keep the two together. If you rename the folder, run
`build_launcher.py` again. The app launches this folder's Python environment in a native Qt
window. It runs locally and uses OpenGL for the arena. No server, webcam,
microphone, account or network connection is needed.

You can also open **Launch Fly World.command** or run `fly_world.py` from
PyCharm. The Python entry point selects the project’s own interpreter when
available. Run one copy per saved experiment.

## Watch the fly make a decision

1. Choose **Follow** and **0.5×**. In the **Height** gauge, lavender shows
   the fly and mint shows the food. They must meet at the same spot and
   height. An amber X means the fly has to go around that column.
2. Set **Wind** to **Breeze** or **Strong**. **To east** means that the
   air pushes the fly east. The arrow turns with the camera. Higher levels
   are windier. Choose **Off** to return to calm air.
3. Press **Space** to pause or resume and **N** for a single move. The purple
   bar is the fly's choice. If a gust changes it, the flight panel tells you
   which way the fly actually went. Hover over the bars to read their scores.
4. Choose **Practice 200 flights** to train quickly. **Test 40 flights**
   compares your fly with a beginner on the same starts and food sites in
   the selected wind. Tests leave the fly's skills unchanged.
5. Choose **Watch only** to see how the fly uses its skills without learning.
   Return to **Learn** to continue practice. Changing wind preserves its
   learning, so a change of weather can require more practice.

**Overhead** shows the map from above. **Orbit** gives a wider-angled view.
Drag to orbit, scroll to zoom, and double-click to reset the camera. The fly's
flight path is lavender. Dashed rays show how far it is from an obstacle.
Tracking boxes and sensors use the simulated positions. A pillar that
hides the fly or food temporarily fades from view but still blocks movement.

**Learning progress** summarises the most recent 20 practice flights and
plots groups of up to 20 across the last 400. **Flight history** shows moves,
bumps and gusts. **How it works** explains the display inside the app.

## Explore the brain

Select **Explore map** to enlarge the fly brain. Hover over regions, click a
signal or use the arrow keys to select a cell. In the history chart, each row
is a cell. Click a row to inspect it. The newest move appears on the right.

- The backdrop is a 2D projection of 130,054,535 presynaptic records in the
  local [FlyWire v783 synapse data](https://zenodo.org/records/10676866).
  It plots x and y as stored and collapses depth. Outlines come from the
  distribution of synapse sites. Density shading is for visibility.
  Regions overlap, so a hover label describes a prominent region at that
  point. Left and right anatomical sides are deliberately unlabelled.
- Gold shows sites where the selected cell sends signals in the dataset.
  The map stores 2,199,289 output records for the 48 cells in the game.
  A click chooses the model cell with the most nearby output sites.
- Teal and violet show negative and positive **simulated** signals. Where
  cells overlap, the display averages their values weighted by the number
  of sites. The game assigns each group a direction. The assigned direction
  is a game mechanic, independent of the cell's role in a real fly.
- **Cell connections** shows the same 48 cells as a wiring diagram. For
  background see the [FlyWire paper](https://www.nature.com/articles/s41586-024-07558-y)
  and this [illustrated guide to the adult fruit fly brain](https://pmc.ncbi.nlm.nih.gov/articles/PMC12159932/).

## What the wind does

A gust replaces one move with a step in the wind direction. It cannot
bypass a wall or collect food at the wrong height. If the fly was already
moving that way, the move counts as normal. A blocked gust counts as a
bump. Learning credits the intended move with the outcome it actually got.

| Wind | Level 1 | Level 2 | Level 3 | Level 4 |
|---|---:|---:|---:|---:|
| Off | 0% | 0% | 0% | 0% |
| Breeze | 8% | 11% | 14% | 17% |
| Strong | 16% | 22% | 28% | 34% |

These are chances per move. The wind has a separate random sequence from
the fly's choices. Both flies in a comparison encounter the same random
draws at each step, with the chance of a push determined by each fly's
current height. The learner adapts a single set of movement scores. It
does not keep separate memories for each wind setting.

## What learns

The 13 × 13 × 4 arena has 27 columns of different heights and four food sites
spread across three elevations. The controller chooses one move at a time
from north, east, south, west, up and down. Movement between cells is animated
smoothly with pitch changes, wingbeats and a shadow. This is a grid-based
model of 3D navigation. It does not simulate aerodynamic forces.

A column occupying two levels blocks L1 and L2. The fly can cross it at
L3 or L4. It cannot descend through a column or leave the arena. Each trial
ends when it reaches the food in all three dimensions or after 90 decisions.
The fly receives its position, food location and nearby obstacle information
from the simulator.

Two components influence each decision.

- **Recurrent circuit.** The project reuses a processed FlyWire v783 subset
  from the racing project. It contains 48 neuron IDs and 307 weighted directed
  connections. The wiring stays fixed. Food direction in 3D, neighbouring obstacles,
  reward and distance drive a simplified network. Each decision blends the
  previous activity with a bounded response to the new input and feedback.
  Six groups of eight neurons contribute to the movement scores. A collision
  briefly suppresses activity for blocked directions. Each group's average
  activation contributes to one score with a weight of 0.025. The
  graph shows actual simulated values in a schematic layout. These values
  have no physical units. The model represents only a small circuit.
- **Q-learning.** The fly remembers a score for each combination of floor
  position, altitude, food site and direction. Food earns +8, a collision costs
  0.8 and an ordinary move costs 0.06. A 3D distance term also rewards progress.
  The learning rate is 0.28 and the discount factor is 0.97. Random
  exploration falls from 55% to a 10% minimum with practice. At the end of
  each training flight the learner revisits its own decisions three times in
  reverse order, helping rewards propagate back along the route.

In calm air in a fresh default arena (seed 42), a controlled run went from 14 food finds
in 40 attempts to 40 in 40 after 200 practice trials. Of those 40 successful
routes, 29 included a horizontal move above an obstacle. A crossing counts
once per successful flight in the benchmark. This measures progress on the
same layout with separate evaluation seeds. Results can change with practice
or a different layout.

## Saving

The app saves learned values, wind strength and direction, arena seed, trial count and up to 400 recent
trial summaries to `local/flight.json` after practice trials, batch training
and when closing with unsaved changes. **⌘S** saves manually. Reopening starts
a new trial with the saved learning. The live activity trace, trial log and
benchmark are specific to the current session. The old fixed-height experiment
remains in `local/learning.json`. Its four-direction scores cannot represent
the new flight levels, so the 3D fly starts with a fresh learning table.

**Reset learning** clears this experiment after confirmation. **New arena**
also changes the obstacles. To keep an experiment, copy its save file before
resetting or start a separate one from this folder.

```sh
.venv/bin/python fly_world.py --paused --state-path local/second-arena.json
```

## Data credit and licences

The fly brain data comes from the [FlyWire Whole-brain Connectome Connectivity
Data](https://doi.org/10.5281/zenodo.10676866) (version 783) by the FlyWire
Consortium, shared under the [Creative Commons Attribution 4.0 licence
(CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/).

The data here has been changed from the original. `native/circuit.json` and
`dist/circuit-data.mjs` hold a small selection of 48 neurons with their
connections turned into weights. `native/atlas.npz` and the brain map picture
show synapse positions flattened into a 2D map. The FlyWire Consortium does not
endorse this project.

The code is under the MIT licence in `LICENSE`. That licence does not cover the
FlyWire data.

## Source and verification

- `fly_world.py` starts Qt and opens the main window.
- `native/model.py` implements the arena, circuit, training, evaluation and save files.
- `native/circuit.json` holds the selected FlyWire neuron IDs and edges.
- `native/viewport.py` draws the arena, fly, wind and overlays.
- `native/flight_info.py` explains each decision and its outcome.
- `native/brain_map.py` reads `native/atlas.npz` and overlays simulation values.
  To regenerate the data with the parent project's PyArrow environment, run
  `../.venv/bin/python build_atlas.py` in this folder. The 9.5 GB source
  file is only needed to rebuild the map. The app reads the compact atlas.
- `native/window.py`, `native/panels.py` and `native/theme.py` implement the controls and live plots.
- `build_launcher.py` recreates the Mac launcher and icon alongside this folder.
- `dist/` and `engine.test.mjs` belong to an earlier web prototype. The Python app runs independently of them.

To set up the environment and create the launcher, open Terminal in the
project folder. With Python 3.12 installed, run

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python build_launcher.py
```

The first check below runs the model tests. The second opens a temporary Qt
window to test rendering, controls, training, benchmarking and saving. It
keeps the normal experiment untouched.

```sh
.venv/bin/python -m unittest -v test_native_model
.venv/bin/python check_desktop.py
```
