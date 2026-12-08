"""U-Net: gives every pixel of a square a class (semantic segmentation).

Shape of the "U", for one 128 x 128 square with 6 bands:

    in 6 x 128 x 128
      down1  32 x 128 ----------------------------------------> up1  32 x 128 -> out 4 x 128
        down2  64 x 64 ---------------------------------> up2  64 x 64
          down3  128 x 32 ------------------------> up3  128 x 32
            down4  256 x 16 ---------------> up4  256 x 16
                        bottom  512 x 8

Left side (encoder): each level halves the size and doubles the number of "feature maps"
(channels). Small but deep = it sees a wide area at once and understands context
("shore next to a village").
Right side (decoder): each level doubles the size back up.
Arrows = skip connections: the encoder's sharp, full-detail maps are handed straight across
and joined with the decoder's, so edges come out crisp instead of blurry.

Output: 4 scores per pixel, one per class (water, sand / bare soil, built-up, other).
The highest score wins. Class code 0 (no data) is not predicted; training ignores it.
"""

import torch
from torch import nn

CLASS_CODES = (1, 2, 3, 4)  # output channel i  <->  label code CLASS_CODES[i]


class DoubleConv(nn.Module):
    """Two rounds of: 3x3 convolution -> batch norm -> ReLU. The basic building block.

    Convolution: a small 3x3 window slides over the image and computes a weighted sum; the
    weights are what the network learns (e.g. "bright in SWIR, dark in green" = soil).
    Batch norm: re-centres the numbers so training stays stable.
    ReLU: keeps positives, sets negatives to 0, which lets the network learn non-linear rules.
    """

    def __init__(self, c_in: int, c_out: int):
        super().__init__()
        self.block = nn.Sequential(
            nn.Conv2d(c_in, c_out, 3, padding=1, bias=False),  # padding=1 keeps the size
            nn.BatchNorm2d(c_out),
            nn.ReLU(inplace=True),
            nn.Conv2d(c_out, c_out, 3, padding=1, bias=False),
            nn.BatchNorm2d(c_out),
            nn.ReLU(inplace=True),
        )

    def forward(self, x):
        return self.block(x)


class UNet(nn.Module):
    def __init__(self, in_bands: int = 6, n_classes: int = len(CLASS_CODES), base: int = 32):
        super().__init__()
        widths = [base, base * 2, base * 4, base * 8]          # 32, 64, 128, 256
        self.downs = nn.ModuleList()
        c = in_bands
        for w in widths:
            self.downs.append(DoubleConv(c, w))
            c = w
        self.pool = nn.MaxPool2d(2)                            # halves the size
        self.bottom = DoubleConv(widths[-1], widths[-1] * 2)  # 512 at 8 x 8
        self.ups, self.up_convs = nn.ModuleList(), nn.ModuleList()
        c = widths[-1] * 2
        for w in reversed(widths):
            self.ups.append(nn.ConvTranspose2d(c, w, 2, stride=2))  # doubles the size
            self.up_convs.append(DoubleConv(w * 2, w))  # *2: joined with the skip connection
            c = w
        self.head = nn.Conv2d(widths[0], n_classes, 1)  # 1x1: features -> one score per class

    def forward(self, x):
        skips = []
        for down in self.downs:
            x = down(x)
            skips.append(x)       # remember the full-detail version for the way up
            x = self.pool(x)
        x = self.bottom(x)
        for up, conv, skip in zip(self.ups, self.up_convs, reversed(skips)):
            x = up(x)
            x = conv(torch.cat([x, skip], dim=1))  # join along the channel axis
        return self.head(x)       # (batch, 4, H, W) raw scores ("logits")


def count_parameters(model: nn.Module) -> int:
    """How many numbers the network learns."""
    return sum(p.numel() for p in model.parameters() if p.requires_grad)
