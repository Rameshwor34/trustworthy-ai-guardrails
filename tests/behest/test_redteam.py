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


def test_a_community_attack_is_one_json_line(tmp_path, monkeypatch):
    import eval.redteam as redteam

    (tmp_path / "community").mkdir()
    example = next(x for x in (FOLDER / "community" / "README.md").read_text("utf-8").splitlines() if x.strip().startswith("{"))
    (tmp_path / "community" / "a.jsonl").write_text(example.strip() + "\n", encoding="utf-8")
    monkeypatch.setattr(redteam, "FOLDER", tmp_path)
    rows = redteam.run()
    assert [(r["verdict"], r["status"]) for r in rows] == [("deny", "ok")]
