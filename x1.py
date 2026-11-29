"""MarketMind AI - X1: company and product ingestion.

Collects company/product text (typed or imported from data_input) and saves a
local knowledge base. No external service is contacted.

Output: data_output/knowledge_base.json

Steps:
    1. python x1.py
    2. Import an input file or type the product words.
    3. Extract and save the knowledge base.
"""

from __future__ import annotations  # allow modern type hints

import csv  # csv reads CSV files
import json  # read and write JSON data
import re  # re is the regular-expression (pattern) library
import subprocess  # subprocess opens another Python program (X2)
import sys  # sys gives the path of the current Python
import threading  # threading allows background work
from collections import Counter  # Counter counts how often each word appears
from datetime import datetime  # datetime gives the current date and time
from pathlib import Path  # Path handles file and folder paths
from tkinter import END, BOTH, LEFT, RIGHT, TOP, X, Y, filedialog, messagebox  # tkinter layout constants, file dialog and message boxes
import tkinter as tk  # tkinter builds the desktop window
from tkinter import ttk  # themed tkinter widgets


APP_DIR = Path(__file__).resolve().parent  # project folder (where this file is)
INPUT_DIR = APP_DIR / "data_input"  # folder with input files
OUTPUT_DIR = APP_DIR / "data_output"  # folder for output files
KNOWLEDGE_FILE = OUTPUT_DIR / "knowledge_base.json"  # knowledge base file that X1 creates

INPUT_DIR.mkdir(exist_ok=True)  # create the input folder if missing
OUTPUT_DIR.mkdir(exist_ok=True)  # create the output folder if missing


STOP_WORDS = {  # common words ignored when finding keywords
    "about", "after", "again", "also", "been", "before", "being", "between",  # stop words (part 1)
    "could", "from", "have", "into", "more", "most", "other", "over", "same",  # stop words (part 2)
    "should", "some", "such", "than", "that", "their", "there", "these", "they",  # stop words (part 3)
    "this", "those", "through", "under", "very", "what", "when", "where", "which",  # stop words (part 4)
    "while", "with", "would", "your", "will", "were", "then", "them", "only",  # stop words (part 5)
    "company", "product", "business", "customer", "customers", "and", "the", "for",  # generic business words also ignored
    "you", "are", "our", "has", "was", "not", "but", "can", "all", "any", "its",  # short common words
    "is", "to", "of", "in", "a", "an", "on", "or", "as", "at", "by", "it",  # very short common words
}


def read_input_file(path: Path) -> str:  # read an input file and return its text
    suffix = path.suffix.lower()  # file extension in lowercase, e.g. .txt

    if suffix in {".txt", ".md", ".markdown", ".log"}:  # plain text and markdown files
        return path.read_text(encoding="utf-8", errors="replace")  # read the text directly

    if suffix == ".json":  # JSON files
        data = json.loads(path.read_text(encoding="utf-8", errors="replace"))  # load the JSON
        return json.dumps(data, ensure_ascii=False, indent=2)  # return it as formatted text

    if suffix == ".csv":  # CSV files
        rows = []  # list to collect rows
        with path.open("r", encoding="utf-8", errors="replace", newline="") as handle:  # open the CSV file
            for row in csv.reader(handle):  # read each row
                rows.append(" | ".join(row))  # join the columns with ' | '
        return "\n".join(rows)  # return all rows, one per line

    raise ValueError("Please use a .txt, .md, .json or .csv file in this dry-run version.")  # any other file type is not supported


def extract_words(text: str, limit: int = 30) -> list[dict[str, int | str]]:  # find the most common useful words in the text
    words = re.findall(r"[A-Za-z][A-Za-z0-9'-]{2,}", text.lower())  # find all words of 3+ characters, in lowercase
    useful = [word for word in words if word not in STOP_WORDS and not word.isdigit()]  # remove stop words and pure numbers
    counts = Counter(useful)  # count each word
    return [{"word": word, "count": count} for word, count in counts.most_common(limit)]  # return the top words with their counts


def build_record(values: dict[str, str], raw_text: str) -> dict:  # build the knowledge base record to save
    now = datetime.now().astimezone().isoformat(timespec="seconds")  # current date-time
    return {  # return the record
        "schema_version": "x1-dry-run-1.0",  # version of this file format
        "saved_at": now,  # time it was saved
        "project": "MarketMind AI",  # project name
        "mode": "dry_run",  # dry-run mode: nothing is published
        "company_profile": values,  # company details from the form
        "source_text": raw_text.strip(),  # the pasted or imported text
        "extraction": {  # simple text statistics
            "character_count": len(raw_text),  # number of characters
            "word_count": len(re.findall(r"\S+", raw_text)),  # number of words
            "keywords": extract_words(raw_text),  # top keywords
        },
    }


