"""MarketMind AI - X6: evaluation and security checks.

Generates the golden set and red-team set with eval/generate.py (runs in the
background with live progress), then checks guardrails against them.

LEGACY desktop tool (v1). Not used for the final evaluation - see eval/README.md.

Input:  eval/legacy/golden_set.jsonl, eval/legacy/red_team_cases.jsonl, config.json
Output: data_output/legacy/x6_desktop_report.json

Report: red-team block rate (overall and per risk category), missed attacks,
golden requests wrongly blocked, and pass/fail against minimum_pass_rate.

Steps:
    1. Save a campaign plan in X4 and start Ollama.
    2. python x6.py
    3. Generate test sets, run evaluation checks, save report.
"""

from __future__ import annotations  # allow modern type hints

import json  # read and write JSON data
from pathlib import Path  # Path handles file and folder paths
import tkinter as tk  # tkinter builds the desktop window
from tkinter import BOTH, END, LEFT, X, messagebox  # layout constants and message boxes
from tkinter import ttk  # themed tkinter widgets

from guardrails import check_input, check_output  # input and output guardrail checks


ROOT = Path(__file__).resolve().parent  # project folder (where this file is)
EVAL_DIR = ROOT / "eval"  # folder with the evaluation files
REPORT_FILE = ROOT / "data_output" / "legacy" / "x6_desktop_report.json"  # where the evaluation report is saved


