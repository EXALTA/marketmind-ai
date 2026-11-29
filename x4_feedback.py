"""MarketMind AI - X4.1: human feedback memory.

Lets a reviewer approve or reject the latest campaign draft. Approved lessons
are reused in future X4 prompts; rejected drafts are kept only for audit.

Input:  data_output/campaign_plan.json
Output: data_output/feedback_records.jsonl, data_output/approved_lessons.jsonl

Steps:
    1. Run X4 and save a plan.
    2. python x4_feedback.py
    3. Load the plan, then approve (saves lesson) or reject (audit only).
"""

from __future__ import annotations  # allow modern type hints

import json  # read and write JSON data
from datetime import datetime  # datetime gives the current date and time
from pathlib import Path  # Path handles file and folder paths
import tkinter as tk  # tkinter builds the desktop window
from tkinter import BOTH, END, LEFT, X, messagebox  # layout constants and message boxes
from tkinter import ttk  # themed tkinter widgets


APP_DIR = Path(__file__).resolve().parent  # project folder (where this file is)
OUTPUT_DIR = APP_DIR / "data_output"  # output folder
PLAN_FILE = OUTPUT_DIR / "campaign_plan.json"  # campaign plan file from X4
FEEDBACK_FILE = OUTPUT_DIR / "feedback_records.jsonl"  # all feedback records (approved and rejected)
APPROVED_LESSONS_FILE = OUTPUT_DIR / "approved_lessons.jsonl"  # only approved lessons, reused in future prompts
OUTPUT_DIR.mkdir(exist_ok=True)  # create the output folder if missing


def read_json(path: Path) -> dict:  # read a JSON file, error if it does not exist
    if not path.exists():  # if the file is missing
        raise FileNotFoundError(f"File not found: {path}")  # stop with a clear error
    return json.loads(path.read_text(encoding="utf-8"))  # load and return the JSON


def append_jsonl(path: Path, record: dict) -> None:  # add one record as a new line in a JSONL file
    with path.open("a", encoding="utf-8") as stream:  # open the file in append mode
        stream.write(json.dumps(record, ensure_ascii=False) + "\n")  # write the record as one JSON line


def extract_draft(plan: dict) -> str:  # get the draft text from the campaign plan
    if plan.get("qwen3_output"):  # if the plan has a Qwen3 output
        return json.dumps(plan["qwen3_output"], ensure_ascii=False, indent=2)  # return the Qwen3 output as formatted JSON
    return json.dumps(plan, ensure_ascii=False, indent=2)  # otherwise return the whole plan


