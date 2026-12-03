# Camera reference images

These are shared Studio resources, independent of any project or story. They are
not previews of a generated book. All twelve options use the same person, orange
jacket, cream plant pot and garden / greenhouse setting.

## Visual contract

Only change the variable the option is teaching. Framing changes the crop, not
the actor or scene. Overhead changes the camera angle. Transitions change the
background, never the actor's identity or the held object. Safety examples add
exact overlays to the unchanged wide shot. All outputs use a 900 x 600 canvas,
the same illustration style and Studio green for diagram annotations.

Do not generate twelve independent illustrations: that introduces changes to
costume, proportions, scenery and object position which confuse the comparison.
The first four framing images must show full body, knees, waist and shoulders
respectively. Overhead must show the crown of the head and top of the plant pot,
not a frontal figure with a downward arrow. A dissolve must show actual image
overlap. Match cut must preserve the pot's screen coordinates. Holding is shown
by identical pixels at different times, not by a motion effect.

## Asset inventory

| Files | Visual difference |
| --- | --- |
| `camera-wide`, `camera-medium-wide`, `camera-medium`, `camera-close` | progressively tighter crops of one master |
| `camera-overhead` | vertical top-down view of the same character and setting |
| `transition-cut` | adjacent A and B images separated by a hard boundary |
| `transition-dissolve` | A, actual 50% A/B composite, B |
| `transition-match` | A and B with a registered pot and matching pose |
| `transition-hold` | identical picture at 0, 2 and 4 seconds |
| `safe-80`, `safe-70` | centered frame with the exact percentage of width and height |
| `safe-captions` | bottom 20% reserved; face, hands and pot above the band |

- Framing: one garden master is cropped from wide/full body, to knees-up,
  waist-up and head-and-shoulders. The overhead view is genuinely top-down.
- Transitions: cut and match use two large frames. Cut changes location at one
  hard boundary. Match marks the same pot in the same screen position across
  that boundary. Dissolve uses an actual blended middle frame; hold repeats the
  exact same frame at three times. These are teaching examples, not generated
  video or a promise about a project's timing.
- Safe areas: centered 80% and 70% are percentages of both frame dimensions.
  Captions reserve exactly the bottom 20%. Overlays are drawn deterministically.

The three source images were generated with gpt-image-2 via new-imagegen, with
`garden` as the visual reference for `overhead`. The indoor scene composites the
exact garden actor onto the empty `room` background, so identity and pose cannot
drift. Sources are retained
as WebP. Regenerate the twelve delivery assets with:

```sh
uv run --with pillow python studio/assets/visual-camera/build.py
```

Review both editing cards and selected summaries after changing these assets.
Keep labels and explanations in `studio/i18n.js`; only numbers and A/B markers
are baked into the diagrams. The static asset allowlist is in `studio/server.py`.
