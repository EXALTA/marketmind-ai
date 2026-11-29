"""MarketMind AI - X3: hybrid retrieval.

Splits the knowledge base into source-aware chunks and searches them with
hybrid score = 0.60 * BM25 + 0.40 * TF-IDF cosine similarity.

Input:  data_output/knowledge_base.json
Output: data_output/retrieval_index.json, data_output/retrieval_test_results.json

Steps:
    1. Run X1 first.
    2. python x3.py
    3. Build / rebuild index, search, then save the retrieval test.
"""

from __future__ import annotations  # allow modern type hints

import json  # read and write JSON data
import math  # math gives log and square root
import re  # re is the regular-expression (pattern) library
from collections import Counter, defaultdict  # Counter counts items; defaultdict gives default values
from datetime import datetime  # datetime gives the current date and time
from pathlib import Path  # Path handles file and folder paths
import tkinter as tk  # tkinter builds the desktop window
from tkinter import END, BOTH, LEFT, X, messagebox  # tkinter layout constants and message boxes
from tkinter import ttk  # themed tkinter widgets


APP_DIR = Path(__file__).resolve().parent  # project folder (where this file is)
OUTPUT_DIR = APP_DIR / "data_output"  # folder for output files
KNOWLEDGE_FILE = OUTPUT_DIR / "knowledge_base.json"  # knowledge base made by X1
INDEX_FILE = OUTPUT_DIR / "retrieval_index.json"  # file where the search index is saved
TEST_FILE = OUTPUT_DIR / "retrieval_test_results.json"  # file where a search test is saved
OUTPUT_DIR.mkdir(exist_ok=True)  # create the output folder if missing


STOP_WORDS = {  # common words ignored in search
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from",  # stop words (part 1)
    "has", "in", "is", "it", "of", "on", "or", "that", "the", "this",  # stop words (part 2)
    "to", "was", "were", "will", "with", "you", "your", "our", "we",  # stop words (part 3)
}

QUERY_EXPANSIONS = {  # extra words added to a query to find more matches
    "benefit": ["unique", "selling", "point", "key"],  # 'benefit' also searches USP words
    "benefits": ["unique", "selling", "point", "key"],  # 'benefits' also searches USP words
    "advantage": ["unique", "selling", "point"],  # 'advantage' also searches USP words
    "advantages": ["unique", "selling", "point"],  # 'advantages' also searches USP words
    "offer": ["price", "recommendation"],  # 'offer' also searches price words
    "offers": ["price", "recommendation"],  # 'offers' also searches price words
    "audience": ["customer", "market"],  # 'audience' also searches customer words
}


def tokenize(text: str) -> list[str]:  # split text into lowercase words without stop words
    words = re.findall(r"[a-zA-Z][a-zA-Z0-9'-]{1,}", text.lower())  # find all words of 2+ characters
    return [word for word in words if word not in STOP_WORDS]  # remove stop words


def expand_query(query: str) -> list[str]:  # split the query into words and add expansion words
    original = tokenize(query)  # words from the query
    expanded = list(original)  # copy them
    for term in original:  # for each query word
        expanded.extend(QUERY_EXPANSIONS.get(term, []))  # add its extra words, if any
    return expanded  # return the expanded word list


def load_knowledge() -> dict:  # load the knowledge base JSON file
    if not KNOWLEDGE_FILE.exists():  # if the file does not exist
        raise FileNotFoundError(  # raise a clear error
            "knowledge_base.json not found. Run x1.py first and save the company data."  # error message
        )
    return json.loads(KNOWLEDGE_FILE.read_text(encoding="utf-8"))  # load and return the JSON


def split_text(text: str, max_chars: int = 420, overlap: int = 70) -> list[str]:  # cut long text into overlapping pieces (chunks)
    clean = re.sub(r"\s+", " ", text).strip()  # replace all extra spaces and new lines with one space
    if not clean:  # if there is no text
        return []  # return no chunks
    if len(clean) <= max_chars:  # if the text is short enough
        return [clean]  # return it as one chunk

    chunks: list[str] = []  # list of chunks
    start = 0  # start position of the current chunk
    while start < len(clean):  # repeat until the end of the text
        end = min(start + max_chars, len(clean))  # end position, at most max_chars later
        if end < len(clean):  # if this is not the last piece
            boundary = clean.rfind(". ", start, end)  # find the last full stop inside this piece
            if boundary > start + 120:  # if it is not too close to the start
                end = boundary + 1  # end the chunk at the full stop
        part = clean[start:end].strip()  # take this piece of text
        if part:  # if it is not empty
            chunks.append(part)  # add it to the list
        if end >= len(clean):  # if we reached the end
            break  # stop
        start = max(end - overlap, start + 1)  # next chunk starts a little before the end (overlap)
    return chunks  # return all chunks


