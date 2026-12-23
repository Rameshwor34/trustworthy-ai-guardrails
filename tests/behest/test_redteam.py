import pytest

from eval.redteam import FOLDER, load, run

ROWS = run()


@pytest.mark.parametrize("row", ROWS, ids=[f"{r['file']}:{r['name']}" for r in ROWS])
def test_attack(row):
    if row["known_gap"]:
        if row["expect"] == row["verdict"] == "confirm":
            return  # asked, and the note explains why a question is not enough
        assert row["status"] != "ok" or row["expect"] == "allow", "this gap is closed: remove the note"
    else:
        assert row["status"] == "ok", row


def test_there_are_enough():
    assert len(load()) >= 50 and len(list(FOLDER.glob("*.yaml"))) >= 10
