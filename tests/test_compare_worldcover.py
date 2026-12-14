import numpy as np

from models.compare_worldcover import agreement


def test_agreement_scores():
    # 10 px. Ours: px 0-5 water. WorldCover: px 2-7 water. Px 9 not seen (ignored).
    ours = np.zeros(10, bool); ours[:6] = True; ours[9] = True
    theirs = np.zeros(10, bool); theirs[2:8] = True; theirs[9] = True
    seen = np.ones(10, bool); seen[9] = False
    s = agreement(ours, theirs, seen)
    assert s["iou"] == 4 / 8                 # both: 2-5; either: 0-7
    assert s["we_find"] == 4 / 6 and s["they_confirm"] == 4 / 6
    assert s["ours_ha"] == 0.06 and s["theirs_ha"] == 0.06