def build_chunks(knowledge: dict) -> list[dict]:  # build searchable chunks from the profile and source text
    profile = knowledge.get("company_profile", {})  # company details from X1
    saved_at = knowledge.get("saved_at", "unknown")  # date the knowledge base was saved
    chunks: list[dict] = []  # list of chunks

    labels = {  # profile field -> readable label
        "company_name": "Company name",  # company name
        "brand_name": "Brand or product name",  # brand or product name
        "products": "Products or services",  # products or services
        "target_customer": "Target customer",  # target customer
        "customer_problem": "Customer problem",  # customer problem
        "usp": "Unique selling point",  # unique selling point
        "offer_price": "Offer or price",  # offer or price
        "location": "Location or market",  # location or market
        "tone": "Communication tone",  # tone
        "restrictions": "Words or claims to avoid",  # claims to avoid
    }
    for key, label in labels.items():  # for each profile field
        text = str(profile.get(key, "")).strip()  # get its text
        if text:  # if it is not empty
            chunks.append({  # add it as one chunk
                "chunk_id": f"profile:{key}",  # chunk id, e.g. profile:usp
                "text": f"{label}: {text}",  # chunk text with its label
                "source_type": "company_profile",  # type of source
                "source_ref": f"company_profile.{key}",  # where it came from
                "source_date": saved_at,  # date of the source
            })

    for index, part in enumerate(split_text(knowledge.get("source_text", ""))):  # cut the source text into chunks
        chunks.append({  # add each piece as a chunk
            "chunk_id": f"source_text:{index + 1}",  # chunk id, e.g. source_text:3
            "text": part,  # chunk text
            "source_type": "source_text",  # type of source
            "source_ref": f"knowledge_base.source_text[{index + 1}]",  # where it came from
            "source_date": saved_at,  # date of the source
        })

    if not chunks:  # if no chunks were made
        raise ValueError("The knowledge base does not contain usable text.")  # raise an error
    return chunks  # return all chunks


def build_index(knowledge: dict) -> dict:  # build the search index from the knowledge base
    chunks = build_chunks(knowledge)  # make the chunks
    token_lists = [tokenize(item["text"]) for item in chunks]  # split every chunk into words
    document_frequency: Counter[str] = Counter()  # counts in how many chunks each word appears
    for tokens in token_lists:  # for each chunk's words
        document_frequency.update(set(tokens))  # count each word once per chunk

    return {  # return the index
        "schema_version": "x3-retrieval-baseline-1.0",  # version of the index format
        "built_at": datetime.now().astimezone().isoformat(timespec="seconds"),  # time it was built
        "source_knowledge_file": str(KNOWLEDGE_FILE),  # which knowledge file was used
        "retrieval": {  # search method settings
            "method": "hybrid_bm25_tfidf",  # hybrid of BM25 and TF-IDF
            "bm25_weight": 0.60,  # BM25 weight 60%
            "vector_weight": 0.40,  # TF-IDF weight 40%
            "vector_method": "tfidf_cosine_baseline",  # TF-IDF cosine is the simple 'vector' search
            "reranker": "not_yet_added",  # no reranker yet
        },
        "stats": {  # statistics needed for scoring
            "document_count": len(chunks),  # number of chunks
            "average_token_length": sum(map(len, token_lists)) / len(token_lists),  # average number of words per chunk
            "document_frequency": dict(document_frequency),  # how many chunks contain each word
        },
        "chunks": [  # all chunks
            {**item, "tokens": tokens}  # each chunk with its word list
            for item, tokens in zip(chunks, token_lists)  # pair each chunk with its words
        ],
    }


def bm25_score(query_tokens: list[str], doc_tokens: list[str], index: dict) -> float:  # BM25 score: how well a chunk matches the query words
    stats = index["stats"]  # index statistics
    n_docs = stats["document_count"]  # number of chunks
    avgdl = max(float(stats["average_token_length"]), 1.0)  # average chunk length (at least 1)
    df = stats["document_frequency"]  # how many chunks contain each word
    counts = Counter(doc_tokens)  # count words in this chunk
    doc_len = len(doc_tokens)  # length of this chunk
    score = 0.0  # start the score at 0
    k1, b = 1.5, 0.75  # standard BM25 settings
    for term in query_tokens:  # for each query word
        if term not in counts:  # if the chunk does not have it
            continue  # skip it
        term_df = df.get(term, 0)  # how many chunks contain this word
        idf = math.log(1 + (n_docs - term_df + 0.5) / (term_df + 0.5))  # rare words get a higher weight (IDF)
        frequency = counts[term]  # how often the word is in this chunk
        denominator = frequency + k1 * (1 - b + b * doc_len / avgdl)  # adjust for chunk length
        score += idf * (frequency * (k1 + 1) / denominator)  # add this word's score
    return score  # return the total score


