# Selected cast → animated parts

A selected concept is the actual cast art. `puppetType` describes a suggested
construction, not permission to replace that artwork with a stock silhouette.
Use the existing native `lib/cut.js` and its `cutPuppet` for selected illustrations.

1. Inspect every selected model sheet in request.json. Choose the view needed by
   the shot. Trace its silhouette precisely in original image pixels, excluding
   the background and other views. Use holes for gaps between limbs and body.
2. Split the head and working limbs with polygons and joint pivots. Walkers need
   legs; a speaker needs a head and gesturing hand. Keep face, costume and colours
   intact. Use overlap only at joints where the underlying artwork really belongs
   behind the part; do not leave a duplicate hand in the body. Additional views
   become additional rigs with the same character ID.
3. Write this recipe (coordinates below illustrate the schema, not a real cast):

```json
{"rigs":{"hero-front":{
  "character":"cast-01",
  "polygon":[[40,40],[200,40],[200,400],[40,400]],
  "holes":[], "anchor":[120,400],
  "parts":[
    {"name":"head","polygon":[[40,40],[200,40],[200,150],[40,150]],"pivot":[120,145]},
    {"name":"arm","polygon":[[160,155],[200,155],[200,290],[160,290]],"pivot":[170,170]}
  ],
  "order":["body","head","arm"]
}}}
```

4. Run `uv run --with pillow python cast_assets.py --request request.json
   --recipe cast-recipe.json --book site/<slug>`. It preserves source RGB pixels,
   writes transparent PNG parts and a native CUT manifest to `img/cut/`, and
   retains the recipe and source bindings. It does not generate new artwork or
   call a paid API. Do not edit the baked outputs by hand.
5. Load `../img/cut/cut.js` and `../lib/cut.js` after paper.js in each chapter.
   Copy lib/cut.js from the native picture-book template if this tier lacks it.
   Build `const hero = cutPuppet(cam.stage, 'hero-front')` and animate
   `hero.pose({x:500,y:700,s:.5,parts:{head:angle,arm:gesture}},frame)`.
   Anchors, pivots and dimensions are source pixels; choose world scale accordingly.
   Use CUT_FACE for speech, cutWalk for properly split legs, and real story actions.
6. Inspect stills and motion against the selected art. Include only rigs actually
   used in delivered chapters; add later characters/views when those chapters are
   made. Every baked rig must visibly appear and at least one articulated part
   must move relative to its body in runtime samples. A static card or a hidden
   reference next to a stock puppet is not a completed cast.

Host acceptance independently re-bakes from current project-owned original images,
compares all part files and the native manifest, and checks visible articulated
use during playback. This proves source binding and sampled motion, not semantic
quality of a polygon, a gesture or a story. Director review must still inspect
cut edges, joint gaps, faces, contact, occlusion and action continuity.
