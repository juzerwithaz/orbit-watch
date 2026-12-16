import numpy as np
from PIL import Image
from rasterio.transform import from_origin

from pipeline.frames import draw_frame, photo, radar_picture

GRID = dict(transform=from_origin(400000, 1450000, 10, 10), crs="EPSG:32644")


def test_photo_is_clear_where_cloud_hid_the_ground():
    rgb = np.full((3, 4, 4), 0.1, np.float32)
    rgb[:, 0, 0] = np.nan
    out = photo(rgb)
    assert out.shape == (4, 4, 4) and out.dtype == np.uint8
    assert out[3, 0, 0] == 0 and out[3, 1, 1] == 255 and out[0, 1, 1] > 0


def test_radar_water_is_tinted_blue_and_land_stays_grey():
    echo = np.full((2, 4, 4), -8.0, np.float32)
    water = np.zeros((4, 4), bool)
    water[0] = True
    out = radar_picture(echo, water)
    assert out[2, 0, 0] > out[0, 0, 0] + 40                    # blue
    assert out[0, 2, 2] == out[1, 2, 2] == out[2, 2, 2] > 100  # grey


def test_frame_has_a_shoreline_and_is_not_too_big(tmp_path):
    size = 3000
    water = np.zeros((size, size), bool)
    water[1000:2000, 1000:2000] = True
    picture = np.full((4, size, size), 255, np.uint8)
    picture[:3] = 60
    draw_frame(picture, water, **GRID, out=tmp_path / "f.webp")
    img = np.array(Image.open(tmp_path / "f.webp").convert("RGBA")).astype(int)
    assert max(img.shape) <= 1200
    near = img[..., 0] - img[..., 2] > 60  # yellow: much more red than blue (WebP is lossy)
    ys, xs = np.where(near)
    h, w = near.shape
    assert 0.30 < ys.min() / h < 0.36 and 0.63 < ys.max() / h < 0.70  # around the lake ...
    assert not near[h // 2 - 20:h // 2 + 20, w // 2 - 20:w // 2 + 20].any()  # ... not inside it
