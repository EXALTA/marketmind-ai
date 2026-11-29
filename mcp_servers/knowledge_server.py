"""MarketMind AI - knowledge server.

Read-only knowledge search and passage retrieval.
"""

from __future__ import annotations  # allow modern type hints

import json  # read and write JSON data
from pathlib import Path  # Path handles file and folder paths

from settings import OUTPUT_DIR  # folder where project output files are stored


KNOWLEDGE_FILE = OUTPUT_DIR / "knowledge_base.json"  # path of the knowledge base file made by X1


def search_knowledge(query: str, limit: int = 5) -> dict:  # search the company knowledge base (read-only)
    if not KNOWLEDGE_FILE.exists():  # if X1 has not created the knowledge base yet
        return {"ok": False, "error": "knowledge_base.json not found", "results": []}  # return an error with no results
    knowledge = json.loads(KNOWLEDGE_FILE.read_text(encoding="utf-8"))  # load the knowledge base JSON file
    profile = knowledge.get("company_profile", {})  # take the company profile section
    haystack = json.dumps(profile, ensure_ascii=False)  # turn the profile into one text string
    return {  # return the search result
        "ok": True,  # the search worked
        "read_only": True,  # this tool never changes data
        "results": [{"source_ref": "company_profile", "text": haystack[:2000], "query": query}][:limit],  # first 2000 characters of the profile, limited to 'limit' results
    }


def get_passage(source_ref: str) -> dict:  # get one passage by its source reference
    return {"ok": True, "read_only": True, "source_ref": source_ref, "text": "Use x3 retrieval output for exact passage lookup."}  # placeholder answer: exact passages come from X3 retrieval
