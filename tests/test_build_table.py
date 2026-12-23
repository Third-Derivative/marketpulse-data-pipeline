"""Tests for build_table.py. They read the CSV files in the repository."""

import pandas as pd
import pytest

import build_table as bt


@pytest.fixture(scope="module")
def original():
    return bt.original_table()


@pytest.fixture(scope="module")
def corrected():
    return bt.corrected_table()


def test_original_table_matches_the_notebook(original):
    """Values are from the notebook's saved output of September 2025."""
    assert len(original) == 20
    first = original.iloc[0]
    assert original.index[0] == pd.Timestamp("2025-09-04")
    assert first["Open_META"] == 752.62 and first["Open_AAPL"] == 240.0
    assert first["Change_AMZN"] == -1.42
    assert original.index[3] == pd.Timestamp("2025-09-01")
    assert original["Open_GOOGL"].iloc[3] == 208.44


def test_original_prices_are_all_one_day_off(original):
    gap = original["real_date"] - original.index
    assert (gap == pd.Timedelta(days=1)).all()
    assert (original.index.day_name() == "Sunday").sum() == 3


def test_apple_jump_in_the_newsletter_fixes_the_right_day():
    """The Aug 7 issue reports Aug 6: Apple up 5.09% to $213.25."""
    news = bt.read_newsletters().set_index("Date")
    assert "Apple surging 5.09% to $213.25" in news.loc["2025-08-07",
                                                       "summary"]
    apple = bt.read_prices("AAPL")
    assert apple.loc["2025-08-06", ["Change", "Close"]].tolist() == [
        5.09, 213.25]


def test_newsletter_dates_in_the_text_match_the_notebook():
    news = bt.read_newsletters()
    assert len(news) == 32
    assert (news["Date"] == news["notebook_date"]).all()


def test_the_split_issue_is_counted_as_one(corrected):
    """Its second half is dated Labor Day in the file."""
    assert corrected.loc["2025-08-07", "newsletter_words"] == 150 + 124
    assert corrected.loc["2025-08-07", "newsletter_row"] == 31


@pytest.mark.parametrize("text, expected", [
    ("On Sep 7, 2025, Morning Brew", "2025-09-07"),
    ("On September 3rd, 2025, Morning Brew", "2025-09-03"),
    ("On August 31st, 2025, Morning Brew", "2025-08-31"),
    ("Morning Brew reported on May 1, 2025", None)])
def test_date_from_text(text, expected):
    found = bt.date_from_text(text)
    assert pd.isna(found) if expected is None else (
        found == pd.Timestamp(expected))


def test_corrected_table_has_only_trading_days(corrected):
    assert len(corrected) == 21
    assert corrected.index[0] == pd.Timestamp("2025-08-07")
    assert corrected.index[-1] == pd.Timestamp("2025-09-05")
    assert corrected.index.dayofweek.max() <= 4
    assert pd.Timestamp("2025-09-01") not in corrected.index  # Labor Day
    assert corrected.loc["2025-09-03", "change_GOOGL"] == 9.14
    assert not corrected.isna().any().any()


def test_changes_agree_with_closing_prices():
    for ticker in bt.TICKERS:
        prices = bt.read_prices(ticker)
        from_close = prices["Close"].pct_change() * 100
        assert (from_close - prices["Change"]).abs().max() < 0.006


def test_reddit_days_are_new_york_days(tmp_path):
    pd.DataFrame({
        "score": [5, 9, 7], "notes(num_comments)": [1, 2, 3],
        "created_iso": ["2025-08-08T01:00:00+00:00",    # 9 PM on Aug 7
                        "2025-08-08T13:00:00+00:00",    # 9 AM on Aug 8
                        "2025-08-08T21:00:00+00:00"],   # 5 PM on Aug 8
    }).to_csv(tmp_path / "reddit.csv", index=False)
    reddit = bt.read_reddit(tmp_path)
    assert reddit["Date"].dt.day.tolist() == [7, 8, 8]
    assert bt.top_posts(reddit)["score"].tolist() == [5, 9]


def test_saved_table_is_current_and_holds_no_text(corrected):
    saved = pd.read_csv(bt.OUTPUT, index_col="Date", parse_dates=True)
    pd.testing.assert_frame_equal(saved, corrected, check_dtype=False,
                                  check_freq=False)
    assert all(pd.api.types.is_numeric_dtype(kind) for kind in saved.dtypes)
