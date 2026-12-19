# Pipeline test asset (not game content)

This folder is a **small test fixture** for the Blender pipeline. It is **not a game asset** and
must not be shipped or installed in the game.

* The source `.blend` is not stored here. `check_pipeline.py` builds it with Blender 4.5.9
  (`fb_make_test_asset.py`): a bevelled block ("test_body") and a bevelled collar ("test_collar"),
  232 triangles, one atlas material, sockets `SF_B_root`, `flame`, `cartridge`, and a hidden
  FONT label "PIPELINE TEST ASSET - NOT A GAME ASSET". It is written to the build folder.
* `pipeline_test_tex.png` - generated 256x256 test atlas (grid, hazard stripe, marker squares).
* `pipeline_test.lma` - exported game-format gun model (2 parts, 5 nodes, 232 triangles, 290
  vertices) that the game's own `Lma.cpp` loader accepted.
* `manifest.json` - export manifest (sizes, nodes, parts, materials, texture).
* `scene_report.json`, `validate_lma.json` - validation reports from the scene and LMA checks.
* The render views (left/right orthographic, front/rear three-quarter, wireframe, clay,
  textured and `sheet.png`) are produced by `check_pipeline.py` in its build folder and are not
  stored here, to keep the repo small.

Regenerate the `.blend`, the LMA, the texture and all renders from the repo root with
`game/tools/blender_pipeline/check_pipeline.py`.
