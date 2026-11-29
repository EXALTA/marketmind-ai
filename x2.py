"""MarketMind AI - X2: grounded content baseline.

Builds channel-specific draft posts from the X1 knowledge base using fixed
templates. Used as the non-LLM baseline for comparison. Nothing is published.

Input:  data_output/knowledge_base.json
Output: data_output/content_drafts.json

Steps:
    1. Run X1 first.
    2. python x2.py
    3. Generate and save drafts.
"""

from __future__ import annotations  # allow modern type hints

import json  # read and write JSON data
import subprocess  # subprocess opens another Python program (X3)
import sys  # sys gives the path of the current Python
from datetime import datetime  # datetime gives the current date and time
from pathlib import Path  # Path handles file and folder paths
import tkinter as tk  # tkinter builds the desktop window
from tkinter import END, BOTH, LEFT, X, filedialog, messagebox  # tkinter layout constants, file dialog and message boxes
from tkinter import ttk  # themed tkinter widgets


APP_DIR = Path(__file__).resolve().parent  # project folder (where this file is)
OUTPUT_DIR = APP_DIR / "data_output"  # folder for output files
KNOWLEDGE_FILE = OUTPUT_DIR / "knowledge_base.json"  # knowledge base made by X1
DRAFTS_FILE = OUTPUT_DIR / "content_drafts.json"  # file where drafts are saved
OUTPUT_DIR.mkdir(exist_ok=True)  # create the output folder if missing


def load_knowledge(path: Path = KNOWLEDGE_FILE) -> dict:  # load the knowledge base JSON file
    if not path.exists():  # if the file does not exist
        raise FileNotFoundError(  # raise a clear error
            f"knowledge_base.json not found at:\n{path}\n\n"  # error message part 1
            "Choose the correct file or run x1.py first."  # error message part 2
        )
    return json.loads(path.read_text(encoding="utf-8"))  # load and return the JSON


def value(profile: dict, key: str, fallback: str) -> str:  # read one profile field, or use a fallback text if empty
    text = str(profile.get(key, "")).strip()  # get the value as trimmed text
    return text or fallback  # return the value, or the fallback if empty


