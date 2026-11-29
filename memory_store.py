"""MarketMind AI - approved lesson memory.

Appends records to JSONL files and loads only human-approved lessons for reuse
in future prompts.
"""

from __future__ import annotations  # allow modern type hints

import json  # read and write JSON data
from pathlib import Path  # Path handles file and folder paths


def append_jsonl(path: Path, record: dict) -> None:  # add one record as a new line in a JSONL file
    path.parent.mkdir(exist_ok=True)  # create the folder if it does not exist
    with path.open("a", encoding="utf-8") as stream:  # open the file in append mode
        stream.write(json.dumps(record, ensure_ascii=False) + "\n")  # write the record as one JSON line


def load_approved_lessons(path: Path, limit: int = 10) -> list[dict]:  # load only human-approved lessons (latest 'limit' lessons)
    if not path.exists():  # if the lessons file does not exist
        return []  # there are no lessons yet
    result = []  # list to collect approved lessons
    for line in path.read_text(encoding="utf-8").splitlines():  # go through every line of the file
        try:  # try to read the line as JSON
            record = json.loads(line)  # convert the line to a dictionary
        except json.JSONDecodeError:  # if the line is broken JSON
            continue  # skip it
        if record.get("human_approved") is True:  # keep the lesson only if a human approved it
            result.append(record)  # add it to the result list
    return result[-limit:]  # return only the last 'limit' approved lessons


def lesson_matches(lesson: dict, query: str) -> bool:  # check whether a lesson is related to the current query
    haystack = json.dumps(lesson, ensure_ascii=False).lower()  # turn the lesson into lowercase text
    return any(token in haystack for token in query.lower().split() if len(token) > 3)  # True if any query word longer than 3 letters appears in the lesson