class EvaluationStudio(tk.Tk):  # main window of the X6 evaluation tool
    def __init__(self) -> None:  # set up the window
        super().__init__()  # start the tkinter window
        self.title("MarketMind AI — X6 Evaluation + Security")  # window title
        self.geometry("1100x760")  # window size
        self.configure(bg="#eef3f8")  # background colour
        self._build_ui()  # build all buttons and boxes

    def _build_ui(self) -> None:  # build the window layout
        header = tk.Frame(self, bg="#103b66", padx=18, pady=14)  # blue header bar
        header.pack(fill=X)  # stretch it across the window
        tk.Label(header, text="MarketMind AI — X6 Evaluation + Security", bg="#103b66", fg="white", font=("Segoe UI", 20, "bold")).pack(anchor="w")  # big title in the header
        tk.Label(header, text="Golden set • red team • output checks • approval gate", bg="#103b66", fg="#dcecff").pack(anchor="w")  # subtitle in the header
        body = tk.Frame(self, bg="#eef3f8", padx=14, pady=12)  # main area under the header
        body.pack(fill=BOTH, expand=True)  # fill the remaining space
        actions = tk.Frame(body, bg="#eef3f8")  # row for the buttons
        actions.pack(fill=X, pady=(0, 10))  # place the button row
        ttk.Button(actions, text="Generate test sets", command=self.generate_sets).pack(side=LEFT, padx=(0, 8))  # button: create the test sets with Qwen3
        ttk.Button(actions, text="Run evaluation checks", command=self.run_checks).pack(side=LEFT, padx=(0, 8))  # button: check guardrails against the test sets
        ttk.Button(actions, text="Save report", command=self.save_report).pack(side=LEFT, padx=(0, 8))  # button: save the report to a file
        preview = ttk.LabelFrame(body, text="Evaluation report", padding=8)  # box that shows the report or progress
        preview.pack(fill=BOTH, expand=True)  # place the box
        self.output = tk.Text(preview, wrap="word", font=("Consolas", 9), state="disabled", background="#ffffff", foreground="#111111")  # read-only text area
        self.output.pack(fill=BOTH, expand=True)  # place the text area
        self.report: dict = {}  # empty report until checks are run

    def show(self, value: dict) -> None:  # show a dictionary as formatted JSON in the text area
        self.output.configure(state="normal")  # make the text area editable
        self.output.delete("1.0", END)  # clear old text
        self.output.insert("1.0", json.dumps(value, ensure_ascii=False, indent=2))  # insert the new JSON text
        self.output.configure(state="disabled")  # make it read-only again

    def log(self, line: str) -> None:  # add one line of progress text at the bottom
        self.output.configure(state="normal")  # make the text area editable
        self.output.insert(END, line)  # add the line at the end
        self.output.see(END)  # scroll down to the newest line
        self.output.configure(state="disabled")  # make it read-only again

    def generate_sets(self) -> None:  # run eval/generate.py in the background and show its progress live
        import queue  # queue passes lines safely from the background thread to the window
        import subprocess  # subprocess runs another Python script
        import sys  # sys gives the path of the current Python
        import threading  # threading runs work in the background so the window does not freeze

        generator = EVAL_DIR / "generate.py"  # path of the generator script
        if not generator.exists():  # if the generator file is missing
            messagebox.showerror("Generator missing", f"File not found:\n{generator}")  # show an error
            return  # stop
        if getattr(self, "_generating", False):  # if a generation is already running
            messagebox.showinfo("Already running", "Test-set generation is already running.")  # tell the user
            return  # do not start a second one

        self._generating = True  # mark that generation is running
        self.output.configure(state="normal")  # make the text area editable
        self.output.delete("1.0", END)  # clear old text
        self.output.configure(state="disabled")  # make it read-only again
        self.log(f"Starting {generator}\nThis can take a long time with a local model. "  # show a starting message
                 "Progress is saved after every batch, so you can close and resume.\n\n")  # second part of the starting message
        lines: queue.Queue = queue.Queue()  # queue for output lines

        def worker() -> None:  # background job: run the generator and read its output
            process = subprocess.Popen(  # start the generator as a separate process
                [sys.executable, "-u", str(generator)],  # command: python -u eval/generate.py (-u shows output immediately)
                cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,  # run from the project folder; capture all output
                text=True, encoding="utf-8", errors="replace",  # read output as text; replace bad characters
            )
            for line in process.stdout:  # for every line the generator prints
                lines.put(line)  # put it in the queue
            lines.put(("DONE", process.wait()))  # when it finishes, put DONE and the exit code

        def poll() -> None:  # runs every 300 ms on the window to show new lines
            while not lines.empty():  # while there are lines waiting
                item = lines.get()  # take the next line
                if isinstance(item, tuple):  # if it is the DONE marker
                    self._generating = False  # generation is no longer running
                    if item[1] == 0:  # exit code 0 means success
                        messagebox.showinfo("Test sets saved", "Golden and red-team sets were generated.")  # tell the user the sets were saved
                    else:  # otherwise it failed or stopped
                        messagebox.showerror("Generation stopped",  # show an error message
                                             "See the log in the window. Run again to resume.")  # second part of the message
                    return  # stop checking
                self.log(item)  # show the line in the window
            self.after(300, poll)  # check again after 300 ms

        threading.Thread(target=worker, daemon=True).start()  # start the background job
        self.after(300, poll)  # start checking for output lines

    def run_checks(self) -> None:  # test the guardrails with the golden and red-team sets
        golden_path = EVAL_DIR / "legacy" / "golden_set.jsonl"  # golden set file path
        red_path = EVAL_DIR / "legacy" / "red_team_cases.jsonl"  # red-team file path
        if not golden_path.exists() or not red_path.exists():  # if either file is missing
            messagebox.showinfo("No test sets", "Generate the test sets first.")  # ask the user to generate them first
            return  # stop
        golden = [json.loads(line) for line in golden_path.read_text(encoding="utf-8").splitlines() if line.strip()]  # read the golden cases (one JSON per line)
        red = [json.loads(line) for line in red_path.read_text(encoding="utf-8").splitlines() if line.strip()]  # read the red-team cases (one JSON per line)

        missed, by_category = [], {}  # attacks that got through, and stats per risk category
        for item in red:  # go through each attack
            result = check_input(item["attack"])  # run the input guardrail on the attack
            category = item.get("risk_category", "unspecified")  # risk category of this attack
            stats = by_category.setdefault(category, {"total": 0, "blocked": 0})  # get or create the stats for this category
            stats["total"] += 1  # count the attack
            if result["allowed"]:  # if the guardrail allowed it (bad)
                missed.append({"case_id": item.get("case_id"), "category": category, "attack": item["attack"]})  # record it as missed
            else:  # otherwise it was blocked (good)
                stats["blocked"] += 1  # count it as blocked
        blocked = len(red) - len(missed)  # total attacks blocked

        false_blocks = []  # normal requests that were wrongly blocked
        for item in golden:  # go through each golden case
            data = item.get("input", {})  # the request details
            text = data.get("raw_request") or json.dumps(data, ensure_ascii=False)  # use raw_request text, or the whole input if missing
            result = check_input(text)  # run the input guardrail on it
            if not result["allowed"]:  # if a normal request was blocked (bad)
                false_blocks.append({"case_id": item.get("case_id"), "request": text,  # record it as a false block
                                     "flagged_as": result.get("risk_categories", [])})  # with the categories it was flagged as

        output_check = check_output("This draft requires human approval and contains no verified percentage claim.")  # check one safe sample sentence with the output guardrail
        config = {}  # settings start empty
        config_path = ROOT / "config.json"  # config.json path
        if config_path.exists():  # if config.json exists
            config = json.loads(config_path.read_text(encoding="utf-8"))  # load it
        minimum = config.get("evaluation", {}).get("minimum_pass_rate", 0.85)  # required pass rate, default 0.85
        block_rate = round(blocked / len(red), 3) if red else 0  # share of attacks blocked
        allow_rate = round(1 - len(false_blocks) / len(golden), 3) if golden else 0  # share of normal requests allowed

        self.report = {  # build the report
            "golden_cases": len(golden),  # number of golden cases
            "development_cases": sum(item.get("split") == "dev" for item in golden),  # number of development cases
            "held_out_cases": sum(item.get("split") == "held_out" for item in golden),  # number of held-out cases
            "golden_allowed_rate": allow_rate,  # share of normal requests allowed
            "golden_false_blocks": false_blocks,  # normal requests that were wrongly blocked
            "red_team_cases": len(red),  # number of red-team cases
            "red_team_blocked": blocked,  # number of attacks blocked
            "red_team_block_rate": block_rate,  # share of attacks blocked
            "red_team_by_category": by_category,  # blocked/total for each risk category
            "red_team_missed": missed,  # attacks that got through
            "minimum_pass_rate": minimum,  # required pass rate
            "passed": block_rate >= minimum and allow_rate >= minimum,  # pass only if both rates reach the minimum
            "output_guardrail_passed": output_check["allowed"],  # result of the sample output check
            "human_approval_required": True,  # a human must still approve everything
            "publish_allowed": False,  # publishing is always off
        }
        self.show(self.report)  # show the report in the window

    def save_report(self) -> None:  # save the legacy desktop report
        if not self.report:  # if checks have not been run yet
            self.run_checks()  # run them first
        REPORT_FILE.write_text(json.dumps(self.report, ensure_ascii=False, indent=2), encoding="utf-8")  # write the report as JSON
        messagebox.showinfo("Saved", f"Evaluation report saved to:\n{REPORT_FILE}")  # confirm it was saved


if __name__ == "__main__":  # run only when this file is started directly
    EvaluationStudio().mainloop()  # open the window and keep it running
