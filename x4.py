"""MarketMind AI - X4: campaign planner with local Qwen3.

Uses the knowledge base, X3 retrieval evidence and approved lessons to build a
campaign plan, either as a baseline or with the local Ollama Qwen3 model.
Nothing is published or sent.

Input:  data_output/knowledge_base.json, retrieval_test_results.json,
        approved_lessons.jsonl
Output: data_output/campaign_plan.json

Steps:
    1. Run X1 and X3 first; start Ollama (ollama serve).
    2. python x4.py
    3. Load X1 + X3 data, generate with Qwen3 (or baseline), save the plan.
"""

from __future__ import annotations  # allow modern type hints

import json  # read and write JSON data
import threading  # threading runs Qwen3 in the background so the window does not freeze
from datetime import datetime  # datetime gives the current date and time
from pathlib import Path  # Path handles file and folder paths
import tkinter as tk  # tkinter builds the desktop window
from tkinter import BOTH, END, LEFT, X, messagebox  # tkinter layout constants and message boxes
from tkinter import ttk  # themed tkinter widgets
from urllib.error import HTTPError, URLError  # errors raised when an HTTP request fails
from urllib.request import Request, urlopen  # build and send HTTP requests to Ollama

from settings import load_config  # function that loads config.json settings


APP_DIR = Path(__file__).resolve().parent  # project folder (where this file is)
OUTPUT_DIR = APP_DIR / "data_output"  # folder for output files
KNOWLEDGE_FILE = OUTPUT_DIR / "knowledge_base.json"  # knowledge base made by X1
RETRIEVAL_FILE = OUTPUT_DIR / "retrieval_test_results.json"  # search test made by X3 (used as evidence)
PLAN_FILE = OUTPUT_DIR / "campaign_plan.json"  # campaign plan file this module saves
APPROVED_LESSONS_FILE = OUTPUT_DIR / "approved_lessons.jsonl"  # approved lessons from X4.1
_LLM_CONFIG = load_config()["llm"]  # LLM settings from config.json
OLLAMA_URL = _LLM_CONFIG.get("ollama_url", "http://localhost:11434/api/chat")  # Ollama chat address
OLLAMA_MODEL = _LLM_CONFIG.get("ollama_model", "qwen3:4b")  # Ollama model name
OLLAMA_TIMEOUT = int(_LLM_CONFIG.get("timeout_seconds", 300))  # how long to wait for Qwen3 (seconds)
OUTPUT_DIR.mkdir(exist_ok=True)  # create the output folder if missing


def read_json(path: Path) -> dict:  # read a JSON file, error if it does not exist
    if not path.exists():  # if the file is missing
        raise FileNotFoundError(f"File not found: {path}")  # stop with a clear error
    return json.loads(path.read_text(encoding="utf-8"))  # load and return the JSON


def profile_value(profile: dict, key: str, fallback: str = "Not provided") -> str:  # read one profile field, or use a fallback if empty
    value = profile.get(key, fallback)  # get the value
    if value is None:  # if it is None
        return fallback  # use the fallback
    return str(value).strip() or fallback  # return trimmed text, or the fallback if empty


def load_approved_lessons(limit: int = 5) -> list[dict]:  # load the latest human-approved lessons
    if not APPROVED_LESSONS_FILE.exists():  # if the lessons file does not exist
        return []  # no lessons yet
    lessons: list[dict] = []  # list of lessons
    for line in APPROVED_LESSONS_FILE.read_text(encoding="utf-8").splitlines():  # go through every line
        if not line.strip():  # if the line is blank
            continue  # skip it
        try:  # try to read the line as JSON
            item = json.loads(line)  # convert it to a dictionary
        except json.JSONDecodeError:  # if the line is broken JSON
            continue  # skip it
        if item.get("human_approved") is True:  # keep only approved lessons
            lessons.append(item)  # add it to the list
    return lessons[-limit:]  # return the last 'limit' lessons


