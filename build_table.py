"""Join stock prices, Reddit activity and newsletter summaries by day.

Rebuilds the class notebook's table from the CSV files two ways:

* ``original_table`` repeats the notebook, mistakes included (20 rows).
* ``corrected_table`` puts every price on its real trading day (21 rows).

Run ``python build_table.py`` to compare them and save the corrected table.
Only counts and scores are taken from Reddit: no usernames and no post text.
"""

import argparse
import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "Data Exploration"
OUTPUT = ROOT / "corrected_table.csv"

TICKERS = ["META", "NVDA", "PLTR", "GOOGL", "AMZN", "AAPL"]
NEW_YORK = "America/New_York"
MARKET_OPEN = 9 * 60 + 30  # minutes after midnight in New York
MARKET_CLOSE = 16 * 60

# One issue was saved as two summaries. The second half carries the date of
# Labor Day, but it is the end of the August 7 issue: a public copy of that
# issue holds both parts.
SECOND_HALVES = {pd.Timestamp("2025-09-01"): pd.Timestamp("2025-08-07")}

DATE_IN_TEXT = re.compile(
    r"^On ([A-Z][a-z]{2})[a-z]* (\d{1,2})(?:st|nd|rd|th)?, (\d{4})")


def read_prices(ticker, folder=DATA_DIR):
    """Read one stock's daily prices, dated as in the file."""
    table = pd.read_csv(folder / f"{ticker}.csv", encoding="utf-8-sig",
                        thousands=",")
    table["Date"] = pd.to_datetime(table["Date"], format="%d-%b-%y")
    table["Change"] = table["Change"].str.rstrip("%").astype(float)
    return table.set_index("Date").sort_index()


def read_reddit(folder=DATA_DIR):
    """Read post times, scores and comment counts, in New York time."""
    table = pd.read_csv(
        folder / "reddit.csv",
        usecols=["score", "notes(num_comments)", "created_iso"])
    table.columns = ["score", "comments", "created"]
    created = pd.to_datetime(table["created"], utc=True)
    table["created"] = created.dt.tz_convert(NEW_YORK)
    table["Date"] = table["created"].dt.tz_localize(None).dt.normalize()
    table["minute"] = (table["created"].dt.hour * 60
                       + table["created"].dt.minute)
    return table


def date_from_text(summary):
    """Return the date that a summary opens with, or NaT."""
    match = DATE_IN_TEXT.match(summary)
    if not match:
        return pd.NaT
    return pd.to_datetime(" ".join(match.groups()), format="%b %d %Y")


def read_newsletters(folder=DATA_DIR):
    """Read the summaries with their date in the text and in the notebook."""
    table = pd.read_csv(folder / "morning.csv")
    table.columns = ["summary"]
    table["Date"] = table["summary"].map(date_from_text)
    assigned = pd.date_range("2025-08-07", "2025-09-07")[::-1]
    table["notebook_date"] = assigned
    return table


def top_posts(reddit):
    """Return the highest-scoring post of each New York day."""
    return reddit.loc[reddit.groupby("Date")["score"].idxmax()].set_index(
        "Date")


def original_table(folder=DATA_DIR):
    """Repeat the notebook's join.

    The notebook read each trading date as midnight UTC and converted it to
    New York time. That is 8 PM on the day before, so every price moved back
    one day. It then dropped the two newest days of Reddit posts.
    """
    prices = {}
    for ticker in TICKERS:
        table = read_prices(ticker, folder)
        label = (table.index.tz_localize("UTC").tz_convert(NEW_YORK)
                 .tz_localize(None).normalize())
        prices[ticker] = table.set_index(label)
    joined = pd.DataFrame({
        f"{column}_{ticker}": prices[ticker][column]
        for column in ("Open", "Change") for ticker in TICKERS})
    joined["real_date"] = read_prices(TICKERS[0], folder).index

    posts = top_posts(read_reddit(folder)).sort_index(ascending=False)
    joined = joined.join(posts.iloc[2:][["score", "comments"]])
    news = read_newsletters(folder).set_index("notebook_date")
    joined["newsletter_row"] = pd.Series(range(len(news)), news.index)
    complete = joined.dropna().sort_index(ascending=False)
    complete["newsletter_row"] = complete["newsletter_row"].astype(int)
    complete.index.name = "Date"
    return complete


def corrected_table(folder=DATA_DIR):
    """Join the three sources on their real dates, one row per trading day."""
    prices = {ticker: read_prices(ticker, folder) for ticker in TICKERS}
    joined = pd.DataFrame({
        f"{column.lower()}_{ticker}": prices[ticker][column]
        for column in ("Open", "Close", "Change") for ticker in TICKERS})
    changes = [f"change_{ticker}" for ticker in TICKERS]
    joined["mean_change_pct"] = joined[changes].mean(axis=1).round(3)

    reddit = read_reddit(folder)
    days = reddit.groupby("Date")
    joined["reddit_posts"] = days.size()
    joined["reddit_posts_before_open"] = days["minute"].agg(
        lambda minutes: (minutes < MARKET_OPEN).sum())
    top = top_posts(reddit)
    joined["top_post_score"] = top["score"]
    joined["top_post_comments"] = top["comments"]
    joined["top_post_after_close"] = (
        top["minute"] >= MARKET_CLOSE).astype(int)

    news = read_newsletters(folder).reset_index(names="newsletter_row")
    news["words"] = news["summary"].str.split().str.len()
    second = news["Date"].isin(list(SECOND_HALVES))
    extra = news[second].set_index("Date")["words"].rename(SECOND_HALVES)
    news = news[~second].dropna(subset=["Date"]).set_index("Date")
    if not news.index.is_unique:
        raise ValueError("Two newsletter summaries carry the same date")
    joined["newsletter_row"] = news["newsletter_row"]
    joined["newsletter_words"] = news["words"].add(extra, fill_value=0)

    complete = joined.dropna().sort_index()
    whole = [name for name in complete if name.startswith(
        ("reddit_", "top_", "newsletter_"))]
    complete[whole] = complete[whole].astype(int)
    complete.index.name = "Date"
    return complete


def main():
    """Print a short comparison and save the corrected table."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--output", type=Path, default=OUTPUT)
    arguments = parser.parse_args()

    original = original_table()
    print(f"Original table: {len(original)} rows")
    print("  label on the row   real day of its prices")
    for label, real in original["real_date"].items():
        print(f"  {label:%a %Y-%m-%d}     {real:%a %Y-%m-%d}")
    corrected = corrected_table()
    corrected.to_csv(arguments.output, date_format="%Y-%m-%d",
                     lineterminator="\n")
    late = corrected["top_post_after_close"].sum()
    print(f"Corrected table: {len(corrected)} rows, "
          f"{corrected.index[0]:%Y-%m-%d} to {corrected.index[-1]:%Y-%m-%d}")
    print(f"  On {late} of them the top Reddit post was written after the "
          "market closed.")
    print(f"Saved {arguments.output}")


if __name__ == "__main__":
    main()