def tfidf_cosine(query_tokens: list[str], doc_tokens: list[str], index: dict) -> float:  # TF-IDF cosine: similarity between query and chunk word vectors
    df = index["stats"]["document_frequency"]  # how many chunks contain each word
    n_docs = index["stats"]["document_count"]  # number of chunks
    query_counts = Counter(query_tokens)  # count query words
    doc_counts = Counter(doc_tokens)  # count chunk words
    terms = set(query_counts) | set(doc_counts)  # all words from both
    if not terms:  # if there are no words
        return 0.0  # similarity is 0

    def weight(term: str, counts: Counter[str]) -> float:  # weight of one word: count x rarity
        if not counts.get(term):  # if the word is not present
            return 0.0  # weight is 0
        idf = math.log((n_docs + 1) / (df.get(term, 0) + 1)) + 1  # rarity (IDF) of the word
        return counts[term] * idf  # count times rarity

    q_vector = {term: weight(term, query_counts) for term in terms}  # query vector
    d_vector = {term: weight(term, doc_counts) for term in terms}  # chunk vector
    dot = sum(q_vector[t] * d_vector[t] for t in terms)  # dot product of the two vectors
    q_norm = math.sqrt(sum(value * value for value in q_vector.values()))  # length of the query vector
    d_norm = math.sqrt(sum(value * value for value in d_vector.values()))  # length of the chunk vector
    if not q_norm or not d_norm:  # if either vector is empty
        return 0.0  # similarity is 0
    return dot / (q_norm * d_norm)  # cosine similarity between 0 and 1


def normalise(values: list[float]) -> list[float]:  # scale scores to the range 0 to 1
    if not values:  # if there are no scores
        return []  # return an empty list
    low, high = min(values), max(values)  # lowest and highest score
    if high == low:  # if all scores are equal
        return [1.0 if high > 0 else 0.0 for _ in values]  # all 1 (or all 0 if they are 0)
    return [(value - low) / (high - low) for value in values]  # scale each score between 0 and 1


def search_index(index: dict, query: str, top_k: int = 5) -> list[dict]:  # search the index and return the best chunks
    query_tokens = expand_query(query)  # query words plus expansions
    if not query_tokens:  # if there are no words
        return []  # no results

    raw_bm25 = [bm25_score(query_tokens, item["tokens"], index) for item in index["chunks"]]  # BM25 score for every chunk
    raw_vector = [tfidf_cosine(query_tokens, item["tokens"], index) for item in index["chunks"]]  # TF-IDF score for every chunk
    bm25_scores = normalise(raw_bm25)  # scale BM25 scores to 0-1
    vector_scores = normalise(raw_vector)  # scale TF-IDF scores to 0-1
    results = []  # list of results
    for item, bm25, vector, raw_b, raw_v in zip(  # go through every chunk with its scores
        index["chunks"], bm25_scores, vector_scores, raw_bm25, raw_vector  # chunks, scaled scores and raw scores
    ):
        hybrid = 0.60 * bm25 + 0.40 * vector  # hybrid score: 60% BM25 + 40% TF-IDF
        results.append({  # add the result
            "chunk_id": item["chunk_id"],  # chunk id
            "text": item["text"],  # chunk text
            "source_type": item["source_type"],  # type of source
            "source_ref": item["source_ref"],  # where it came from
            "source_date": item["source_date"],  # date of the source
            "score": round(hybrid, 6),  # hybrid score
            "bm25_score": round(raw_b, 6),  # raw BM25 score
            "vector_score": round(raw_v, 6),  # raw TF-IDF score
        })
    results.sort(key=lambda item: item["score"], reverse=True)  # sort from best to worst
    relevant = [item for item in results if item["score"] > 0]  # keep only results with a score above 0
    return relevant[: max(1, top_k)]  # return the top_k results (at least 1)


