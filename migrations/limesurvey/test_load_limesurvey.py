import pathlib

import pytest
from load_limesurvey import (
    is_junk,
    is_response_table,
    is_timings_table,
    load_state,
    report_oversized,
    save_state,
)


@pytest.mark.parametrize(
    "table",
    [
        "lime_survey_791627_bck",
        "lime_survey_599933__XX",
        "lime_survey_193436_new",
        "lime_survey_193436_timings_new",
        "lime_old_tokens_123456_20240101000000",
        "lime_tokens_458336",
    ],
)
def test_junk_is_excluded(table):
    assert is_junk(table)


@pytest.mark.parametrize(
    "table",
    ["lime_surveys", "lime_survey_123456", "lime_questions", "lime_survey_links"],
)
def test_real_tables_are_kept(table):
    assert not is_junk(table)


def test_response_and_timings_are_distinguished():
    response_name = "lime_survey_123456"
    timings_name = "lime_survey_123456_timings"

    assert is_response_table(response_name)
    assert not is_response_table(timings_name)

    assert is_timings_table(timings_name)
    assert not is_timings_table(response_name)

    # lime_surveys and lime_survey_links must not be mistaken for response tables
    assert not is_response_table("lime_surveys")
    assert not is_response_table("lime_survey_links")


def test_report_oversized_continues_when_none_found():
    assert report_oversized({}, skip_oversized=False)


def test_report_oversized_stops_unless_skipping():
    assert not report_oversized({"lime_survey_123456": 2400}, skip_oversized=False)
    assert report_oversized({"lime_survey_123456": 2400}, skip_oversized=True)


def test_state_roundtrip(tmp_path: pathlib.Path):
    state_file = tmp_path / "loaded_tables.json"
    assert load_state(state_file) == set()

    save_state(state_file, {"lime_surveys", "lime_survey_123456"})
    assert load_state(state_file) == {"lime_surveys", "lime_survey_123456"}
