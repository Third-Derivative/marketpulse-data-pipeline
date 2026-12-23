# Development log

## 2026-12-22: final version

- Added `build_table.py`, which rebuilds the notebook's 20 rows exactly and
  then a corrected table with 21.
- Fixed the one-day shift of all prices in the notebook, stopped it dropping
  the two newest days of Reddit posts, and read newsletter dates from the
  text. Cleared its saved outputs, which showed Reddit usernames.
- Fixed resuming, false success messages, sorting and date reading in the
  newsletter pipeline. A missing key or package now stops it with a message.
- Removed the bundled `chromedriver.exe`. Selenium 4.6 and later gets the
  right one itself.
- The Reddit scraper no longer overwrites the saved data and asks for a
  user agent from the environment.
- Added tests.
- The scraper no longer saves usernames, and they were taken out of the two
  saved Reddit files.

## 2026-12-23: speed checked, nothing changed

- `build_table.py` takes half a second, so it was left alone. The newsletter
  pipeline waits for websites and was not timed.

## What went wrong, and next time

In the class version:

- Every price sat one day off: midnight UTC became 8 PM the evening before in
  New York.
- The two newest days of Reddit posts were dropped without a word.
- The newsletter steps said "success" when they had done nothing.
- Usernames were saved, though nothing used them.

Next time:

- After joining on dates, look up one known day by hand.
- Count rows before and after every join and filter, and print both.
- Let a failed step fail loudly.
- Decide what not to collect before writing the scraper.