def build_drafts(knowledge: dict, campaign_goal: str, call_to_action: str) -> dict:  # build four channel drafts from the knowledge base using templates
    profile = knowledge.get("company_profile", {})  # company details from X1
    company = value(profile, "company_name", "Our company")  # company name
    brand = value(profile, "brand_name", value(profile, "products", "Our product"))  # brand name (or product name)
    products = value(profile, "products", brand)  # products
    audience = value(profile, "target_customer", "customers looking for a reliable solution")  # target audience
    problem = value(profile, "customer_problem", "a common customer problem")  # customer problem
    usp = value(profile, "usp", "quality, reliability and professional support")  # unique selling point
    tone = value(profile, "tone", "professional and trustworthy")  # writing tone
    location = value(profile, "location", "your area")  # location or market
    restrictions = value(profile, "restrictions", "Verify all claims before publishing.")  # claims to avoid
    goal = campaign_goal.strip() or "Create awareness and invite a product consultation."  # campaign goal from the form, or a default
    cta = call_to_action.strip() or value(  # call to action from the form, or the offer from the profile
        profile,  # profile to read from
        "offer_price",  # field used as call to action
        "Contact us for a suitable recommendation.",  # default call to action
    )

    common = {  # shared campaign details
        "company": company,  # company
        "brand": brand,  # brand
        "product": products,  # product
        "audience": audience,  # audience
        "problem": problem,  # customer problem
        "usp": usp,  # unique selling point
        "tone": tone,  # tone
        "location": location,  # location
        "campaign_goal": goal,  # campaign goal
        "call_to_action": cta,  # call to action
        "safety_note": restrictions,  # safety note
    }

    drafts = {  # drafts for each channel
        "instagram": {  # Instagram draft
            "format": "caption",  # a caption
            "text": (  # caption text
                f"Looking for a dependable solution for {problem.lower()}?\n\n"  # opening question about the problem
                f"Meet {brand} by {company}. {products}.\n"  # introduce the brand
                f"Why consider it: {usp}.\n\n"  # main reason to consider it
                f"Designed for {audience.lower()} in {location}.\n"  # who it is for
                f"{cta}\n\n"  # call to action
                f"# {brand.replace(' ', '')} #Innovation #ReliableSolutions"  # hashtags
            ).replace("# ", "#"),  # remove the space after # so hashtags work
            "visual_brief": (  # image idea for the designer
                f"Create a clean product-focused advertising image for {brand}; "  # image brief part 1
                f"show the product in a realistic {location} setting, with no unsupported claims."  # image brief part 2
            ),
        },
        "facebook": {  # Facebook draft
            "format": "post",  # a post
            "text": (  # post text
                f"{brand} — a practical choice for {audience}.\n\n"  # brand and audience
                f"Customer need: {problem}.\n"  # customer need
                f"Our approach: {usp}.\n\n"  # our approach
                f"Campaign objective: {goal}\n"  # campaign objective
                f"{cta}\n\n"  # call to action
                f"Please contact {company} for verified product details and suitability."  # closing line
            ),
            "visual_brief": (  # image idea for the designer
                f"Create a professional Facebook product graphic for {brand}, using brand-safe "  # image brief part 1
                f"colours and a clear consultation call-to-action."  # image brief part 2
            ),
        },
        "whatsapp": {  # WhatsApp draft
            "format": "short_message",  # a short message
            "text": (  # message text
                f"Hello, this is {company}.\n\n"  # greeting
                f"Product: {brand}\n"  # product
                f"Suitable for: {audience}\n"  # who it is for
                f"Main benefit: {usp}\n\n"  # main benefit
                f"{cta}\n"  # call to action
                f"Reply CONSULTATION to know more."  # reply keyword
            ),
            "visual_brief": "Use a simple product image with one verified benefit and one CTA.",  # image idea
        },
        "email": {  # Email draft
            "format": "subject_and_body",  # subject and body
            "subject": f"A practical solution from {company}: {brand}",  # email subject line
            "text": (  # email body
                f"Dear Customer,\n\n"  # greeting
                f"If you are evaluating options for {problem.lower()}, {brand} may be worth reviewing.\n\n"  # opening line
                f"Product information: {products}\n"  # product information
                f"Key differentiator: {usp}\n"  # key difference
                f"Intended audience: {audience}\n\n"  # intended audience
                f"{cta}\n\n"  # call to action
                f"Regards,\n{company}"  # sign-off
            ),
            "visual_brief": "Optional email banner using only approved product information.",  # optional banner idea
        },
    }

    source_refs = [  # list of profile fields used (for grounding)
        "company_profile.company_name",  # company name field
        "company_profile.brand_name",  # brand name field
        "company_profile.products",  # products field
        "company_profile.target_customer",  # target customer field
        "company_profile.customer_problem",  # customer problem field
        "company_profile.usp",  # USP field
        "company_profile.restrictions",  # restrictions field
    ]

    return {  # return the full draft record
        "schema_version": "x2-dry-run-1.0",  # version of this file format
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),  # time the drafts were made
        "mode": "dry_run",  # dry-run mode
        "published": False,  # nothing is published
        "source_knowledge_file": str(KNOWLEDGE_FILE),  # which knowledge file was used
        "campaign": common,  # shared campaign details
        "grounding": {  # where the content came from
            "source_references": source_refs,  # fields used
            "retrieval_method": "direct structured profile lookup",  # how the data was found
            "human_review_required": True,  # a human must review it
        },
        "drafts": drafts,  # the four drafts
    }