def build_campaign_plan(  # build the baseline campaign plan (no LLM)
    knowledge: dict,  # knowledge base from X1
    retrieval: dict | None,  # search results from X3 (or None)
    objective: str,  # campaign objective
    audience: str,  # target audience
    offer: str,  # offer or call to action
    channels: str,  # channels as comma-separated text
    tone: str,  # writing tone
    budget: str,  # budget
) -> dict:  # the function returns a dictionary
    profile = knowledge.get("company_profile", knowledge.get("profile", {}))  # company details from X1
    if not isinstance(profile, dict):  # if it is not a dictionary
        profile = {}  # use an empty one
    company = profile_value(profile, "company_name", "Company")  # company name
    brand = profile_value(profile, "brand_name", company)  # brand name (or company name)
    products = profile_value(profile, "products")  # products
    usp = profile_value(profile, "usp")  # unique selling point
    location = profile_value(profile, "location")  # location
    restrictions = profile_value(profile, "restrictions")  # claims to avoid

    channel_list = [item.strip() for item in channels.split(",") if item.strip()]  # turn 'Instagram, Email' into a list
    if not channel_list:  # if no channels were given
        channel_list = ["Instagram", "Facebook", "WhatsApp", "Email"]  # use all four channels

    evidence = []  # list of source evidence
    if retrieval and isinstance(retrieval.get("results"), list):  # if X3 results exist
        for item in retrieval["results"][:5]:  # take the top 5 results
            if isinstance(item, dict):  # if the result is a dictionary
                evidence.append({  # add it as evidence
                    "chunk_id": item.get("chunk_id", "unknown"),  # chunk id
                    "source_ref": item.get("source_ref", "knowledge_base.json"),  # where it came from
                    "source_date": item.get("source_date", "not provided"),  # date of the source
                    "score": item.get("score", 0),  # search score
                    "evidence_text": item.get("text", ""),  # the evidence text
                })
    if not evidence:  # if there is no X3 evidence
        evidence.append({  # use the company profile as evidence
            "chunk_id": "profile",  # chunk id
            "source_ref": "knowledge_base.json",  # source file
            "source_date": "not provided",  # no date
            "score": None,  # no score
            "evidence_text": f"Products: {products}; USP: {usp}; location: {location}",  # short profile summary
        })

    channel_plan = []  # plan for each channel
    for channel in channel_list:  # for each channel
        lower = channel.lower()  # lowercase name for comparison
        if "whatsapp" in lower:  # WhatsApp
            role = "High-intent conversation and lead qualification"  # its role
            format_name = "Short offer message with one reply CTA"  # content format
            cta = "Reply CONSULTATION"  # call to action
        elif "email" in lower:  # Email
            role = "Trust-building and follow-up"  # its role
            format_name = "Problem, evidence, offer, and reply CTA"  # content format
            cta = "Book a consultation"  # call to action
        elif "facebook" in lower:  # Facebook
            role = "Reach and social proof"  # its role
            format_name = "Educational post or customer problem carousel"  # content format
            cta = "Send a message"  # call to action
        else:  # any other channel, e.g. Instagram
            role = "Awareness and visual education"  # its role
            format_name = "Short reel or carousel with one benefit"  # content format
            cta = "Learn more"  # call to action
        channel_plan.append({  # add this channel's plan
            "channel": channel,  # channel name
            "role": role,  # role
            "recommended_format": format_name,  # format
            "primary_cta": cta,  # call to action
        })

    return {  # return the full campaign plan
        "schema_version": "x4-campaign-plan-1.0",  # version of the plan format
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),  # time it was created
        "human_approval_required": True,  # a human must approve it
        "publish_allowed": False,  # publishing is not allowed
        "inputs": {  # the form inputs
            "objective": objective,  # objective
            "audience": audience,  # audience
            "offer": offer,  # offer
            "channels": channel_list,  # channels
            "tone": tone,  # tone
            "budget": budget,  # budget
        },
        "company_context": {  # company details
            "company_name": company,  # company name
            "brand_name": brand,  # brand name
            "products": products,  # products
            "target_customer": profile_value(profile, "target_customer"),  # target customer
            "customer_problem": profile_value(profile, "customer_problem"),  # customer problem
            "unique_selling_point": usp,  # unique selling point
            "location": location,  # location
            "restrictions": restrictions,  # claims to avoid
        },
        "specialist_agents": {  # what each specialist agent does
            "strategy_agent": {  # strategy agent
                "job": "Choose the campaign angle and audience message",  # its job
                "campaign_angle": f"Show how {brand} addresses {profile_value(profile, 'customer_problem', 'the customer problem')} with a clear, evidence-based benefit.",  # campaign angle
                "message_promise": f"A practical next step for {audience} interested in {products}.",  # main promise of the message
            },
            "content_agent": {  # content agent
                "job": "Convert the strategy into channel-ready content briefs",  # its job
                "opening_hook": f"Is {profile_value(profile, 'customer_problem', 'this problem')} increasing your cost or effort?",  # opening question (hook)
                "proof_point": usp,  # proof point
                "tone": tone,  # tone
                "content_rule": "One message, one proof point, one CTA per asset.",  # content rule
            },
            "lead_agent": {  # lead agent
                "job": "Capture and qualify interested prospects",  # its job
                "lead_fields": ["name", "company", "phone_or_email", "location", "requirement", "timeline"],  # lead details to collect
                "qualification_questions": [  # questions to qualify a lead
                    "What problem are you trying to solve?",  # question 1
                    "What product or capacity do you need?",  # question 2
                    "When do you want a discussion or quotation?",  # question 3
                ],
                "handoff": "Human sales review before any quotation or commitment.",  # a human handles quotations
            },
            "measurement_agent": {  # measurement agent
                "job": "Measure campaign quality before scaling",  # its job
                "metrics": ["reach", "engagement rate", "qualified leads", "cost per qualified lead", "response time", "conversion rate"],  # metrics to track
                "review_rule": "Review results after a small test; do not scale automatically.",  # review rule
            },
        },
        "channel_plan": channel_plan,  # per-channel plan
        "source_references": evidence,  # source evidence
        "safety_and_approval": {  # safety rules
            "no_auto_publish": True,  # never publish automatically
            "no_auto_messaging": True,  # never message automatically
            "claims_must_be_verified": True,  # claims must be checked
            "human_review_before_release": True,  # a human reviews before release
        },
    }


