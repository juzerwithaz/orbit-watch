"""Train the U-Net on the packaged squares (data/model/*.npz).

One EPOCH = every training square seen once. Each step:
  1. take a batch of squares, randomly flipped/rotated (augmentation: a lake upside down is
     still a lake, so the network gets more variety for free);
  2. predict, measure how wrong it is (the LOSS), and nudge all 7.8 M weights a little in
     the direction that makes the loss smaller (gradient descent, done by the optimiser).
After each epoch, score the VALIDATION squares (never trained on). The version with the best
validation mean IoU is saved: later epochs can start memorising the training squares
(overfitting), and validation is how we notice.

Writes data/model/unet_best.pt, history.csv and learning_curves.png.

Run:  uv run python -m models.train
"""

import csv
import json
import time

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import torch
from torch.nn import functional as F

from models.metrics import confusion_matrix, scores
from models.unet import CLASS_CODES, UNet
from pipeline.config import ROOT, load_settings

IGNORE = 255  # target value for pixels training must skip (label code 0, no data)


def to_targets(Y: np.ndarray) -> np.ndarray:
    """Label codes 1..4 -> network channels 0..3; code 0 (no data) -> IGNORE."""
    t = Y.astype(np.int64) - 1
    t[Y == 0] = IGNORE
    return t


def normalise(X: np.ndarray, mean, std) -> np.ndarray:
    """(value - band mean) / band std, then no-data (NaN) -> 0, i.e. 'an average pixel'."""
    X = (X - np.asarray(mean, np.float32)[:, None, None]) / np.asarray(std, np.float32)[:, None, None]
    return np.nan_to_num(X, nan=0.0)


def augment(x: torch.Tensor, y: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
    """Random flip + rotation by 0/90/180/270 degrees, the same for image and labels."""
    k = int(torch.randint(0, 4, ()))
    x, y = torch.rot90(x, k, (-2, -1)), torch.rot90(y, k, (-2, -1))
    if torch.rand(()) < 0.5:
        x, y = torch.flip(x, (-1,)), torch.flip(y, (-1,))
    return x, y


def class_weights(targets: np.ndarray, n_classes: int) -> np.ndarray:
    """Rarer classes count more: weight ~ 1 / sqrt(share). (Full 1/share would let a rare
    class dominate; the square root is a common middle ground.) Scaled to average 1."""
    counts = np.bincount(targets[targets != IGNORE].ravel(), minlength=n_classes)
    w = 1 / np.sqrt(counts / counts.sum())
    return w / w.mean()


@torch.no_grad()
def predict_codes(model, X: torch.Tensor, batch_size: int) -> np.ndarray:
    """Label codes (1..4) for every pixel of every square."""
    model.eval()
    out = [model(X[i:i + batch_size]).argmax(1) for i in range(0, len(X), batch_size)]
    return np.asarray(CLASS_CODES, np.uint8)[torch.cat(out).cpu().numpy()]


def main() -> None:
    settings = load_settings()
    cfg, data_dir = settings["train"], ROOT / settings["model"]["out_dir"]
    torch.manual_seed(cfg["seed"]), np.random.seed(cfg["seed"])
    device = "cuda" if torch.cuda.is_available() else "cpu"
    norm = json.loads((data_dir / "norm.json").read_text())

    def load(name):
        d = np.load(data_dir / f"{name}.npz")
        X = torch.from_numpy(normalise(d["X"], norm["mean"], norm["std"])).to(device)
        return X, d["Y"], torch.from_numpy(to_targets(d["Y"])).to(device)

    Xtr, _, Ttr = load("train")
    Xva, Yva, Tva = load("val")
    weights = class_weights(Ttr.cpu().numpy(), len(CLASS_CODES))
    print("class weights:", dict(zip(("water", "sand", "built-up", "other"), weights.round(2))))

    model = UNet(in_bands=Xtr.shape[1], base=cfg["base_channels"]).to(device)
    opt = torch.optim.Adam(model.parameters(), lr=cfg["learning_rate"])
    # Learning rate: start at the full value and glide down to ~0 by the last epoch, so
    # early steps explore and late steps fine-tune.
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=cfg["epochs"])
    w = torch.tensor(weights, dtype=torch.float32, device=device)

    history, best = [], -1.0
    t0 = time.time()
    for epoch in range(1, cfg["epochs"] + 1):
        model.train()
        order, total = torch.randperm(len(Xtr), device=device), 0.0
        for i in range(0, len(Xtr), cfg["batch_size"]):
            idx = order[i:i + cfg["batch_size"]]
            x, y = augment(Xtr[idx], Ttr[idx])
            loss = F.cross_entropy(model(x), y, weight=w, ignore_index=IGNORE)
            opt.zero_grad()
            loss.backward()   # work out how each weight affected the loss
            opt.step()        # nudge the weights
            total += loss.item() * len(idx)
        sched.step()

        with torch.no_grad():
            model.eval()
            val_loss = sum(F.cross_entropy(model(Xva[i:i + 16]), Tva[i:i + 16], weight=w,
                                           ignore_index=IGNORE, reduction="sum").item()
                           for i in range(0, len(Xva), 16)) / (Tva != IGNORE).sum().item()
        s = scores(confusion_matrix(Yva, predict_codes(model, Xva, 16)))
        row = {"epoch": epoch, "train_loss": total / len(Xtr), "val_loss": val_loss,
               "val_mean_iou": s["mean_iou"],
               **{f"val_iou_{n.split()[0].replace('-', '')}": s[n]["iou"]
                  for n in ("water", "sand / bare soil", "built-up", "other")}}
        history.append(row)
        flag = ""
        if s["mean_iou"] > best:
            best, flag = s["mean_iou"], "  <- best so far, saved"
            torch.save({"state_dict": model.state_dict(), "base": cfg["base_channels"],
                        "in_bands": Xtr.shape[1], "norm": norm, "epoch": epoch},
                       data_dir / "unet_best.pt")
        if epoch % 5 == 0 or flag:
            print(f"epoch {epoch:>3}  train loss {row['train_loss']:.3f}  val loss "
                  f"{val_loss:.3f}  val mean IoU {s['mean_iou']:.3f}{flag}")

    print(f"done in {time.time() - t0:.0f} s, best val mean IoU {best:.3f}")
    with open(data_dir / "history.csv", "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=history[0].keys())
        writer.writeheader()
        writer.writerows(history)
    plot_history(history, data_dir / "learning_curves.png")


def plot_history(history: list[dict], out) -> None:
    ep = [h["epoch"] for h in history]
    fig, (a, b) = plt.subplots(1, 2, figsize=(11, 4))
    a.plot(ep, [h["train_loss"] for h in history], color="#257de0", lw=2, label="training")
    a.plot(ep, [h["val_loss"] for h in history], color="#f47230", lw=2, label="validation")
    a.set_title("Loss (lower = better)", loc="left")
    a.legend(frameon=False)
    for key, col, name in (("val_iou_water", "#257de0", "water"),
                           ("val_iou_sand", "#f2a600", "sand / bare"),
                           ("val_iou_builtup", "#ec4647", "built-up"),
                           ("val_iou_other", "#7a8a6e", "other")):
        b.plot(ep, [h[key] for h in history], color=col, lw=2, label=name)
    b.set_title("Validation IoU per class (higher = better)", loc="left")
    b.set_ylim(0, 1)
    b.legend(frameon=False, ncol=2, loc="lower right")
    for ax in (a, b):
        ax.set_xlabel("epoch")
        ax.grid(alpha=0.25)
        ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(out, dpi=100)
    plt.close(fig)


if __name__ == "__main__":
    main()