class ContentStudio(tk.Tk):  # main window of the X2 tool
    def __init__(self) -> None:  # set up the window
        super().__init__()  # start the tkinter window
        self.title("MarketMind AI — X2 Content Studio Dry Run")  # window title
        self.geometry("1120x760")  # window size
        self.minsize(900, 620)  # smallest allowed window size
        self.configure(bg="#eef3f8")  # background colour
        self.current_output: dict | None = None  # no drafts yet
        self.loaded_knowledge: dict | None = None  # no knowledge loaded yet
        self.loaded_knowledge_path: Path | None = None  # no knowledge file chosen yet

        self.goal_var = tk.StringVar(value="Create awareness and invite a product consultation.")  # campaign goal text box value
        self.cta_var = tk.StringVar(value="Contact us for a suitable model recommendation.")  # call to action text box value
        self.status_var = tk.StringVar(value="Ready — first run x1.py and save knowledge_base.json")  # status text at the bottom
        self.output_text = tk.Text(self, wrap="word", font=("Consolas", 9), state="disabled")  # read-only text area for drafts
        self.output_text.configure(  # set text area colours
            background="#ffffff",  # white background
            foreground="#111111",  # dark text
        )

        self._build_style()  # set up styles
        self._build_ui()  # build the window layout

    def _build_style(self) -> None:  # define fonts and colours for widgets
        style = ttk.Style(self)  # style object for themed widgets
        try:  # try to use the 'clam' theme
            style.theme_use("clam")  # apply the theme
        except tk.TclError:  # if the theme is not available
            pass  # keep the default theme
        style.configure("Title.TLabel", font=("Segoe UI", 20, "bold"), foreground="#103b66")  # style for the big title
        style.configure("Sub.TLabel", font=("Segoe UI", 10), foreground="#45627c")  # style for subtitles
        style.configure("Primary.TButton", font=("Segoe UI", 10, "bold"), padding=(12, 7))  # style for main buttons

    def _build_ui(self) -> None:  # build the window layout
        header = tk.Frame(self, bg="#103b66", padx=18, pady=14)  # blue header bar
        header.pack(fill=X)  # stretch it across the window
        tk.Label(header, text="MarketMind AI — X2 Content Studio", bg="#103b66", fg="white",  # big title in the header
                 font=("Segoe UI", 20, "bold")).pack(anchor="w")  # title font
        tk.Label(header, text="Knowledge base → grounded channel drafts → human review",  # subtitle in the header
                 bg="#103b66", fg="#dcecff", font=("Segoe UI", 10)).pack(anchor="w", pady=(3, 0))  # subtitle colours and font

        body = tk.Frame(self, bg="#eef3f8", padx=14, pady=12)  # main area under the header
        body.pack(fill=BOTH, expand=True)  # fill the remaining space

        action_bar = tk.Frame(body, bg="#dce8f3", height=62)  # bar for the main buttons
        action_bar.pack(side="top", fill=X, pady=(0, 10))  # place it at the top
        action_bar.pack_propagate(False)  # keep the bar's fixed height
        tk.Button(  # button 1
            action_bar, text="1. Load file + Generate drafts", command=self.load_knowledge_file,  # load a knowledge file and generate drafts
            font=("Segoe UI", 10, "bold"), bg="#1f6aa5", fg="white",  # font and colours
            activebackground="#174e7b", activeforeground="white", padx=12, pady=8,  # colours when clicked, and padding
        ).pack(side=LEFT, padx=(8, 8), pady=10)  # place the button
        tk.Button(  # button 2
            action_bar, text="2. Generate drafts", command=self.generate,  # generate drafts
            font=("Segoe UI", 10, "bold"), bg="#287a4b", fg="white",  # font and colours
            activebackground="#1d5a37", activeforeground="white", padx=12, pady=8,  # colours when clicked, and padding
        ).pack(side=LEFT, padx=(0, 8), pady=10)  # place the button
        tk.Button(  # button 3
            action_bar, text="3. Save content drafts", command=self.save,  # save the drafts
            font=("Segoe UI", 10, "bold"), bg="#5b3f8c", fg="white",  # font and colours
            activebackground="#422c68", activeforeground="white", padx=12, pady=8,  # colours when clicked, and padding
        ).pack(side=LEFT, padx=(0, 8), pady=10)  # place the button
        tk.Button(  # button 4
            action_bar, text="4. Next: X3 RAG Retrieval", command=self.open_next,  # open the next module, X3
            font=("Segoe UI", 10, "bold"), bg="#8a5a12", fg="white",  # font and colours
            activebackground="#68430d", activeforeground="white", padx=12, pady=8,  # colours when clicked, and padding
        ).pack(side=LEFT, padx=(0, 8), pady=10)  # place the button
        tk.Button(  # extra button
            action_bar, text="Choose file + generate", command=self.choose_and_generate,  # choose a file and generate
            font=("Segoe UI", 10), padx=10, pady=8,  # font and padding
        ).pack(side=LEFT, padx=(0, 8), pady=10)  # place the button

        controls = ttk.LabelFrame(body, text="1. Campaign brief", padding=10)  # box for the campaign brief
        controls.pack(fill=X, pady=(0, 10))  # place the box
        ttk.Label(controls, text="Campaign goal").grid(row=0, column=0, sticky="w", padx=(0, 8), pady=4)  # label for campaign goal
        ttk.Entry(controls, textvariable=self.goal_var, width=90).grid(row=0, column=1, sticky="ew", pady=4)  # input box for campaign goal
        ttk.Label(controls, text="Call to action").grid(row=1, column=0, sticky="w", padx=(0, 8), pady=4)  # label for call to action
        ttk.Entry(controls, textvariable=self.cta_var, width=90).grid(row=1, column=1, sticky="ew", pady=4)  # input box for call to action
        controls.columnconfigure(1, weight=1)  # let the input column stretch

        preview = ttk.LabelFrame(body, text="2. Generated drafts and grounding record", padding=8)  # box for the generated drafts
        preview.pack(fill=BOTH, expand=True)  # place the box
        self.output_text.pack(in_=preview, fill=BOTH, expand=True)  # place the text area inside it

        footer = tk.Frame(self, bg="#dce8f3", padx=14, pady=7)  # footer bar
        footer.pack(fill=X)  # place the footer
        tk.Label(footer, textvariable=self.status_var, bg="#dce8f3", fg="#24445f", anchor="w").pack(fill=X)  # status text in the footer

    def show(self, data: dict) -> None:  # show a dictionary as formatted JSON in the text area
        self.output_text.configure(state="normal")  # make it editable
        self.output_text.delete("1.0", END)  # clear old text
        self.output_text.insert("1.0", json.dumps(data, ensure_ascii=False, indent=2))  # insert the new JSON
        self.output_text.configure(state="disabled")  # make it read-only again

    def generate(self) -> None:  # generate the four drafts and auto-save them
        self.status_var.set("Generate button clicked — preparing drafts...")  # update the status
        self.update_idletasks()  # refresh the window now
        try:  # try to generate
            if self.loaded_knowledge is not None:  # if a knowledge file was already loaded
                knowledge = self.loaded_knowledge  # use it
                knowledge_path = self.loaded_knowledge_path or KNOWLEDGE_FILE  # remember its path
            else:  # otherwise use the default file
                knowledge_path = KNOWLEDGE_FILE  # default knowledge file path
                if not knowledge_path.exists():  # if it does not exist
                    self.status_var.set("First click 'Load knowledge file'")  # ask the user to load a file
                    messagebox.showinfo(  # show a message
                        "Load knowledge first",  # message title
                        "Please click '1. Load knowledge file' and select knowledge_base.json first.",  # message text
                    )
                    return  # stop
                knowledge = load_knowledge(knowledge_path)  # load the default knowledge file
            self.current_output = build_drafts(knowledge, self.goal_var.get(), self.cta_var.get())  # build the drafts from the form values
            self.show(self.current_output)  # show the drafts
            DRAFTS_FILE.write_text(  # save the drafts to content_drafts.json
                json.dumps(self.current_output, ensure_ascii=False, indent=2),  # drafts as formatted JSON
                encoding="utf-8",  # file encoding
            )
            self.status_var.set(  # update the status
                f"Generated 4 drafts from {knowledge_path.name}; auto-saved content_drafts.json"  # status message
            )
            self.update_idletasks()  # refresh the window now
            messagebox.showinfo(  # show a success message
                "Draft generation complete",  # message title
                "Four drafts were generated and saved:\n\n"  # message part 1
                "Instagram • Facebook • WhatsApp • Email\n\n"  # message part 2
                f"File: {DRAFTS_FILE}",  # file path
            )
        except Exception as exc:  # if anything failed
            self.show({  # show the error details
                "generation_complete": False,  # generation did not finish
                "error_type": type(exc).__name__,  # error type
                "error": str(exc),  # error message
                "next_step": "Check the selected JSON file and try again",  # what to do next
            })
            messagebox.showerror("Generation error", str(exc))  # show an error message
            self.status_var.set("Generation failed")  # update the status

    def load_knowledge_file(self) -> None:  # button 1: choose a knowledge file, load it and generate
        selected = filedialog.askopenfilename(  # open a file chooser
            title="Choose knowledge_base.json",  # dialog title
            initialdir=str(OUTPUT_DIR),  # start in the output folder
            filetypes=[("Knowledge base", "knowledge_base.json"), ("JSON", "*.json")],  # allowed file types
        )
        if not selected:  # if the user cancelled
            self.status_var.set("No knowledge file selected")  # update the status
            return  # stop
        try:  # try to load
            self.loaded_knowledge_path = Path(selected)  # remember the chosen path
            self.loaded_knowledge = load_knowledge(self.loaded_knowledge_path)  # load the file
            profile = self.loaded_knowledge.get("company_profile", {})  # company details
            self.show({  # show what was loaded
                "knowledge_loaded": True,  # loaded successfully
                "file": str(self.loaded_knowledge_path),  # file path
                "company_profile": profile,  # company details
                "source_words": self.loaded_knowledge.get("extraction", {}).get("word_count", 0),  # number of source words
                "next_step": "Drafts will be generated automatically",  # what happens next
            })
            self.status_var.set(f"Knowledge loaded: {self.loaded_knowledge_path.name}")  # update the status
            self.generate()  # generate the drafts
        except (OSError, ValueError, json.JSONDecodeError) as exc:  # if loading failed
            self.loaded_knowledge = None  # forget the loaded data
            self.loaded_knowledge_path = None  # forget the path
            messagebox.showerror("Load error", str(exc))  # show the error
            self.status_var.set("Could not load knowledge file")  # update the status

    def choose_and_generate(self) -> None:  # choose a knowledge file and generate drafts
        selected = filedialog.askopenfilename(  # open a file chooser
            title="Choose knowledge_base.json",  # dialog title
            initialdir=str(OUTPUT_DIR),  # start in the output folder
            filetypes=[("Knowledge base", "knowledge_base.json"), ("JSON", "*.json")],  # allowed file types
        )
        if not selected:  # if the user cancelled
            self.status_var.set("No knowledge file selected")  # update the status
            return  # stop
        try:  # try to load
            knowledge_path = Path(selected)  # chosen path
            self.loaded_knowledge_path = knowledge_path  # remember it
            self.loaded_knowledge = load_knowledge(knowledge_path)  # load the file
            self.generate()  # generate the drafts
        except (OSError, ValueError, json.JSONDecodeError) as exc:  # if loading failed
            messagebox.showerror("Load error", str(exc))  # show the error
            self.status_var.set("Could not load knowledge file")  # update the status

    def save(self) -> None:  # button 3: save the drafts
        if self.current_output is None:  # if no drafts yet
            self.generate()  # generate them first
        if self.current_output is None:  # if generation still failed
            return  # stop
        DRAFTS_FILE.write_text(json.dumps(self.current_output, ensure_ascii=False, indent=2), encoding="utf-8")  # save the drafts to content_drafts.json
        self.status_var.set(f"Saved dry-run drafts: {DRAFTS_FILE}")  # update the status
        messagebox.showinfo("Saved", f"Drafts saved to:\n{DRAFTS_FILE}")  # confirm it was saved

    def open_next(self) -> None:  # button 4: save drafts and open X3
        if self.current_output is None:  # if no drafts yet
            self.generate()  # generate them first
        if self.current_output is None:  # if generation still failed
            return  # stop
        try:  # try to save and open X3
            DRAFTS_FILE.write_text(  # save the drafts
                json.dumps(self.current_output, ensure_ascii=False, indent=2),  # drafts as formatted JSON
                encoding="utf-8",  # file encoding
            )
            next_file = APP_DIR / "x3.py"  # path of x3.py
            if not next_file.exists():  # if x3.py is missing
                raise FileNotFoundError(f"Next module not found: {next_file}")  # raise an error
            subprocess.Popen([sys.executable, str(next_file)], cwd=str(APP_DIR))  # start X3 as a new program
            self.status_var.set("Drafts saved — X3 RAG Retrieval opened")  # update the status
        except (OSError, subprocess.SubprocessError) as exc:  # if anything failed
            messagebox.showerror("Next module error", str(exc))  # show the error
            self.status_var.set("Could not open X3")  # update the status

    def open_file(self) -> None:  # open a file chooser at the knowledge file (not used by any button)
        if KNOWLEDGE_FILE.exists():  # if the knowledge file exists
            filedialog.askopenfilename(initialdir=str(OUTPUT_DIR), initialfile=KNOWLEDGE_FILE.name)  # open the chooser there
        else:  # otherwise
            messagebox.showinfo("Not found", "Run x1.py first and save the knowledge base.")  # tell the user to run X1 first


if __name__ == "__main__":  # run only when this file is started directly
    ContentStudio().mainloop()  # open the window and keep it running
