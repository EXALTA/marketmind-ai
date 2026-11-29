"""MarketMind AI - LLM client.

Sends chat requests to local Ollama or, optionally, OpenRouter.
OpenRouter needs OPENROUTER_API_KEY and OPENROUTER_MODEL environment variables.
"""

from __future__ import annotations  # allow modern type hints

import json  # read and write JSON data
import os  # os reads environment variables (API key)
from urllib.error import HTTPError, URLError  # errors raised when an HTTP request fails
from urllib.request import Request, urlopen  # build and send HTTP requests

from settings import load_config  # function that loads config.json settings


def chat(messages: list[dict], *, provider: str | None = None, model: str | None = None) -> str:  # send chat messages to the LLM and return its text reply
    config = load_config()  # load settings from config.json
    llm = config["llm"]  # take the 'llm' section
    selected_provider = provider or llm["provider"]  # use the given provider, else the one in config
    if selected_provider == "openrouter":  # if the provider is OpenRouter (online)
        url = "https://openrouter.ai/api/v1/chat/completions"  # OpenRouter chat API address
        selected_model = model or llm.get("openrouter_model")  # model name to use on OpenRouter
        api_key = os.getenv("OPENROUTER_API_KEY", "")  # read the API key from an environment variable (never from code)
        if not api_key or not selected_model:  # if key or model is missing
            raise RuntimeError("OpenRouter requires OPENROUTER_API_KEY and OPENROUTER_MODEL environment variables.")  # stop with a clear error message
        headers = {  # HTTP headers for OpenRouter
            "Authorization": f"Bearer {api_key}",  # send the API key as a Bearer token
            "Content-Type": "application/json",  # tell the server the body is JSON
        }
    else:  # otherwise use local Ollama
        url = llm["ollama_url"]  # local Ollama chat address
        selected_model = model or llm["ollama_model"]  # Ollama model name
        headers = {"Content-Type": "application/json"}  # only the JSON header is needed for Ollama

    payload = {  # data sent to the model
        "model": selected_model,  # which model to use
        "messages": messages,  # the chat messages (system + user)
        "stream": False,  # get the full reply at once, not streamed
        "temperature": llm.get("temperature", 0.2),  # creativity level; low means more stable answers
    }
    request = Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")  # build the POST request with the JSON body
    try:  # try to send the request
        with urlopen(request, timeout=int(llm.get("timeout_seconds", 240))) as response:  # send it and wait up to timeout_seconds
            result = json.loads(response.read().decode("utf-8"))  # read the reply and convert JSON to a dictionary
    except HTTPError as exc:  # if the server returned an HTTP error
        detail = exc.read().decode("utf-8", errors="replace")  # read the error details
        raise RuntimeError(f"LLM HTTP {exc.code}: {detail[:500]}") from exc  # raise a readable error with the first 500 characters
    except URLError as exc:  # if the server could not be reached at all
        raise RuntimeError(f"LLM provider is unreachable: {exc.reason}") from exc  # raise an error saying the provider is unreachable

    if selected_provider == "openrouter":  # OpenRouter puts the reply in a different place
        return result["choices"][0]["message"]["content"].strip()  # return OpenRouter's reply text
    return result["message"]["content"].strip()  # return Ollama's reply text
