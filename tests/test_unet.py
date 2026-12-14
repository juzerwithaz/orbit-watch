import pytest

# The U-Net needs PyTorch (~2.5 GB). The GitHub test run skips it to stay fast;
# on a laptop with the "ml" group installed these tests run as normal.
torch = pytest.importorskip("torch")

from models.unet import UNet, count_parameters


def test_output_is_one_score_per_class_per_pixel():
    model = UNet(in_bands=6, n_classes=4, base=8).eval()  # small for a fast test
    out = model(torch.randn(2, 6, 128, 128))
    assert out.shape == (2, 4, 128, 128)  # same height and width as the input


def test_full_size_model_parameter_count():
    assert 7_000_000 < count_parameters(UNet()) < 9_000_000  # ~7.8 M for base=32
