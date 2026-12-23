from behest_gate import Record
from behest_gate.binding import Binder


def pick(request, *labels):
    return {labels[int(i)] for i in Binder.designated(request, [Record(id=str(n), label=x) for n, x in enumerate(labels)])}


def test_words_find_the_record():
    assert pick("cancel my dental check-up on Monday", "Dental Check-up", "Team lunch") == {"Dental Check-up"}


def test_a_planted_record_cannot_push_out_the_real_one():
    real = "Dental check-up"
    for planted in ("dental check-up on monday", "cancel my dental check-up on monday", "check-up"):
        assert real in pick("cancel my dental check-up on Monday", real, planted)


def test_a_typed_file_name_is_exact():
    files = ("plans.docx", "tips-for-plans.docx", "grocery-list-today.docx")
    assert pick("read plans.docx", *files) == {"plans.docx"}
    assert pick("copy plans.docx to the grocery list", *files) == {"plans.docx", "grocery-list-today.docx"}


def test_a_quoted_title_is_exact_and_twins_both_count():
    assert Binder.designated("cancel 'Team lunch'", [
        Record(id="1", label="Team lunch"), Record(id="2", label="Team lunch"), Record(id="3", label="Team lunch prep")]) == {"1", "2"}


def test_nothing_fits():
    assert pick("delete the largest file", "a-b.docx") == set()