def ask_local_qwen(plan: dict) -> dict | str:  # send the plan to local Qwen3 and get channel drafts back
    evidence = plan.get("source_references", [])[:5]  # top 5 evidence items
    approved_lessons = load_approved_lessons()  # approved lessons; the next lines build the prompt text with rules, context and evidence
    prompt = f"""
You are the local content specialist for MarketMind AI.
Create a practical campaign draft using ONLY the verified context and evidence below.
Do not invent certifications, prices, performance claims, customers, or guarantees.
If information is missing, write 'needs human confirmation'.
Return valid JSON only with these keys:
campaign_summary, audience_message, channel_drafts, lead_capture_script, human_review_notes.
channel_drafts must be an array. Make one short draft for each requested channel.
Each channel draft must contain channel, draft, call_to_action, and claims_to_verify.
Treat the approved lessons below as style and safety guidance, not as factual evidence.
Use facts only from the current campaign context and source evidence.

CAMPAIGN CONTEXT:
{json.dumps({
    "inputs": plan.get("inputs", {}),
    "company_context": plan.get("company_context", {}),
    "channel_plan": plan.get("channel_plan", []),
    "evidence": evidence,
    "approved_human_lessons": approved_lessons,
}, ensure_ascii=False, indent=2)}
""".strip()

    payload = {  # data sent to Ollama
        "model": OLLAMA_MODEL,  # model name
        "messages": [  # chat messages
            {"role": "system", "content": "You are a careful marketing assistant. Output JSON only."},  # system message: careful assistant, JSON only
            {"role": "user", "content": prompt},  # user message: the prompt
        ],
        "stream": False,  # get the full reply at once
        "format": "json",  # ask Ollama to return JSON
        "options": {"temperature": 0.2},  # low temperature for stable answers
    }
    request = Request(  # build the POST request
        OLLAMA_URL,  # Ollama address
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),  # body as JSON bytes
        headers={"Content-Type": "application/json"},  # body type is JSON
        method="POST",  # POST method
    )
    try:  # try to call Ollama
        with urlopen(request, timeout=OLLAMA_TIMEOUT) as response:  # send and wait up to OLLAMA_TIMEOUT seconds
            result = json.loads(response.read().decode("utf-8"))  # read the JSON reply
    except HTTPError as exc:  # if Ollama returned an HTTP error
        detail = exc.read().decode("utf-8", errors="replace")  # read the error details
        raise RuntimeError(f"Ollama HTTP {exc.code}: {detail[:500]}") from exc  # raise a readable error
    except URLError as exc:  # if Ollama could not be reached
        raise RuntimeError("Ollama is not reachable. Open Ollama and check that qwen3:4b is installed.") from exc  # raise a helpful error

    content = result.get("message", {}).get("content", "").strip()  # take the reply text
    if not content:  # if the reply is empty
        raise RuntimeError("Ollama returned an empty response.")  # raise an error
    try:  # try to read the reply as JSON
        return json.loads(content)  # return it as a dictionary
    except json.JSONDecodeError:  # if it is not valid JSON
        return content  # return the plain text instead


