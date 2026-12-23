# MarketPulse data pipeline

> **Retired, December 2026.** A class project from DSCI 560 at USC (fall
> 2025, a team of three). This is its final version and it gets no more
> updates.

It lines up three things by day for August 7 to September 5, 2025:

- daily prices of six stocks (AAPL, AMZN, GOOGL, META, NVDA, PLTR), in
  files that cover 126 trading days from March 7 to September 5
- 909 posts from r/wallstreetbets, kept to the top-scoring post of each day
- 31 Morning Brew newsletters, scraped and summarized with an OpenAI model.
  They make 32 summaries, because one issue was cut in two

## Run it

    pip install -r requirements.txt
    python build_table.py
    python -m pytest

`build_table.py` rebuilds the first version's table, shows which real day
each of its prices belongs to, and saves the corrected one as
`corrected_table.csv`. It needs only pandas and the CSV files here.
`newsletter_row` in that table is the row in `morning.csv`, counted from 0.

## What the first version got wrong

**Every price was one day off.** The notebook read each trading day as
midnight in UTC and converted it to New York time. That is 8 PM the evening
before, so all 126 days moved back by one. Three of the 20 finished rows were
labelled Sunday and one was Labor Day, when the market is closed. The
newsletters settle it: the issue of August 7 reports Apple up 5.09% to
$213.25, which the price file has on August 6 and the notebook had on August
5.

| | First version | Now |
| --- | --- | --- |
| Complete rows | 20 | 21 |
| Rows with prices on the right day | 0 | 21 |
| Days covered | August 7 to September 4, by the wrong labels | August 7 to September 5 |
| Prices | All six joined into one piece of text | One number per column |
| Newsletter dates | Handed out by row number, 31 of 32 right | Read from each summary, with one corrected |

**One newsletter is really half of another.** The summary dated September 1 is
the second half of the August 7 issue, as a
[public copy](https://businessonlymatters.blogspot.com/2025/08/extremely-busy.html)
of that issue shows. The market was closed on September 1, so neither table has
that day. The corrected table counts the words of both halves on August 7: 274,
not 150. The date at the start of a summary proves little by itself, because the
model was told which date to write.

The scraping scripts had their own mistakes, now fixed: resuming a run looked
in a new, empty folder; a run that did nothing, or lost some newsletters on the
way, still reported success; the page behind the last "Load More" was never read;
summaries were sorted by the spelling of the month; and dates in file names
such as `September_7_2025` were missed.

## Don't use the table to predict prices

A row holds things that were not known at the same time. The newsletter came
out before the market opened. The day's price change was known at 4 PM. The
top Reddit post was picked with scores collected in September, and on 10 of
the 21 days it was written after the market closed.

## The scraping steps

These made the CSV files. They need an internet connection, Chrome, and, for
the summaries, an OpenAI key in the `OPENAI_API_KEY` environment variable.
Reading scanned PDFs also needs Tesseract.

    pip install -r ocr/requirements.txt
    python ocr/pipeline.py --limit 30
    python ocr/pipeline.py --resume run_20250107_144436

    pip install requests
    REDDIT_USER_AGENT="a name for your script" python "reddit scraper/reddit_scraper.py"

Selenium finds the Chrome driver itself, so none is bundled.

## Not tested

- The scraping, PDF and summary steps against the live sites. They may have
  changed since 2025. Only the parts that need no network are tested, with
  stand-ins for the rest.
- Whether the AI summaries are faithful to the newsletters. The newsletters
  themselves are not in the repository.

The Reddit CSV files hold public post titles and links. The column with the
writers' usernames has been taken out.

## Team

Khang Nguyen was the main engineer. Tanya Charan and Nirali Modi worked on
design and testing, and often committed the team's work. `HISTORY.md` lists
the old commits.
