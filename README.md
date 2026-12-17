[![make.fun bounty](https://make.fun/badge/u-tidy-panda-57-1115-night-shift-operator-retro-f06b832e.svg)](https://make.fun/bounty/u-tidy-panda-57-1115-night-shift-operator-retro-f06b832e?utm_source=github&utm_medium=readme&utm_campaign=u-tidy-panda-57-1115-night-shift-operator-retro-f06b832e) [![rank](https://make.fun/badge/u-tidy-panda-57-1115-night-shift-operator-retro-f06b832e/Hagai17/night-patch-dec17/rank.svg)](https://make.fun/bounty/u-tidy-panda-57-1115-night-shift-operator-retro-f06b832e/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-tidy-panda-57-1115-night-shift-operator-retro-f06b832e) [![reward](https://make.fun/badge/u-tidy-panda-57-1115-night-shift-operator-retro-f06b832e/Hagai17/night-patch-dec17/reward.svg)](https://make.fun/bounty/u-tidy-panda-57-1115-night-shift-operator-retro-f06b832e?utm_source=github&utm_medium=readme&utm_campaign=u-tidy-panda-57-1115-night-shift-operator-retro-f06b832e)

# Night Shift Operator — Retro Mission Patch

A program that draws one original retro-futuristic mission patch for an
autonomous night-shift AI operator: a cream-domed robot with a glowing teal
visor, waving one hand and holding a steaming coffee mug in the other, set
against a banded mid-century sun, a crescent moon, four-point stars and a
tilted orbit ring with a satellite. The emblem sits inside a stitched orange
merrow border with curved "NIGHT SHIFT" / "OPERATOR" lettering on a navy
band and a "07" unit tag — bold silhouettes and a limited screen-print
palette (navy, cream, orange, mustard, teal) so it stays readable at sleeve
patch size.

Pure Python standard library: a hand-written scanline rasterizer renders at
2x supersampling, box-downsamples to 1024x1024, and encodes the PNG with
zlib. Lettering is a hand-defined stroke font drawn along circular arcs.
Fully deterministic — no clock, no randomness, no external assets.

## Run

```sh
python3 main.py            # writes /output/entry.png
ENTRY_OUTPUT=entry.png python3 main.py   # write somewhere else
```

Output: 1024x1024 PNG, well under 1 MiB.
