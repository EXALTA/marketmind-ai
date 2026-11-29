"""MarketMind AI - records server.

Lists leads and adds a lead to local records.
"""

from __future__ import annotations  # allow modern type hints

import json  # read and write JSON data
from datetime import datetime  # datetime gives the current date and time
from pathlib import Path  # Path handles file and folder paths

from settings import OUTPUT_DIR  # folder where project output files are stored


LEADS_FILE = OUTPUT_DIR / "leads.jsonl"  # path of the leads file (one JSON lead per line)


def list_leads(limit: int = 50) -> dict:  # return the most recent saved leads (read-only)
    if not LEADS_FILE.exists():  # if no leads have been saved yet
        return {"ok": True, "read_only": True, "leads": []}  # return an empty list
    rows = []  # list to collect the leads
    for line in LEADS_FILE.read_text(encoding="utf-8").splitlines()[-limit:]:  # go through the last 'limit' lines of the file
        try:  # try to read the line as JSON
            rows.append(json.loads(line))  # add the lead to the list
        except json.JSONDecodeError:  # if the line is broken JSON
            continue  # skip it and continue
    return {"ok": True, "read_only": True, "leads": rows}  # return all leads that were read


def add_lead(lead: dict, *, approved: bool = False) -> dict:  # save a new lead, but only if a human approved it
    if not approved:  # if not approved
        return {"ok": False, "read_only": False, "error": "Human approval required before writing a lead."}  # refuse to write the lead
    record = {"created_at": datetime.now().astimezone().isoformat(timespec="seconds"), **lead}  # add the current date-time to the lead data
    with LEADS_FILE.open("a", encoding="utf-8") as stream:  # open the leads file in append mode
        stream.write(json.dumps(record, ensure_ascii=False) + "\n")  # write the lead as one JSON line
    return {"ok": True, "read_only": False, "lead": record}  # return the saved lead
