# First-burn checklist: one session, one piece of scrap

**Answers:** do the SVGs import correctly into the Glowforge app (size, parts, colors, order), and does the burned piece match the file (size, registration)?

**Does not answer:** power, speed, material suitability, kerf, jig fit or tonal calibration. Use the makerspace's approved stock, settings and procedure, and stay with the machine while it runs.

**Budget:** about an hour. Tick boxes, take screenshots, and write numbers only where asked. Keep software checks, app observations and physical measurements separate.

## Generate the synthetic acceptance pack

If you already have a pack in `output/maker-demo/run-*`, use it. A small engine change does not invalidate a pack for this test: what matters is the exact file you import. Otherwise, from the checkout with the proof extra installed in `.venv`, run:

```bash
.venv/bin/python scripts/maker_demo.py
```

For a checkout without that environment, run `uv run --extra proof scripts/maker_demo.py`.

The script creates a fresh `output/maker-demo/run-*` folder, prints the manifest and SVG paths, and verifies each job. Keep the folder together so the manifests can still find the source. To confirm that a pack is unchanged, substitute its manifest path:

```bash
.venv/bin/python main.py --verify-manifest "MANIFEST_PATH" --json
```

## Identify the exact job

- Date/operator: ____________________
- Pack folder: ____________________
- Workflow revision (first 16 characters, from `unified-trimmed/*_workflow.json`): ____________________
- Browser, app date and machine model: ____________________
- Stock label/supplier, measured thickness and ruler/caliper resolution: ____________________

## App import (no burn)

Record the app's defaults **before** changing any assignment. Take a screenshot of each file.

**`unified-trimmed/*_operations.svg`** (the one to burn). Expect a 2.000 × 2.000 in canvas with three separate parts: the engraving image, a blue L and a red circle.

- [ ] Imported size: ____________________
- [ ] Image is upright and centered in the circle (sun upper right, "SAMPLE 01" at the bottom)
- [ ] Circle and L are separate from the image
- [ ] Default operations: image ________ / red circle ________ / blue L ________
- [ ] Default order: ____________________ (the tool intends engrave, score, cut)
- [ ] The small L at the top left, outside the circle, is visible and selectable

**`legacy-circle/*_cut.svg`**. Expect 2.000 × 2.000 in, one image and one blue circle.

- [ ] Size ________ ; blue circle assigned to ________ (this decides whether blue stays the legacy cut color)

As time and energy allow:

| File | Check | Observed |
|---|---|---|
| `unified-untrimmed/*_operations.svg` | Same canvas and artwork placement as the trimmed file | |
| `legacy-heart/*_cut.svg` | Outline follows the edge of the masked artwork | |
| `jig/*_operations.svg` | Six pockets, each with centered artwork; compare the canvas with its workflow JSON | |
| `unified-trimmed/*_proof.pdf` | One page, both images upright, full revision text, blank sign-off fields | |

Optional structure tests, if `output/first-burn/C-import-only/` is still on this machine. Import only; **never burn** these:

- [ ] `C1-href-only.svg`: does the image appear? If yes, the duplicated `xlink:href` can be dropped, which halves SVG size.
- [ ] `C2-use-two-copies.svg`: do both copies appear (4.000 × 2.000 in)? If yes, a jig SVG can embed its artwork once instead of once per pocket.

## One physical sample

Burn `unified-trimmed/*_operations.svg` only.

- [ ] Operations set explicitly to engrave, score, cut. Final order: ____________________
- [ ] Engrave settings used: power ________ speed ________ passes ________ **LPI ________** focus/height ________
- [ ] Photo taken and piece labelled with the revision

LPI matters here because the file is 300 DPI. If the app engraves at a different line count, it may resample the dots. Look closely at the mountain for bands or a woven pattern, and note what you see: ____________________

If anything unexpected happens, such as a wrong size, missing part or odd order, stop and record it. Do not retry with a changed file.

| Measure | Expected | Observed |
|---|---|---|
| Piece diameter, two readings 90° apart | 2.000 in minus kerf | |
| Engraved art, width × height | 1.300 × 1.307 in | |
| Long horizontal rule: gap from each end to the piece's edge, measured along the rule | about 0.31 in each (±0.015) | L / R |
| Middle of that rule to the bottom edge, at center | about 0.50 in (±0.015) | |
| Blue L scored and visible on the leftover sheet | yes | |
| "SAMPLE 01" legible | yes | |

Left and right gaps that differ by more than about 0.02 in point to a raster/cut registration problem. Equal gaps with a wrong bottom distance point to a vertical offset. These tolerances are for reading this sample; they are not a calibrated accuracy claim.

QR readability, pocket fit and repeat placement need their own jobs. For pockets, measure your blanks and follow the [two-phase jig workflow](maker-workflow.md#registered-pocket-jig-one-blank-then-a-grid).

## Record the conclusion

- App observations: ____________________
- Physical measurements and limitations: ____________________
- Photo filenames: ____________________
- Follow-up change or decision: ____________________

Copy the results into the maker workflow [acceptance record](maker-workflow.md#acceptance-record) and the roadmap's evidence boundary, labelled *app observation* or *physical measurement*. One sample does not close untested combinations, and generating a proof does not record customer approval.
