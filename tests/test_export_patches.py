from labeling.export_patches import patch_windows, split_for


def test_windows_tile_without_overlap_and_drop_edges():
    wins = patch_windows(height=889, width=916, size=128)
    assert len(wins) == 6 * 7  # 889 // 128 = 6 rows, 916 // 128 = 7 cols
    r, c, last = wins[-1]
    assert (r, c) == (5, 6)
    # last square ends inside the image: the leftover strips are dropped, not padded
    assert last.row_off + last.height <= 889 and last.col_off + last.width <= 916
    # squares touch but never overlap
    _, _, first = wins[0]
    _, _, second = wins[1]
    assert second.col_off == first.col_off + first.width


def test_split_is_by_whole_lake():
    settings = {"split": {"test_lakes": ["puzhal"]}}
    assert split_for("puzhal", settings) == "test"
    assert split_for("chembarambakkam", settings) == "train"
