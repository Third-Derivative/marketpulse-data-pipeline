"""Tests for the parts of the newsletter pipeline that need no browser,
no network and no OpenAI key. The scraping steps are replaced by stand-ins."""

import json
import sys
import types
from datetime import datetime
from pathlib import Path

import pytest

import pipeline
import text_parse


@pytest.mark.parametrize("name", [
    "001_Big story Sep 7 2025.txt", "September_7_2025_Big story.txt",
    "On September 7th, 2025, Morning Brew reported"])
def test_dates_are_found_in_names_and_text(name):
    assert text_parse.find_date(name) == datetime(2025, 9, 7)


def test_missing_or_impossible_dates():
    assert text_parse.find_date("001_Untitled.txt") is None
    assert text_parse.find_date("Feb 31 2025") is None


@pytest.mark.parametrize("day, text", [
    (1, "1st"), (2, "2nd"), (3, "3rd"), (4, "4th"), (11, "11th"),
    (13, "13th"), (21, "21st"), (22, "22nd"), (31, "31st")])
def test_long_date(day, text):
    assert text_parse.long_date(datetime(2025, 8, day)) == (
        f"August {text}, 2025")


def test_missing_key_stops_before_anything_runs(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    run = pipeline.MorningBrewPipeline(str(tmp_path))
    with pytest.raises(SystemExit, match="OPENAI_API_KEY"):
        run.run_pipeline()
    assert run.state["steps_completed"] == []


def test_summaries_are_sorted_by_day(tmp_path, monkeypatch):
    processor = text_parse.NewsletterProcessor.__new__(
        text_parse.NewsletterProcessor)
    processor.output_dir = tmp_path
    monkeypatch.setattr(text_parse.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(processor, "process_document",
                        lambda text, doc_id, filename: text)
    days = ["August 9, 2025", "September 1, 2025", "August 28, 2025",
            "September 12th, 2025", "Aug 29, 2025"]
    results = processor.process_batch(
        [{"id": str(n), "text": f"On {day}, Morning Brew reported"}
         for n, day in enumerate(days)])
    assert [result["date_string"] for result in results] == [
        "2025-09-12", "2025-09-01", "2025-08-29", "2025-08-28", "2025-08-09"]


def test_resume_uses_the_earlier_run(tmp_path, monkeypatch):
    articles = [{"url": "u", "title": "t", "date": "September 7, 2025"}]

    def save_urls(found, output_dir):
        path = Path(output_dir) / "urls_latest.json"
        path.write_text(json.dumps({"articles": found}))

    monkeypatch.setitem(sys.modules, "url_scraper", types.SimpleNamespace(
        scrape_morning_brew_urls=lambda **options: articles,
        save_urls=save_urls))
    first = pipeline.MorningBrewPipeline(str(tmp_path))
    assert first.run_pipeline(["scrape"])["complete"]

    second = pipeline.MorningBrewPipeline(str(tmp_path),
                                          resume=first.run_dir.name)
    assert second.urls_dir == first.urls_dir
    assert second.run_pipeline(["scrape"])["results"] == {"urls": 1}


def test_a_run_that_stops_early_is_not_called_complete(tmp_path,
                                                       monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", [
        "pipeline.py", "--steps", "ocr", "--output-dir", str(tmp_path)])
    with pytest.raises(SystemExit) as stop:
        pipeline.main()
    assert stop.value.code == 1
    assert "Something is missing" in capsys.readouterr().out


def test_a_resumed_run_sends_only_what_failed(tmp_path, monkeypatch):
    """One summary fails, so the run isn't complete and can be repeated."""
    sent = []
    failing = {"b"}

    class Processor(text_parse.NewsletterProcessor):
        def __init__(self):
            pass

        def process_document(self, text, doc_id, filename):
            sent.append(doc_id)
            return None if doc_id in failing else f"On Aug 9, 2025, {text}"

    monkeypatch.setattr(pipeline, "require_api_key", lambda: "none")
    monkeypatch.setattr(pipeline, "NewsletterProcessor", Processor)
    monkeypatch.setattr(text_parse.time, "sleep", lambda seconds: None)
    first = pipeline.MorningBrewPipeline(str(tmp_path))
    for name in "abc":
        (first.text_dir / f"{name}.txt").write_text(name, encoding="utf-8")
    first.state["texts"] = ["a", "b", "c"]
    assert not first.run_pipeline(["parse"])["complete"]

    failing.clear()
    second = pipeline.MorningBrewPipeline(str(tmp_path),
                                          resume=first.run_dir.name)
    answer = second.run_pipeline(["parse"])
    assert answer["complete"] and answer["results"] == {"processed": 3}
    assert sorted(sent[:3]) == ["a", "b", "c"] and sent[3:] == ["b"]
    combined = second.processed_dir / "training_data_combined.txt"
    assert combined.read_text(encoding="utf-8").count("On Aug 9") == 3
