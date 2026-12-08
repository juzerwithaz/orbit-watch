"""Run the trained U-Net on squares and save its label maps as GeoTIFFs.

Each output is on exactly the same grid as its square, with the same class codes as the
labels (1 water, 2 sand / bare soil, 3 built-up, 4 other; 0 where there was no data), so
models.evaluate can score it like any other prediction.

Run:  uv run python -m models.predict --split test
"""

import argparse
import csv

import numpy as np
import rasterio
import torch

from models.train import normalise, predict_codes
from models.unet import UNet
from pipeline.config import ROOT, load_settings


def load_model(path, device: str) -> tuple[UNet, dict]:
    ckpt = torch.load(path, map_location=device, weights_only=False)
    model = UNet(in_bands=ckpt["in_bands"], base=ckpt["base"]).to(device)
    model.load_state_dict(ckpt["state_dict"])
    return model.eval(), ckpt


def main() -> None:
    settings = load_settings()
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", default="test", choices=["train", "test"])
    parser.add_argument("--model", default=settings["model"]["out_dir"] + "/unet_best.pt")
    parser.add_argument("--out-dir", default="data/predictions/unet")
    args = parser.parse_args()

    device = "cuda" if torch.cuda.is_available() else "cpu"
    model, ckpt = load_model(ROOT / args.model, device)
    out_dir = ROOT / args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    with open(ROOT / settings["patches"]["out_dir"] / "index.csv") as f:
        patches = [p for p in csv.DictReader(f)
                   if p["exported"] == "True" and p["split"] == args.split]

    for p in patches:
        path = ROOT / settings["patches"]["out_dir"] / p["split"] / p["lake"] / f"{p['patch_id']}.tif"
        with rasterio.open(path) as src:
            raw = src.read().astype(np.float32)
            profile = src.profile | {"count": 1, "dtype": "uint8", "nodata": None}
        x = torch.from_numpy(normalise(raw[None], ckpt["norm"]["mean"], ckpt["norm"]["std"]))
        codes = predict_codes(model, x.to(device), 1)[0]
        codes[np.isnan(raw).any(axis=0)] = 0  # no satellite data -> no answer
        with rasterio.open(out_dir / f"{p['patch_id']}.tif", "w", **profile) as dst:
            dst.write(codes, 1)
    print(f"Predicted {len(patches)} {args.split} squares with the model from epoch "
          f"{ckpt['epoch']} -> {out_dir.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