class FeedbackStudio(tk.Tk):  # main window of the X4.1 feedback tool
    def __init__(self) -> None:  # set up the window
        super().__init__()  # start the tkinter window
        self.title("MarketMind AI — X4.1 Human Feedback Memory")  # window title
        self.geometry("1180x820")  # window size
        self.minsize(920, 680)  # smallest allowed window size
        self.configure(bg="#eef3f8")  # background colour
        self.current_plan: dict | None = None  # no plan loaded yet
        self.status_var = tk.StringVar(value="Load the latest campaign plan")  # status text at the bottom
        self.raw_var = tk.StringVar()  # text of the original request
        self.corrected_var = tk.StringVar()  # text of the corrected meaning
        self._build_ui()  # build all buttons and boxes

    def _build_ui(self) -> None:  # build the window layout
        header = tk.Frame(self, bg="#103b66", padx=18, pady=14)  # blue header bar
        header.pack(fill=X)  # stretch it across the window
        tk.Label(header, text="MarketMind AI — X4.1 Human Feedback Memory",  # big title in the header
                 bg="#103b66", fg="white", font=("Segoe UI", 20, "bold")).pack(anchor="w")  # title colours and font
        tk.Label(header, text="Human approval • corrected intent • approved lessons for future Qwen3 prompts",  # subtitle in the header
                 bg="#103b66", fg="#dcecff", font=("Segoe UI", 10)).pack(anchor="w", pady=(3, 0))  # subtitle colours and font

        body = tk.Frame(self, bg="#eef3f8", padx=14, pady=12)  # main area under the header
        body.pack(fill=BOTH, expand=True)  # fill the remaining space
        actions = tk.Frame(body, bg="#eef3f8")  # row for the buttons
        actions.pack(fill=X, pady=(0, 10))  # place the button row
        ttk.Button(actions, text="1. Load latest campaign plan", command=self.load_plan).pack(side=LEFT, padx=(0, 8))  # button: load the latest campaign plan
        ttk.Button(actions, text="2. Approve + save lesson", command=self.approve).pack(side=LEFT, padx=(0, 8))  # button: approve and save the lesson
        ttk.Button(actions, text="Reject + save audit only", command=self.reject).pack(side=LEFT, padx=(0, 8))  # button: reject and keep it only for audit

        form = ttk.LabelFrame(body, text="Feedback input", padding=10)  # box for the feedback inputs
        form.pack(fill=X, pady=(0, 10))  # place the box
        ttk.Label(form, text="Raw user request / fast typing").grid(row=0, column=0, sticky="w", padx=(0, 8), pady=4)  # label for the raw request
        ttk.Entry(form, textvariable=self.raw_var, width=105).grid(row=0, column=1, sticky="ew", pady=4)  # input box for the raw request
        ttk.Label(form, text="Corrected meaning").grid(row=1, column=0, sticky="w", padx=(0, 8), pady=4)  # label for the corrected meaning
        ttk.Entry(form, textvariable=self.corrected_var, width=105).grid(row=1, column=1, sticky="ew", pady=4)  # input box for the corrected meaning
        form.columnconfigure(1, weight=1)  # let the input column stretch

        notes = ttk.LabelFrame(body, text="Human correction / lesson", padding=8)  # box for the lesson text
        notes.pack(fill=X, pady=(0, 10))  # place the box
        self.lesson_text = tk.Text(notes, height=4, wrap="word", font=("Segoe UI", 10),  # multi-line text area for the lesson
                                   background="#ffffff", foreground="#111111")  # white background, dark text
        self.lesson_text.pack(fill=X, expand=True)  # place the text area
        self.lesson_text.insert("1.0", "Example: Keep a professional tone. Do not claim a percentage saving unless the source verifies it.")  # example lesson shown at the start

        preview = ttk.LabelFrame(body, text="Latest draft under review", padding=8)  # box for the draft under review
        preview.pack(fill=BOTH, expand=True)  # place the box
        self.draft_text = tk.Text(preview, wrap="word", font=("Consolas", 9), state="disabled",  # read-only text area for the draft
                                  background="#ffffff", foreground="#111111")  # white background, dark text
        self.draft_text.pack(fill=BOTH, expand=True)  # place the text area

        footer = tk.Frame(self, bg="#dce8f3", padx=14, pady=7)  # footer bar
        footer.pack(fill=X)  # place the footer
        tk.Label(footer, textvariable=self.status_var, bg="#dce8f3", fg="#24445f", anchor="w").pack(fill=X)  # status text in the footer

    def show_draft(self, text: str) -> None:  # show draft text in the read-only text area
        self.draft_text.configure(state="normal")  # make it editable
        self.draft_text.delete("1.0", END)  # clear old text
        self.draft_text.insert("1.0", text)  # insert the new draft
        self.draft_text.configure(state="disabled")  # make it read-only again
        self.draft_text.see("1.0")  # scroll to the top
        self.update_idletasks()  # refresh the window

    def load_plan(self) -> None:  # load the latest campaign plan and show its draft
        try:  # try to load
            self.current_plan = read_json(PLAN_FILE)  # read campaign_plan.json
            self.show_draft(extract_draft(self.current_plan))  # show the draft
            inputs = self.current_plan.get("inputs", {})  # get the campaign inputs
            self.raw_var.set(str(inputs.get("objective", "")))  # fill the raw request box with the objective
            self.corrected_var.set(str(inputs.get("objective", "")))  # fill the corrected meaning box with the objective
            self.status_var.set("Draft loaded; review it and approve, correct, or reject it")  # update the status text
            messagebox.showinfo("Draft loaded", "Review the draft carefully. Nothing will be published.")  # tell the user to review it
        except Exception as exc:  # if anything failed
            self.show_draft(json.dumps({"load_error": type(exc).__name__, "error": str(exc)}, indent=2))  # show the error in the draft area
            self.status_var.set("Draft loading failed")  # update the status text
            messagebox.showerror("Load error", f"{type(exc).__name__}: {exc}")  # show an error message

    def build_record(self, decision: str) -> dict:  # build one feedback record (approved or rejected)
        if self.current_plan is None:  # if no plan is loaded
            raise RuntimeError("Load a campaign plan first.")  # stop with an error
        lesson = self.lesson_text.get("1.0", END).strip()  # read the lesson text
        return {  # return the record
            "schema_version": "x4-feedback-1.0",  # version of this record format
            "recorded_at": datetime.now().astimezone().isoformat(timespec="seconds"),  # time it was saved
            "decision": decision,  # approved or rejected
            "human_approved": decision == "approved",  # True only if approved
            "raw_input": self.raw_var.get().strip(),  # original request
            "corrected_meaning": self.corrected_var.get().strip(),  # corrected meaning
            "lesson": lesson,  # the lesson
            "draft": extract_draft(self.current_plan),  # the draft that was reviewed
            "source_references": self.current_plan.get("source_references", []),  # sources used by the draft
        }

    def approve(self) -> None:  # approve: save to feedback and approved lessons
        try:  # try to save
            record = self.build_record("approved")  # build an approved record
            append_jsonl(FEEDBACK_FILE, record)  # save it in the feedback history
            append_jsonl(APPROVED_LESSONS_FILE, record)  # save it as an approved lesson
            self.status_var.set("Approved lesson saved and will guide future Qwen3 prompts")  # update the status text
            messagebox.showinfo("Approved", "Approved lesson saved. It will be used in the next Qwen3 generation.")  # confirm it was saved
        except Exception as exc:  # if saving failed
            messagebox.showerror("Save error", f"{type(exc).__name__}: {exc}")  # show the error

    def reject(self) -> None:  # reject: save only to the feedback history
        try:  # try to save
            record = self.build_record("rejected")  # build a rejected record
            append_jsonl(FEEDBACK_FILE, record)  # save it in the feedback history only
            self.status_var.set("Rejected draft saved for audit only; it will not guide Qwen3")  # update the status text
            messagebox.showinfo("Rejected", "Rejected draft saved for audit only. It will not be used as a learning lesson.")  # confirm it was saved for audit
        except Exception as exc:  # if saving failed
            messagebox.showerror("Save error", f"{type(exc).__name__}: {exc}")  # show the error


if __name__ == "__main__":  # run only when this file is started directly
    FeedbackStudio().mainloop()  # open the window and keep it running