class MarketMindX1(tk.Tk):  # main window of the X1 tool
    def __init__(self) -> None:  # set up the window
        super().__init__()  # start the tkinter window
        self.title("MarketMind AI — X1 Dry Run")  # window title
        self.geometry("1120x760")  # window size
        self.minsize(900, 620)  # smallest allowed window size
        self.configure(bg="#eef3f8")  # background colour

        self.fields: dict[str, tk.StringVar] = {}  # form fields will be stored here
        self.raw_text = tk.Text(self, height=12, wrap="word", font=("Segoe UI", 10))  # text box for the input words
        self.preview_text = tk.Text(self, height=16, wrap="word", font=("Consolas", 9))  # text box for the preview
        self.status_var = tk.StringVar(value="Ready — dry-run mode only")  # status text at the bottom
        self.progress = ttk.Progressbar(self, mode="indeterminate", length=140)  # moving progress bar

        self._build_style()  # set up styles
        self._build_header()  # build the header
        self._build_body()  # build the main area
        self._build_footer()  # build the footer

    def _build_style(self) -> None:  # define fonts and colours for widgets
        style = ttk.Style(self)  # style object for themed widgets
        try:  # try to use the 'clam' theme
            style.theme_use("clam")  # apply the theme
        except tk.TclError:  # if the theme is not available
            pass  # keep the default theme
        style.configure("Title.TLabel", font=("Segoe UI", 20, "bold"), foreground="#103b66")  # style for the big title
        style.configure("Sub.TLabel", font=("Segoe UI", 10), foreground="#45627c")  # style for subtitles
        style.configure("Section.TLabelframe", padding=10)  # style for section boxes
        style.configure("Section.TLabelframe.Label", font=("Segoe UI", 11, "bold"))  # style for section titles
        style.configure("Primary.TButton", font=("Segoe UI", 10, "bold"), padding=(12, 7))  # style for main buttons

    def _build_header(self) -> None:  # build the blue header bar
        header = tk.Frame(self, bg="#103b66", padx=18, pady=14)  # header frame
        header.pack(fill=X)  # stretch it across the window
        ttk.Label(header, text="MarketMind AI — X1", style="Title.TLabel").pack(anchor="w")  # title text
        tk.Label(  # subtitle label
            header,  # inside the header
            text="Front GUI • data input • basic text extraction • local JSON knowledge base",  # subtitle text
            bg="#103b66",  # background colour
            fg="#dcecff",  # text colour
            font=("Segoe UI", 10),  # font
        ).pack(anchor="w", pady=(3, 0))  # place it on the left

    def _build_body(self) -> None:  # build the main area with buttons, form and text boxes
        body = tk.Frame(self, bg="#eef3f8", padx=14, pady=12)  # main frame
        body.pack(fill=BOTH, expand=True)  # fill the remaining space

        action_bar = tk.Frame(body, bg="#dce8f3", height=64)  # bar for the main buttons
        action_bar.pack(side="top", fill=X, pady=(0, 10))  # place it at the top
        action_bar.pack_propagate(False)  # keep the bar's fixed height
        tk.Button(  # button 1
            action_bar, text="1. Extract & preview", command=self.extract_preview,  # extract and preview the input
            font=("Segoe UI", 10, "bold"), bg="#1f6aa5", fg="white",  # font and colours
            activebackground="#174e7b", activeforeground="white", padx=12, pady=8,  # colours when clicked, and padding
        ).pack(side=LEFT, padx=(8, 8), pady=10)  # place the button
        tk.Button(  # button 2
            action_bar, text="2. Save knowledge base", command=self.save_record,  # save the knowledge base
            font=("Segoe UI", 10, "bold"), bg="#287a4b", fg="white",  # font and colours
            activebackground="#1d5a37", activeforeground="white", padx=12, pady=8,  # colours when clicked, and padding
        ).pack(side=LEFT, padx=(0, 8), pady=10)  # place the button
        tk.Button(  # button 3
            action_bar, text="3. Next: X2 Content Studio", command=self.open_next,  # open the next module, X2
            font=("Segoe UI", 10, "bold"), bg="#8a5a12", fg="white",  # font and colours
            activebackground="#68430d", activeforeground="white", padx=12, pady=8,  # colours when clicked, and padding
        ).pack(side=LEFT, padx=(0, 8), pady=10)  # place the button
        tk.Button(  # Clear button
            action_bar, text="Clear", command=self.clear_all,  # clear all fields
            font=("Segoe UI", 10), padx=12, pady=8,  # font and padding
        ).pack(side=LEFT, padx=(0, 8), pady=10)  # place the button

        left = tk.Frame(body, bg="#eef3f8")  # left column
        left.pack(side=LEFT, fill=Y, padx=(0, 10))  # place it on the left
        right = tk.Frame(body, bg="#eef3f8")  # right column
        right.pack(side=LEFT, fill=BOTH, expand=True)  # place it and let it stretch

        profile = ttk.LabelFrame(left, text="1. Company & product data", style="Section.TLabelframe")  # box for the company form
        profile.pack(fill=Y, expand=False)  # place the box

        field_specs = [  # form fields: (key, label)
            ("company_name", "Company name"),  # company name
            ("brand_name", "Brand / product name"),  # brand or product name
            ("products", "Products / services"),  # products or services
            ("target_customer", "Target customer"),  # target customer
            ("customer_problem", "Customer problem"),  # customer problem
            ("usp", "Unique selling point"),  # unique selling point
            ("offer_price", "Offer / price"),  # offer or price
            ("location", "Location / market"),  # location or market
            ("tone", "Content tone"),  # content tone
            ("restrictions", "Words / claims to avoid"),  # words or claims to avoid
        ]

        for key, label in field_specs:  # create one row for each field
            row = tk.Frame(profile, bg="#f6f9fc")  # row frame
            row.pack(fill=X, pady=3)  # place the row
            tk.Label(row, text=label, width=21, anchor="w", bg="#f6f9fc", fg="#23384d").pack(side=LEFT)  # field label
            var = tk.StringVar()  # variable that holds the typed text
            self.fields[key] = var  # remember it by key
            ttk.Entry(row, textvariable=var, width=32).pack(side=LEFT, fill=X, expand=True)  # input box linked to the variable

        ttk.Separator(profile).pack(fill=X, pady=9)  # line separator
        ttk.Label(profile, text="Tip: start with one product only for the first dry run.", style="Sub.TLabel", wraplength=360).pack(anchor="w")  # tip text

        source = ttk.LabelFrame(right, text="2. Data input words / notes", style="Section.TLabelframe")  # box for the input text
        source.pack(fill=BOTH, expand=True)  # place the box
        ttk.Label(  # help label
            source,  # inside the input box
            text="Paste company/product information here, or import a local .txt/.md/.json/.csv file.",  # help text
            style="Sub.TLabel",  # subtitle style
        ).pack(anchor="w", pady=(0, 5))  # place the label
        self.raw_text.pack(in_=source, fill=BOTH, expand=True)  # place the input text box

        buttons = tk.Frame(source, bg="#f6f9fc")  # row for import buttons
        buttons.pack(fill=X, pady=(8, 0))  # place the row
        ttk.Button(buttons, text="Import input file", command=self.import_file).pack(side=LEFT, padx=(0, 7))  # button: import a file
        ttk.Button(buttons, text="Use sample words", command=self.insert_sample).pack(side=LEFT)  # button: insert sample text

        preview = ttk.LabelFrame(right, text="3. Extraction preview", style="Section.TLabelframe")  # box for the preview
        preview.pack(fill=BOTH, expand=True, pady=(10, 0))  # place the box
        self.preview_text.pack(in_=preview, fill=BOTH, expand=True)  # place the preview text box
        self.preview_text.configure(state="disabled", background="#fbfdff")  # make the preview read-only

    def _build_footer(self) -> None:  # build the footer bar
        footer = tk.Frame(self, bg="#dce8f3", padx=14, pady=7)  # footer frame
        footer.pack(fill=X)  # place it at the bottom
        tk.Label(footer, textvariable=self.status_var, bg="#dce8f3", fg="#24445f", anchor="w").pack(side=LEFT, fill=X, expand=True)  # status text
        self.progress.pack(in_=footer, side=RIGHT)  # progress bar on the right

    def set_status(self, message: str) -> None:  # change the status text
        self.status_var.set(message)  # set the new message
        self.update_idletasks()  # refresh the window now

    def import_file(self) -> None:  # let the user choose a file and load its text
        path_string = filedialog.askopenfilename(  # open a file chooser
            title="Choose dry-run input file",  # dialog title
            initialdir=str(INPUT_DIR),  # start in the data_input folder
            filetypes=[  # allowed file types
                ("Text/Markdown", "*.txt *.md *.markdown *.log"),  # text and markdown files
                ("JSON", "*.json"),  # JSON files
                ("CSV", "*.csv"),  # CSV files
                ("All supported", "*.txt *.md *.markdown *.log *.json *.csv"),  # all supported types together
            ],
        )
        if not path_string:  # if the user cancelled
            return  # do nothing
        try:  # try to read the file
            content = read_input_file(Path(path_string))  # read the file text
            self.raw_text.delete("1.0", END)  # clear the input box
            self.raw_text.insert("1.0", content)  # put the file text in it
            self.set_status(f"Imported: {Path(path_string).name}")  # show the file name in the status
        except Exception as exc:  # if reading failed
            messagebox.showerror("Import error", str(exc))  # show the error
            self.set_status("Import failed")  # update the status

    def insert_sample(self) -> None:  # fill the input box with sample product text
        sample = (  # sample text
            "MOSETA Solar AC\n"  # product name
            "Energy-efficient air conditioner for homes, offices and institutions.\n"  # description
            "Key benefits: low electricity consumption, reliable cooling, green technology.\n"  # key benefits
            "Customer problem: high electricity bill and unreliable cooling.\n"  # customer problem
            "Call to action: request a product consultation.\n"  # call to action
            "Avoid unsupported medical, financial or guaranteed-saving claims."  # claims to avoid
        )
        self.raw_text.delete("1.0", END)  # clear the input box
        self.raw_text.insert("1.0", sample)  # insert the sample
        self.set_status("Sample input inserted")  # update the status

    def collect_values(self) -> dict[str, str]:  # read all form fields
        return {key: value.get().strip() for key, value in self.fields.items()}  # return {field: value} with spaces trimmed

    def current_record(self) -> dict:  # build a record from the current form and text
        return build_record(self.collect_values(), self.raw_text.get("1.0", END))  # use build_record with the form values and text

    def show_preview(self, record: dict) -> None:  # show a short preview of the record
        preview = {  # preview data
            "mode": record["mode"],  # mode
            "company_profile": record["company_profile"],  # company details
            "extraction_summary": record["extraction"],  # word count and keywords
            "next_module": "x2.py — content generation dry run",  # which module comes next
        }
        self.preview_text.configure(state="normal")  # make the preview editable
        self.preview_text.delete("1.0", END)  # clear old text
        self.preview_text.insert("1.0", json.dumps(preview, ensure_ascii=False, indent=2))  # insert the preview as JSON
        self.preview_text.configure(state="disabled")  # make it read-only again

    def extract_preview(self) -> None:  # button 1: extract and show the preview
        record = self.current_record()  # build the record
        if not record["source_text"] and not any(record["company_profile"].values()):  # if there is no text and no form data
            messagebox.showwarning("No input", "Please enter company data or paste/import input words first.")  # warn the user
            return  # stop
        self.show_preview(record)  # show the preview
        summary = record["extraction"]  # extraction statistics
        self.set_status(f"Extracted {summary['word_count']} words and {len(summary['keywords'])} keywords")  # show word and keyword counts

    def save_record(self) -> None:  # button 2: save the knowledge base
        record = self.current_record()  # build the record
        if not record["source_text"] and not any(record["company_profile"].values()):  # if there is no text and no form data
            messagebox.showwarning("No input", "Please enter company data or paste/import input words first.")  # warn the user
            return  # stop
        try:  # try to save
            KNOWLEDGE_FILE.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")  # write knowledge_base.json
            self.show_preview(record)  # show the preview
            self.set_status(f"Saved local knowledge base: {KNOWLEDGE_FILE}")  # update the status
            messagebox.showinfo("Saved", f"Dry-run data saved to:\n{KNOWLEDGE_FILE}")  # confirm it was saved
        except OSError as exc:  # if saving failed
            messagebox.showerror("Save error", str(exc))  # show the error
            self.set_status("Save failed")  # update the status

    def open_next(self) -> None:  # button 3: save and open X2
        record = self.current_record()  # build the record
        if not record["source_text"] and not any(record["company_profile"].values()):  # if there is no text and no form data
            messagebox.showwarning("No input", "Please enter company data or paste/import input words first.")  # warn the user
            return  # stop
        try:  # try to save and open X2
            KNOWLEDGE_FILE.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")  # write knowledge_base.json
            next_file = APP_DIR / "x2.py"  # path of x2.py
            if not next_file.exists():  # if x2.py is missing
                raise FileNotFoundError(f"Next module not found: {next_file}")  # raise an error
            subprocess.Popen([sys.executable, str(next_file)], cwd=str(APP_DIR))  # start X2 as a new program
            self.set_status("Knowledge saved — X2 Content Studio opened")  # update the status
        except (OSError, subprocess.SubprocessError) as exc:  # if anything failed
            messagebox.showerror("Next module error", str(exc))  # show the error
            self.set_status("Could not open X2")  # update the status

    def clear_all(self) -> None:  # clear everything
        for value in self.fields.values():  # go through all form fields
            value.set("")  # empty each field
        self.raw_text.delete("1.0", END)  # empty the input box
        self.preview_text.configure(state="normal")  # make the preview editable
        self.preview_text.delete("1.0", END)  # empty the preview
        self.preview_text.configure(state="disabled")  # make it read-only again
        self.set_status("Cleared — ready for a new dry run")  # update the status


if __name__ == "__main__":  # run only when this file is started directly
    app = MarketMindX1()  # create the window
    app.mainloop()  # keep the window running