def format_results(query: str, results: list[dict]) -> str:  # turn the results into readable text
    lines = [  # first lines of the text
        f"QUERY: {query}",  # the question
        f"QUERY-REWRITE TOKENS: {' '.join(expand_query(query))}",  # words used for the search
        "",  # blank line
        f"Retrieved evidence: {len(results)}",  # number of results
        "",  # blank line
    ]
    for rank, item in enumerate(results, start=1):  # for each result with its rank
        lines.extend([  # add its lines
            f"[{rank}] {item['chunk_id']} | hybrid={item['score']}",  # rank, chunk id and score
            f"    source: {item['source_ref']} | date: {item['source_date']}",  # source and date
            f"    BM25={item['bm25_score']} | TF-IDF cosine={item['vector_score']}",  # both raw scores
            f"    {item['text']}",  # the chunk text
            "",  # blank line
        ])
    return "\n".join(lines)  # join all lines into one text


class RetrievalStudio(tk.Tk):  # main window of the X3 tool
    def __init__(self) -> None:  # set up the window
        super().__init__()  # start the tkinter window
        self.title("MarketMind AI — X3 RAG Retrieval Dry Run")  # window title
        self.geometry("1120x760")  # window size
        self.minsize(900, 620)  # smallest allowed window size
        self.configure(bg="#eef3f8")  # background colour
        self.index: dict | None = None  # no index yet
        self.last_query = ""  # no search yet
        self.last_results: list[dict] = []  # no results yet
        self.query_var = tk.StringVar(value="What are the main customer benefits?")  # default question in the search box
        self.status_var = tk.StringVar(value="Build the local index from knowledge_base.json")  # status text at the bottom

        self._build_ui()  # build the window layout

    def _build_ui(self) -> None:  # build the window layout
        header = tk.Frame(self, bg="#103b66", padx=18, pady=14)  # blue header bar
        header.pack(fill=X)  # stretch it across the window
        tk.Label(header, text="MarketMind AI — X3 RAG Retrieval", bg="#103b66", fg="white",  # big title in the header
                 font=("Segoe UI", 20, "bold")).pack(anchor="w")  # title font
        tk.Label(header, text="Chunks • source metadata • BM25 + TF-IDF hybrid search",  # subtitle in the header
                 bg="#103b66", fg="#dcecff", font=("Segoe UI", 10)).pack(anchor="w", pady=(3, 0))  # subtitle colours and font

        body = tk.Frame(self, bg="#eef3f8", padx=14, pady=12)  # main area under the header
        body.pack(fill=BOTH, expand=True)  # fill the remaining space
        controls = ttk.LabelFrame(body, text="1. Build and search evidence", padding=10)  # box for the search controls
        controls.pack(fill=X, pady=(0, 10))  # place the box
        ttk.Button(controls, text="Build / rebuild index", command=self.rebuild).grid(row=0, column=0, padx=(0, 8), pady=4)  # button: build the index
        ttk.Label(controls, text="Question").grid(row=0, column=1, padx=(10, 8), pady=4)  # label for the question
        ttk.Entry(controls, textvariable=self.query_var, width=72).grid(row=0, column=2, sticky="ew", pady=4)  # input box for the question
        ttk.Button(controls, text="Search", command=self.search).grid(row=0, column=3, padx=(8, 0), pady=4)  # button: search
        controls.columnconfigure(2, weight=1)  # let the question box stretch

        preview = ttk.LabelFrame(body, text="2. Retrieved evidence with source references", padding=8)  # box for the search results
        preview.pack(fill=BOTH, expand=True)  # place the box
        self.output_text = tk.Text(  # read-only text area for results
            preview,  # inside the results box
            wrap="word",  # wrap long lines at word boundaries
            font=("Consolas", 9),  # font
            state="disabled",  # read-only
            background="#ffffff",  # white background
            foreground="#111111",  # dark text
            insertbackground="#111111",  # dark cursor
        )
        self.output_text.pack(fill=BOTH, expand=True)  # place the text area

        actions = tk.Frame(body, bg="#eef3f8", height=52)  # row at the bottom for actions
        actions.pack(side="bottom", fill=X, pady=(10, 0))  # place it at the bottom
        actions.pack_propagate(False)  # keep the row's fixed height
        ttk.Button(actions, text="Save retrieval test", command=self.save_test).pack(side=LEFT, padx=(0, 8))  # button: save the search test
        ttk.Label(actions, text="Evidence is data for the next generation step; it is not an instruction.", foreground="#45627c").pack(side=LEFT)  # note: evidence is data, not instructions
        footer = tk.Frame(self, bg="#dce8f3", padx=14, pady=7)  # footer bar
        footer.pack(fill=X)  # place the footer
        tk.Label(footer, textvariable=self.status_var, bg="#dce8f3", fg="#24445f", anchor="w").pack(fill=X)  # status text in the footer

    def show(self, text: str) -> None:  # show text in the results area
        self.output_text.configure(state="normal")  # make it editable
        self.output_text.delete("1.0", END)  # clear old text
        self.output_text.insert("1.0", text)  # insert the new text
        self.output_text.configure(state="disabled")  # make it read-only again
        self.output_text.see("1.0")  # scroll to the top
        self.update_idletasks()  # refresh the window

    def rebuild(self) -> None:  # build the index and save it
        self.status_var.set("Index button clicked — building index...")  # update the status
        self.update_idletasks()  # refresh the window now
        try:  # try to build
            self.index = build_index(load_knowledge())  # load the knowledge base and build the index
            INDEX_FILE.write_text(json.dumps(self.index, ensure_ascii=False, indent=2), encoding="utf-8")  # save the index to retrieval_index.json
            self.show(json.dumps({  # show a short summary
                "index_built": True,  # built successfully
                "chunks": self.index["stats"]["document_count"],  # number of chunks
                "retrieval_method": self.index["retrieval"],  # search method settings
                "saved_to": str(INDEX_FILE),  # where it was saved
            }, ensure_ascii=False, indent=2))  # format the summary as JSON
            self.status_var.set(f"Index ready: {self.index['stats']['document_count']} chunks")  # update the status
            messagebox.showinfo(  # show a success message
                "Index ready",  # message title
                f"Index built successfully.\n\nChunks: {self.index['stats']['document_count']}\nSaved to:\n{INDEX_FILE}",  # message text
            )
        except Exception as exc:  # if building failed
            error_text = json.dumps({  # build the error text
                "index_built": False,  # not built
                "error_type": type(exc).__name__,  # error type
                "error": str(exc),  # error message
            }, ensure_ascii=False, indent=2)  # format as JSON
            self.index = None  # no index
            self.show(error_text)  # show the error
            messagebox.showerror("Index error", f"{type(exc).__name__}: {exc}")  # show an error message
            self.status_var.set("Index build failed")  # update the status

    def search(self) -> None:  # search the index with the question
        self.status_var.set("Search button clicked — retrieving evidence...")  # update the status
        self.update_idletasks()  # refresh the window now
        try:  # try to search
            if self.index is None:  # if there is no index yet
                self.rebuild()  # build it first
            if self.index is None:  # if building failed
                return  # stop
            query = self.query_var.get().strip()  # read the question
            if not query:  # if it is empty
                messagebox.showwarning("Empty query", "Write a question first.")  # warn the user
                return  # stop
            self.last_query = query  # remember the question
            self.last_results = search_index(self.index, query, top_k=5)  # search and keep the top 5 results
            self.show(format_results(query, self.last_results))  # show the results
            self.status_var.set(f"Retrieved {len(self.last_results)} evidence chunks; review source references")  # update the status
            messagebox.showinfo(  # show a success message
                "Search complete",  # message title
                f"Search finished.\n\nRetrieved evidence chunks: {len(self.last_results)}\n\nCheck the white results box.",  # message text
            )
        except Exception as exc:  # if searching failed
            error_text = json.dumps({  # build the error text
                "search_completed": False,  # search not completed
                "error_type": type(exc).__name__,  # error type
                "error": str(exc),  # error message
            }, ensure_ascii=False, indent=2)  # format as JSON
            self.show(error_text)  # show the error
            messagebox.showerror("Search error", f"{type(exc).__name__}: {exc}")  # show an error message
            self.status_var.set("Search failed")  # update the status

    def save_test(self) -> None:  # save the last search and its results
        if not self.last_query:  # if no search was done
            self.search()  # run a search first
        if not self.last_query:  # if there is still no search
            return  # stop
        record = {  # build the test record
            "schema_version": "x3-retrieval-test-1.0",  # version of the format
            "tested_at": datetime.now().astimezone().isoformat(timespec="seconds"),  # time of the test
            "query": self.last_query,  # the question
            "results": self.last_results,  # the results
            "human_review_required": True,  # a human must review them
        }
        TEST_FILE.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")  # save to retrieval_test_results.json (X4 reads this)
        self.status_var.set(f"Saved retrieval test: {TEST_FILE}")  # update the status
        messagebox.showinfo("Saved", f"Retrieval test saved to:\n{TEST_FILE}")  # confirm it was saved


if __name__ == "__main__":  # run only when this file is started directly
    RetrievalStudio().mainloop()  # open the window and keep it running
