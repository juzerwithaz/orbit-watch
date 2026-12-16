# How well does OrbitWatch label the map?

OrbitWatch labels every 10 m pixel of a Sentinel-2 image as **water**, **sand / bare soil**,
**built-up** or **other**. Two labellers are compared:

- **Rules**: water index (MNDWI > 0), ESA WorldCover for built-up, low plant index + bright
  red for bare ground. No training.
- **U-Net**: a 7.8 M-parameter segmentation network trained on the rules' labels ("weak"
  labels) for 196 squares of 3 Chennai lakes; validation on 34 held-out squares.

Test lake: **Puzhal**, never used in training. Months: March and August 2024.

## Short answer

| | Water vs not-water (mean IoU) | Water IoU | Water found (recall) |
|---|---|---|---|
| Rules | **0.89** | 0.82 | 96 % |
| U-Net | **0.88** | 0.82 | 96 % |
| A second human labelling (agreement ceiling) | 0.89 | 0.83 | 96 % |

*On the fair test below (12 squares labelled from scratch).*

- **Water, the class v1 is built on, is reliable:** about 96 % of real water is found, and
  about 85 % of what is called water really is water.
- **The U-Net does not beat the rules.** It learned from the rules' labels, and on a fair
  test it matches them, no better.
- **Sand / bare soil is not reliable** (IoU ~0.1), even between two human labellings.

## Two test sets, and why the first one misleads

**1. Corrected labels (50 Puzhal squares).** To save time, these were made by taking the
rules' output and fixing mistakes by hand.

| | Mean IoU (4 classes) | Water | Sand | Built-up | Other |
|---|---|---|---|---|---|
| Rules | 0.97 | 0.99 | 0.93 | 0.97 | 0.99 |
| U-Net | 0.75 | 0.97 | 0.56 | 0.68 | 0.80 |

The rules score near-perfectly because **the answer key was built from their own answers**
(anchoring bias: whatever looked roughly right was left as it was). This set says little
about which labeller is better.

**2. From-scratch labels (12 Puzhal squares, the fair test).** 6 places, chosen at random
with a fixed seed (3 shoreline, 2 dry land, 1 mostly water), each in both months. Drawn on
empty layers without seeing either labeller's output.

| | Mean IoU (4 classes) | Water | Sand | Built-up | Other | Built-up + other joined |
|---|---|---|---|---|---|---|
| Rules | 0.40 | 0.82 | 0.12 | 0.40 | 0.27 | 0.71 |
| U-Net | 0.39 | 0.82 | 0.11 | 0.35 | 0.27 | 0.68 |
| Corrected labels | 0.42 | 0.83 | 0.12 | 0.44 | 0.27 | 0.73 |

The last row is the key: **the same person's two labellings agree only 0.42** on 4 classes.
A model cannot be measured more precisely than humans agree, so the low 4-class numbers are
mostly about *how the classes were defined*, not about the labellers' errors:

- **Built-up**: in the from-scratch set it was drawn as whole neighbourhoods (houses plus
  trees, yards, empty plots); everywhere else it is just roofs and paving. Joining built-up
  with other removes this gap and lifts the score from ~0.4 to ~0.7.
- **Sand / bare soil**: "bare or not" is a judgement call at 10 m pixels. The two human
  labellings agree only ~12 %.
- **Water** doesn't have this problem: every labeller lands at ~0.82 IoU.

## Where water goes wrong

- **Marshes**: shallow water under reeds and floating plants was labelled "other" by hand;
  both labellers call part of it water. This is most of the false water.
- **Small ponds**: a pond 20–40 m wide is only 2–4 pixels; its edge pixels mix water,
  bank and trees, so it can look like land.
- **Green water**: algae-covered ponds look like trees in true colour but are dark in
  near-infrared, so the water index still catches them.

## A second, independent check: ESA WorldCover 2020

The hand labels above cover one lake. To test more lakes, our water map was compared with
**ESA WorldCover 2020**, a 10 m land-cover map made by a different team with a different
method (machine learning on Sentinel-1 radar and Sentinel-2 images). Its "permanent water"
class means water most of the year. Ours for the same year: water in at least 75 % of the
clear months of 2020. Same year, same pixel grid.

| Lake | Our water | WorldCover water | Agree (IoU) | We find | They confirm |
|---|---|---|---|---|---|
| Lake Mead, USA | 7,761 ha | 8,305 ha | **0.93** | 93 % | 100 % |
| Puzhal, Chennai | 1,788 ha | 1,763 ha | **0.92** | 96 % | 95 % |
| Vihar, Mumbai | 399 ha | 422 ha | **0.92** | 93 % | 99 % |
| Lake Nakuru, Kenya | 6,087 ha | 6,210 ha | **0.98** | 98 % | 100 % |
| Lake Bumbunga, Australia | 929 ha | 809 ha | **0.85** | 99 % | 86 % |
| Chembarambakkam, Chennai | 1,147 ha | 1,097 ha | 0.64 | 80 % | 76 % |
| Bellandur, Bengaluru | 27 ha | 25 ha | 0.26 | 42 % | 40 % |

