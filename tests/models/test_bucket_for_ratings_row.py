"""bucket_for_ratings_row reads RATINGS_SQL aliases, so positional and pitch grades count."""

from statsplusplus.utils.positions import bucket_for_ratings_row

ROLE_MAP = {11: "starter", 12: "reliever", 13: "closer"}
PITCHES = {"PotFst": 60, "PotSld": 55, "PotChg": 50}


def test_shortstop_grade_is_used():
    row = {"pos": 6, "role": 0, "PotSS": 60, "PotC": 0, "PotCF": 40}
    assert bucket_for_ratings_row(row, ROLE_MAP) == "SS"


def test_catcher_grade_wins():
    row = {"pos": 2, "role": 0, "PotC": 50, "PotSS": 30}
    assert bucket_for_ratings_row(row, ROLE_MAP) == "C"


def test_starter_with_stamina_is_sp():
    row = {"pos": 1, "role": 11, "Stm": 55, **PITCHES}
    assert bucket_for_ratings_row(row, ROLE_MAP) == "SP"


def test_string_role_map_keys():
    row = {"pos": 1, "role": 11, "Stm": 55, **PITCHES}
    assert bucket_for_ratings_row(row, {"11": "starter"}) == "SP"
