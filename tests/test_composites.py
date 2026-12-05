from datetime import datetime
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
import xarray as xr

from pipeline.composites import REFLECTANCE_BANDS, dn_offset, to_reflectance


def fake_item(day: str, baseline: str):
    """Just enough of a STAC item for our functions: a datetime and properties."""
    return SimpleNamespace(
        datetime=datetime.fromisoformat(day),
        properties={"s2:processing_baseline": baseline},
    )


def test_offset_depends_on_processing_baseline():
    assert dn_offset(fake_item("2024-03-10", "05.10")) == -1000.0
    assert dn_offset(fake_item("2021-03-10", "03.00")) == 0.0


def test_to_reflectance_applies_offset_per_date_and_nodata():
    times = pd.to_datetime(["2021-03-10", "2024-03-10"])
    # 2 dates x 1 x 2 pixels. Second pixel of each date is 0 = no data.
    values = np.array([[[2000, 0]], [[2000, 0]]], dtype="float32")
    ds = xr.Dataset({b: (("time", "y", "x"), values) for b in REFLECTANCE_BANDS},
                    coords={"time": times})
    items = [fake_item("2021-03-10", "03.00"), fake_item("2024-03-10", "05.10")]

    refl = to_reflectance(ds, items)["B03"].values
    assert refl[0, 0, 0] == pytest.approx(0.2)  # old baseline: 2000 / 10000
    assert refl[1, 0, 0] == pytest.approx(0.1)  # new baseline: (2000 - 1000) / 10000
    assert np.isnan(refl[:, 0, 1]).all()        # 0 became NaN
