"""MarketMind AI - X5: lead capture and recommendation.

Scores a lead, recommends a next step and prepares an exact approval payload
before the lead is saved.

Input:  data_output/campaign_plan.json
Output: data_output/leads.jsonl

Steps:
    1. python x5.py
    2. Enter lead details, score and recommend.
    3. Prepare the approval payload, then save the approved lead.
"""

from __future__ import annotations  # allow modern type hints

import json  # read and write JSON data
from datetime import datetime  # datetime gives the current date and time
from pathlib import Path  # Path handles file and folder paths
import tkinter as tk  # tkinter builds the desktop window
from tkinter import BOTH, END, LEFT, X, messagebox  # layout constants and message boxes
from tkinter import ttk  # themed tkinter widgets


ROOT = Path(__file__).resolve().parent  # project folder (where this file is)
OUT = ROOT / "data_output"  # output folder
LEADS_FILE = OUT / "leads.jsonl"  # leads file (one JSON lead per line)
PLAN_FILE = OUT / "campaign_plan.json"  # campaign plan file path
OUT.mkdir(exist_ok=True)  # create the output folder if missing


class LeadStudio(tk.Tk):  # main window of the X5 lead tool
    def __init__(self) -> None:  # set up the window
        super().__init__()  # start the tkinter window
        self.title("MarketMind AI — X5 Lead Capture")  # window title
        self.geometry("980x700")  # window size
        self.configure(bg="#eef3f8")  # background colour
        self.vars = {key: tk.StringVar() for key in ["name", "company", "contact", "location", "requirement", "timeline"]}  # one text variable for each lead field
        self.score_var = tk.StringVar(value="Not scored")  # text that shows the lead score
        self._build_ui()  # build all buttons and boxes

    def _build_ui(self) -> None:  # build the window layout
        header = tk.Frame(self, bg="#103b66", padx=18, pady=14)  # blue header bar
        header.pack(fill=X)  # stretch it across the window
        tk.Label(header, text="MarketMind AI — X5 Lead Capture + Recommendation", bg="#103b66", fg="white", font=("Segoe UI", 19, "bold")).pack(anchor="w")  # big title in the header
        tk.Label(header, text="Capture • qualify • recommend • human approval before CRM write", bg="#103b66", fg="#dcecff").pack(anchor="w")  # subtitle in the header
        body = tk.Frame(self, bg="#eef3f8", padx=14, pady=12)  # main area under the header
        body.pack(fill=BOTH, expand=True)  # fill the remaining space
        form = ttk.LabelFrame(body, text="Lead information", padding=10)  # box for the lead form
        form.pack(fill=X, pady=(0, 10))  # place the form
        labels = [("Name", "name"), ("Company", "company"), ("Phone or email", "contact"), ("Location", "location"), ("Requirement", "requirement"), ("Timeline", "timeline")]  # label text and field key for each input
        for row, (label, key) in enumerate(labels):  # go through each field with its position
            ttk.Label(form, text=label).grid(row=row // 2, column=(row % 2) * 2, sticky="w", padx=(0, 8), pady=4)  # label, placed in a 2-column grid
            ttk.Entry(form, textvariable=self.vars[key], width=48).grid(row=row // 2, column=(row % 2) * 2 + 1, sticky="ew", padx=(0, 18), pady=4)  # input box linked to the field variable
        form.columnconfigure(1, weight=1)  # let input column 1 stretch
        form.columnconfigure(3, weight=1)  # let input column 3 stretch
        actions = tk.Frame(body, bg="#eef3f8")  # row for the buttons
        actions.pack(fill=X, pady=(0, 10))  # place the button row
        ttk.Button(actions, text="Score + recommend", command=self.score).pack(side=LEFT, padx=(0, 8))  # button: score the lead and recommend a step
        ttk.Button(actions, text="Prepare approval payload", command=self.prepare).pack(side=LEFT, padx=(0, 8))  # button: show the exact payload for approval
        ttk.Button(actions, text="Save approved lead", command=self.save).pack(side=LEFT, padx=(0, 8))  # button: save the lead after approval
        ttk.Label(actions, textvariable=self.score_var, foreground="#24445f").pack(side=LEFT, padx=8)  # shows the current score
        preview = ttk.LabelFrame(body, text="Recommendation and approval payload", padding=8)  # box that shows results
        preview.pack(fill=BOTH, expand=True)  # place the result box
        self.output = tk.Text(preview, wrap="word", font=("Consolas", 9), state="disabled", background="#ffffff", foreground="#111111")  # read-only text area for results
        self.output.pack(fill=BOTH, expand=True)  # place the text area
        footer = tk.Frame(self, bg="#dce8f3", padx=14, pady=7)  # footer bar
        footer.pack(fill=X)  # place the footer
        tk.Label(footer, text="Run writes only after a human clicks Save approved lead.", bg="#dce8f3", fg="#24445f").pack(anchor="w")  # footer note: nothing is saved without a click

    def show(self, value: dict) -> None:  # show a dictionary as formatted JSON in the result box
        self.output.configure(state="normal")  # make the text box editable
        self.output.delete("1.0", END)  # clear old text
        self.output.insert("1.0", json.dumps(value, ensure_ascii=False, indent=2))  # insert the new JSON text
        self.output.configure(state="disabled")  # make it read-only again

    def lead(self) -> dict:  # read all lead fields from the form
        return {key: value.get().strip() for key, value in self.vars.items()}  # return {field: value} with spaces trimmed

    def score(self) -> None:  # score the lead by how complete it is
        lead = self.lead()  # read the form
        required = ["name", "company", "contact", "requirement", "timeline"]  # fields needed for a good lead
        completeness = sum(bool(lead[key]) for key in required) / len(required)  # fraction of required fields that are filled
        score = round(completeness * 100)  # convert to a score out of 100
        self.score_var.set(f"Qualification score: {score}/100")  # show the score in the window
        recommendation = "Human sales follow-up" if score >= 60 else "Ask for missing information"  # 60 or more: sales follow-up, else ask for more details
        self.show({"lead": lead, "qualification_score": score, "recommendation": recommendation, "human_review_required": True})  # show the result

    def prepare(self) -> None:  # show the exact data that will be saved, waiting for approval
        lead = self.lead()  # read the form
        self.show({"action_type": "write_lead", "exact_payload": lead, "status": "waiting_for_human_approval", "external_side_effect": False})  # show the 'write_lead' action payload

    def save(self) -> None:  # save the lead after the human clicks the button
        lead = self.lead()  # read the form
        if not lead["name"] or not lead["contact"]:  # name and contact are required
            messagebox.showwarning("Missing information", "Name and phone/email are required.")  # warn the user
            return  # stop without saving
        record = {"created_at": datetime.now().astimezone().isoformat(timespec="seconds"), **lead, "human_approved": True}  # add the time and mark it human-approved
        with LEADS_FILE.open("a", encoding="utf-8") as stream:  # open the leads file in append mode
            stream.write(json.dumps(record, ensure_ascii=False) + "\n")  # write the lead as one JSON line
        messagebox.showinfo("Saved", f"Approved lead saved to:\n{LEADS_FILE}")  # confirm that it was saved


if __name__ == "__main__":  # run only when this file is started directly
    LeadStudio().mainloop()  # open the window and keep it running