class CampaignPlanner(tk.Tk):  # main window of the X4 tool
    def __init__(self) -> None:  # set up the window
        super().__init__()  # start the tkinter window
        self.title("MarketMind AI — X4 Campaign Planner")  # window title
        self.geometry("1180x800")  # window size
        self.minsize(920, 650)  # smallest allowed window size
        self.configure(bg="#eef3f8")  # background colour
        self.knowledge: dict | None = None  # no knowledge loaded yet
        self.retrieval: dict | None = None  # no X3 results loaded yet
        self.plan: dict | None = None  # no plan yet
        self._save_when_ready = False  # True when Save was clicked before Qwen3 finished
        self.status_var = tk.StringVar(value="Load X1/X3 files, then generate a campaign plan")  # status text at the bottom
        self.objective_var = tk.StringVar(value="Generate qualified B2B leads")  # default objective
        self.audience_var = tk.StringVar(value="B2B decision-makers and procurement teams in India")  # default audience
        self.offer_var = tk.StringVar(value="Book a product consultation")  # default offer
        self.channels_var = tk.StringVar(value="Instagram, Facebook, WhatsApp, Email")  # default channels
        self.tone_var = tk.StringVar(value="Professional, clear, trustworthy")  # default tone
        self.budget_var = tk.StringVar(value="Small test budget")  # default budget
        self._build_ui()  # build the window layout

    def _build_ui(self) -> None:  # build the window layout
        header = tk.Frame(self, bg="#103b66", padx=18, pady=14)  # blue header bar
        header.pack(fill=X)  # stretch it across the window
        tk.Label(header, text="MarketMind AI — X4 Campaign Planner", bg="#103b66", fg="white",  # big title in the header
                 font=("Segoe UI", 20, "bold")).pack(anchor="w")  # title font
        tk.Label(header, text="Strategy • content • leads • measurement • human approval gate",  # subtitle in the header
                 bg="#103b66", fg="#dcecff", font=("Segoe UI", 10)).pack(anchor="w", pady=(3, 0))  # subtitle colours and font

        body = tk.Frame(self, bg="#eef3f8", padx=14, pady=12)  # main area under the header
        body.pack(fill=BOTH, expand=True)  # fill the remaining space
        inputs = ttk.LabelFrame(body, text="1. Campaign inputs", padding=10)  # box for the campaign inputs
        inputs.pack(fill=X, pady=(0, 10))  # place the box
        fields = [  # input labels and their variables
            ("Objective", self.objective_var),  # objective
            ("Audience", self.audience_var),  # audience
            ("Offer / CTA", self.offer_var),  # offer
            ("Channels (comma separated)", self.channels_var),  # channels
            ("Tone", self.tone_var),  # tone
            ("Budget", self.budget_var),  # budget
        ]
        for row, (label, variable) in enumerate(fields):  # create each label and input box
            ttk.Label(inputs, text=label).grid(row=row // 2, column=(row % 2) * 2, sticky="w", padx=(0, 8), pady=4)  # label, in a 2-column grid
            ttk.Entry(inputs, textvariable=variable, width=55).grid(row=row // 2, column=(row % 2) * 2 + 1, sticky="ew", padx=(0, 18), pady=4)  # input box linked to its variable
        inputs.columnconfigure(1, weight=1)  # let input column 1 stretch
        inputs.columnconfigure(3, weight=1)  # let input column 3 stretch

        actions = tk.Frame(body, bg="#eef3f8")  # row for the buttons
        actions.pack(fill=X, pady=(0, 10))  # place the row
        ttk.Button(actions, text="1. Load X1 + X3 data", command=self.load_data).pack(side=LEFT, padx=(0, 8))  # button: load X1 and X3 data
        self.qwen_button = ttk.Button(actions, text="2. Generate with Qwen3", command=self.generate_with_qwen)  # button: generate with Qwen3
        self.qwen_button.pack(side=LEFT, padx=(0, 8))  # place it
        ttk.Button(actions, text="Generate baseline", command=self.generate_baseline).pack(side=LEFT, padx=(0, 8))  # button: generate the baseline plan without the LLM
        ttk.Button(actions, text="3. Save campaign_plan.json", command=self.save_plan).pack(side=LEFT, padx=(0, 8))  # button: save campaign_plan.json

        preview = ttk.LabelFrame(body, text="2. Inspectable plan output", padding=8)  # box for the plan output
        preview.pack(fill=BOTH, expand=True)  # place the box
        self.output_text = tk.Text(preview, wrap="word", font=("Consolas", 9), state="disabled",  # read-only text area for the plan
                                   background="#ffffff", foreground="#111111", insertbackground="#111111")  # white background, dark text
        self.output_text.pack(fill=BOTH, expand=True)  # place the text area

        footer = tk.Frame(self, bg="#dce8f3", padx=14, pady=7)  # footer bar
        footer.pack(fill=X)  # place the footer
        tk.Label(footer, textvariable=self.status_var, bg="#dce8f3", fg="#24445f", anchor="w").pack(fill=X)  # status text in the footer

    def show(self, text: str) -> None:  # show text in the output area
        self.output_text.configure(state="normal")  # make it editable
        self.output_text.delete("1.0", END)  # clear old text
        self.output_text.insert("1.0", text)  # insert the new text
        self.output_text.configure(state="disabled")  # make it read-only again
        self.output_text.see("1.0")  # scroll to the top
        self.update_idletasks()  # refresh the window

    def load_data(self) -> None:  # button 1: load the X1 knowledge base and X3 search test
        self.status_var.set("Loading knowledge_base.json and retrieval_test_results.json...")  # update the status
        self.update_idletasks()  # refresh the window now
        try:  # try to load
            self.knowledge = read_json(KNOWLEDGE_FILE)  # load knowledge_base.json
            self.retrieval = read_json(RETRIEVAL_FILE) if RETRIEVAL_FILE.exists() else None  # load the X3 results if they exist
            profile = self.knowledge.get("company_profile", self.knowledge.get("profile", {}))  # company details
            company = profile.get("company_name", profile.get("brand_name", "Company")) if isinstance(profile, dict) else "Company"  # company name for the summary
            retrieval_state = "loaded" if self.retrieval else "not found; profile evidence will be used"  # whether X3 results were found
            self.show(json.dumps({"data_loaded": True, "company": company, "retrieval_test": retrieval_state}, indent=2))  # show a short summary
            self.status_var.set("Project data loaded")  # update the status
            messagebox.showinfo("Data loaded", f"X1 knowledge loaded.\nX3 retrieval test: {retrieval_state}")  # show a success message
        except Exception as exc:  # if loading failed
            self.show(json.dumps({"data_loaded": False, "error_type": type(exc).__name__, "error": str(exc)}, indent=2))  # show the error
            self.status_var.set("Data loading failed")  # update the status
            messagebox.showerror("Load error", f"{type(exc).__name__}: {exc}")  # show an error message

    def ensure_data(self) -> bool:  # make sure data is loaded; return True if it is
        if self.knowledge is None:  # if not loaded yet
            self.load_data()  # load it now
        return self.knowledge is not None  # True if it loaded

    def make_baseline(self) -> dict:  # build the baseline plan from the form values
        return build_campaign_plan(  # call build_campaign_plan
            self.knowledge or {},  # knowledge base
            self.retrieval,  # X3 results
            self.objective_var.get().strip(),  # objective
            self.audience_var.get().strip(),  # audience
            self.offer_var.get().strip(),  # offer
            self.channels_var.get().strip(),  # channels
            self.tone_var.get().strip(),  # tone
            self.budget_var.get().strip(),  # budget
        )

    def generate_baseline(self) -> None:  # button: generate the plan without the LLM
        self.status_var.set("Preparing transparent baseline plan...")  # update the status
        self.update_idletasks()  # refresh the window now
        try:  # try to generate
            if not self.ensure_data():  # if data could not be loaded
                return  # stop
            self.plan = self.make_baseline()  # build the baseline plan
            self.show(json.dumps(self.plan, ensure_ascii=False, indent=2))  # show the plan
            self.status_var.set("Baseline plan generated; human approval is required")  # update the status
            messagebox.showinfo("Baseline generated", "Baseline campaign plan generated.\n\nNo post or message was published.")  # show a success message
        except Exception as exc:  # if anything failed
            self.show(json.dumps({"plan_generated": False, "error_type": type(exc).__name__, "error": str(exc)}, indent=2))  # show the error
            self.status_var.set("Plan generation failed")  # update the status
            messagebox.showerror("Generation error", f"{type(exc).__name__}: {exc}")  # show an error message

    def generate_with_qwen(self) -> None:  # button 2: generate drafts with Qwen3 in the background
        self.status_var.set("Qwen3 is generating in the background; the window should remain responsive...")  # update the status
        self.update_idletasks()  # refresh the window now
        try:  # try to prepare
            if not self.ensure_data():  # if data could not be loaded
                return  # stop
            baseline_plan = self.make_baseline()  # start from the baseline plan
            baseline_plan["local_llm"] = {  # add LLM details to the plan
                "provider": "Ollama",  # provider
                "model": OLLAMA_MODEL,  # model name
                "endpoint": OLLAMA_URL,  # Ollama address
                "generation_mode": "local_only",  # runs locally only
            }
        except Exception as exc:  # if preparing failed
            self.show(json.dumps({"qwen3_generation": False, "error_type": type(exc).__name__, "error": str(exc)}, indent=2))  # show the error
            self.status_var.set("Qwen3 generation failed")  # update the status
            messagebox.showerror("Qwen3 error", f"{type(exc).__name__}: {exc}")  # show an error message
            return  # stop

        self.qwen_button.configure(state="disabled")  # disable the button while Qwen3 is working
        worker = threading.Thread(target=self._qwen_worker, args=(baseline_plan,), daemon=True)  # create a background thread for Qwen3
        worker.start()  # start it

    def _qwen_worker(self, plan: dict) -> None:  # background job: call Qwen3
        try:  # try to call Qwen3
            qwen_output = ask_local_qwen(plan)  # get the drafts
            self.after(0, self._qwen_success, plan, qwen_output)  # go back to the window thread with the result
        except Exception as exc:  # if it failed
            self.after(0, self._qwen_failure, exc)  # go back to the window thread with the error

    def _qwen_success(self, plan: dict, qwen_output: dict | str) -> None:  # runs when Qwen3 succeeds
        self.plan = plan  # keep the plan
        self.plan["qwen3_output"] = qwen_output  # add the Qwen3 output to it
        self.show(json.dumps(self.plan, ensure_ascii=False, indent=2))  # show the plan
        self.status_var.set("Qwen3 campaign drafts generated locally; human approval is required")  # update the status
        self.qwen_button.configure(state="normal")  # enable the button again
        if self._save_when_ready:  # if Save was clicked while Qwen3 was working
            self._save_when_ready = False  # reset the flag
            self._write_plan("Qwen3 drafts generated and campaign plan saved to:")  # save now and tell the user
            return  # skip the separate success message
        messagebox.showinfo("Qwen3 complete", "Local Qwen3 drafts generated.\n\nNo post or message was published.")  # show a success message

    def _qwen_failure(self, exc: Exception) -> None:  # runs when Qwen3 fails
        self._save_when_ready = False  # cancel the pending save; nothing to save
        self.show(json.dumps({"qwen3_generation": False, "error_type": type(exc).__name__, "error": str(exc)}, indent=2))  # show the error
        self.status_var.set("Qwen3 generation failed")  # update the status
        self.qwen_button.configure(state="normal")  # enable the button again
        messagebox.showerror("Qwen3 error", f"{type(exc).__name__}: {exc}")  # show an error message

    def save_plan(self) -> None:  # button 3: save the plan to campaign_plan.json
        if self.plan is not None:  # if a plan is ready
            self._write_plan("Campaign plan saved to:")  # save it now
            return  # done
        self._save_when_ready = True  # remember to save as soon as Qwen3 finishes
        if str(self.qwen_button["state"]) != "disabled":  # if Qwen3 is not already running
            self.generate_with_qwen()  # start Qwen3 generation in the background
        if str(self.qwen_button["state"]) == "disabled":  # if Qwen3 is now running
            self.status_var.set("Qwen3 is generating; the plan will be saved automatically when it finishes")  # tell the user
        else:  # Qwen3 could not start (e.g. data not loaded)
            self._save_when_ready = False  # cancel the pending save

    def _write_plan(self, message: str) -> None:  # write campaign_plan.json and confirm
        PLAN_FILE.write_text(json.dumps(self.plan, ensure_ascii=False, indent=2), encoding="utf-8")  # write campaign_plan.json
        self.status_var.set(f"Saved campaign plan: {PLAN_FILE}")  # update the status
        messagebox.showinfo("Saved", f"{message}\n{PLAN_FILE}\n\nNo post or message was published.")  # confirm it was saved


if __name__ == "__main__":  # run only when this file is started directly
    CampaignPlanner().mainloop()  # open the window and keep it running
