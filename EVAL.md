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