*We find: of WorldCover's water, the share we also call water. They confirm: of our water,
the share WorldCover also calls water.*

- **Five lakes on four continents agree at 0.85–0.98 IoU.** Two very different methods
  draw nearly the same lakes.
- **Chembarambakkam** swung from 1,112 to 2,163 ha within 2020, so a wide band of shore was
  water only part of the year. The maps differ only there: the WorldCover water we leave
  out was water in ~64 % of months by our count, just under our 75 % line, and most of our
  extra water is shallow edge that WorldCover calls "herbaceous wetland". The two maps put
  the "most of the year" line in different places, rather than one of them being wrong.
- **Bellandur** has only ~25 ha of open water, much of it under water hyacinth: the
  WorldCover water we miss is never water for us (see "Where water goes wrong").
- **What this can't check: change.** WorldCover exists only for 2020 and 2021, and JRC
  Global Surface Water on Planetary Computer stops at 2020, so no independent map covers
  2023–2024. The change classes are checked by lakes whose story is known (see the README).

Reproduce: `uv run python -m models.compare_worldcover`

## Radar: how well does it measure the cloudy months?

Radar (Sentinel-1) measures the months that cloud hid from the photos. Each lake's clear photos
teach a rule that tells water from land by the strength of the echo (Fisher's linear discriminant
on the VV and VH channels). Each year is then measured with a rule learned from the **other years
only**, and compared with that year's photos.

| Lake | Clear months tested | Typical error | Worst month | Used? |
|---|---|---|---|---|
| Lake Mead, USA | 34 | **3.0 %** | 56 % | yes |
| Marina, Chennai | 26 | **3.8 %** | 22 % | yes |
| Lake Nakuru, Kenya | 47 | **3.8 %** | 32 % | yes |
| Vihar, Mumbai | 30 | **4.7 %** | 51 % | yes |
| Puzhal, Chennai | 33 | **5.5 %** | 36 % | yes |
| Chembarambakkam, Chennai | 37 | **6.1 %** | 27 % | yes |
| Bellandur, Bengaluru | 27 | **8.3 %** | 38 % | yes |
| Lake Bumbunga, Australia | 47 | 28.0 % | 90 % | **no** |

*Error: difference in water area, as a share of the lake's full size. Typical = median.*

The limit for using radar (10 %) was set before these results were known. The worst months have
three causes, all checked by looking at the pictures:

- **The photo was wrong, not the radar.** Vihar, June 2020 (51 %): thin cloud the cloud mask missed.
  The same at Chembarambakkam (September 2020) and Nakuru (April 2023, November 2024). These four
  photos are no longer used: radar and the months on both sides all contradict them.
- **Wind.** Lake Mead, November 2024 (photo 7,478 ha, radar 4,385 ha): waves scatter the pulse back,
  so the whole lake turns as grey as land. A one-month radar dip now counts as "not known".
- **A dry lake bed.** Puzhal, June 2019 (photo 19 ha, radar 381 ha): smooth mud reflects like water.
  So the story only names a "lowest month" from a clear photo.

Limits: the photos are the only truth here, so this measures agreement, not absolute accuracy.
The rule for a doubtful photo was tightened after seeing Nakuru, so those two cases are not an
independent test of it.

Reproduce: `uv run python -m pipeline.radar --lake puzhal_lake`

## How it was measured

- Scores are counted per pixel and added up over all squares before computing them (one
  confusion matrix), so big squares count more than tiny ones.
- **IoU** = overlap ÷ union of predicted and true area for a class; **mean IoU** gives every
  class equal weight, so a rare class can't hide behind a common one.
- Pixels with no satellite data are left out.
- Reproduce: `uv run python -m models.evaluate --pred-dir data/predictions/unet --name unet --scratch`
  (and `--pred-dir data/labels/auto --name rules`). Results are saved in `data/eval/`.

## Limits

- **Small test**: 12 squares (6 places × 2 months), one lake, one labeller. Good enough to
  trust water; too small to rank close results.
- **One labeller**: the "agreement ceiling" compares two labellings by the same person;
  different people would likely disagree more.
- **Weak training labels**: the U-Net learned from the rules, so it inherits their mistakes.
  To beat the rules it would need some hand-labelled training squares.
- **Built-up and sand need one fixed definition** before their scores mean much.

## What this means for the product

v1 measures **change in water area** between dates. That depends on the water class, which
is reliable here. Since rules and U-Net are equal on water, either can be used. The rules
are simpler and need no GPU, while the U-Net is the path to improving once better labels
exist. Sand and built-up results should be shown only as a rough guide, and any change is
reported as a *detected change*, never as a judgement about why it happened.
