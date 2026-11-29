"""MarketMind AI - Ollama connection test.

Sends one short request to the local Qwen3 model to check Ollama is working.

Steps:
    1. ollama serve
    2. python test_ollama.py
"""

from __future__ import annotations  # allow modern type hints

import json  # read and write JSON data
from urllib.error import HTTPError, URLError  # errors raised when an HTTP request fails
from urllib.request import Request, urlopen  # build and send HTTP requests

from settings import load_config  # function that loads config.json settings


def main() -> None:  # send one test message to Ollama and print the result
    llm = load_config()["llm"]  # read the LLM settings
    url = llm.get("ollama_url", "http://localhost:11434/api/chat")  # Ollama chat address
    model = llm.get("ollama_model", "qwen3:4b")  # model name
    payload = {  # test request data
        "model": model,  # which model to use
        "messages": [{"role": "user", "content": "Reply with exactly: OK"}],  # ask the model to reply with OK
        "stream": False,  # get the full reply at once
        "options": {"temperature": 0},  # temperature 0 gives the most predictable reply
    }
    request = Request(url, data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST")  # build the POST request
    try:  # try to call Ollama
        with urlopen(request, timeout=120) as response:  # send it and wait up to 120 seconds
            result = json.loads(response.read().decode("utf-8"))  # read the JSON reply
        answer = result.get("message", {}).get("content", "").strip()  # take the reply text
        print(f"Ollama reachable: YES")  # Ollama answered
        print(f"Model: {model}")  # show the model name
        print(f"Response received: {bool(answer)}")  # show whether any text came back
        print(f"Reply preview: {answer[:80]}")  # show the first 80 characters of the reply
    except HTTPError as exc:  # if Ollama returned an HTTP error
        print(f"Ollama HTTP error: {exc.code}")  # show the error code
        print(exc.read().decode("utf-8", errors="replace")[:400])  # show the error details
    except (URLError, TimeoutError) as exc:  # if Ollama could not be reached or timed out
        print("Ollama reachable: NO")  # Ollama is not reachable
        print(f"Reason: {exc}")  # show the reason


if __name__ == "__main__":  # run main() only when this file is started directly
    main()  # start the test
