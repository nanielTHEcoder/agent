import os
import re
import json
from llama_cpp import Llama
import numpy as np
import sys
from ddgs import DDGS
import urllib.request
from http.server import HTTPServer, BaseHTTPRequestHandler
import threading
import queue

def get_base_dir():
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))

BASE_DIR = get_base_dir()
GGUF_MODEL_PATH = os.path.join(BASE_DIR, "model.gguf")

UI_HOST = "127.0.0.1"
UI_PORT = 5001
SELF_PORT = 5002

prompt_queue: queue.Queue = queue.Queue()
stop_event: threading.Event = threading.Event()
llm_ref: list = []


def send_to_ui(payload: dict):
    body = json.dumps(payload).encode()
    req = urllib.request.Request(
        f"http://{UI_HOST}:{UI_PORT}/message",
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=5):
            pass
    except Exception as e:
        print(f"[bridge] Could not reach UI: {e}")


def send_status(text: str):
    send_to_ui({"type": "status", "text": text})


def send_response(text: str):
    send_to_ui({"type": "response", "text": text})


class PromptHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        if self.path == "/prompt":
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            try:
                data = json.loads(body)
                prompt = data.get("prompt", "").strip()
                if prompt:
                    stop_event.clear()
                    prompt_queue.put(prompt)
            except Exception:
                pass
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"ok")
        elif self.path == "/stop":
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"ok")
            os._exit(0)
        else:
            self.send_response(404)
            self.end_headers()


def start_prompt_server():
    server = HTTPServer((UI_HOST, SELF_PORT), PromptHandler)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()


def tool_web_search(args: dict) -> str:
    query = args.get("query", "")
    send_status(f"searching: {query}")
    if not query:
        return "Error: 'query' argument required."
    try:
        with DDGS() as ddgs:
            results = list(ddgs.text(query, max_results=5, timeout=10))
        if not results:
            return "No results found."

        output = []
        fetched = 0

        for r in results:
            body = r.get('body', '')[:300]
            output.append(f"Result: {r['title']}\nURL: {r['href']}\nSummary: {body}")

            if fetched < 3:
                try:
                    req = urllib.request.Request(r['href'], headers={'User-Agent': 'Mozilla/5.0'})
                    with urllib.request.urlopen(req, timeout=8) as resp:
                        raw_html = resp.read().decode('utf-8', errors='replace')
                    clean = re.sub(r'<[^>]+>', ' ', raw_html)
                    clean = re.sub(r'\s+', ' ', clean).strip()
                    output[-1] += f"\nFull content: {clean[:2000]}"
                    fetched += 1
                except Exception:
                    output[-1] += "\nFull content: (could not fetch)"

        return "\n\n---\n\n".join(output)

    except Exception as e:
        return f"Search error: {e}"


TOOLS = {
    "web_search": tool_web_search,
}

TOOL_PATTERN = re.compile(
    r'/search\s+((?:\s*\w+="(?:[^"\\]|\\.)*")*)',
    re.DOTALL
)

def parse_tool_args(arg_str: str) -> dict:
    return {
        k: v.replace('\\"', '"').replace('\\n', '\n').replace('\\t', '\t').replace('\\\\', '\\')
        for k, v in re.findall(r'(\w+)="((?:[^"\\]|\\.)*)"', arg_str, re.DOTALL)
    }

def parse_and_execute(raw: str) -> tuple[str, list[str]]:
    results = []
    tool_outputs = []
    last = 0

    for m in TOOL_PATTERN.finditer(raw):
        text_before = raw[last:m.start()].strip()
        if text_before:
            results.append(text_before)

        arg_str = m.group(1).strip()
        args = parse_tool_args(arg_str)

        print(f"/search({args})")
        try:
            output = tool_web_search(args)
        except Exception as e:
            output = f"Tool error: {e}"

        MAX_TOOL_OUTPUT = 2000
        truncated = output[:MAX_TOOL_OUTPUT]
        if len(output) > MAX_TOOL_OUTPUT:
            truncated += f"\n... [truncated, {len(output) - MAX_TOOL_OUTPUT} chars omitted]"
        tool_outputs.append(f"Search result: {truncated}")
        last = m.end()

    text_after = raw[last:].strip()
    if text_after:
        results.append(text_after)

    final_text = "\n\n".join(r for r in results if r)
    return final_text, tool_outputs

def load_model():
    print("Loading model...")
    send_status("Loading model...")
    llm = Llama(
        model_path=GGUF_MODEL_PATH,
        n_gpu_layers=-1,
        n_ctx=32768,
        verbose=False,
        offload_kqv=False,
        use_mmap=False,
        main_gpu=0,
    )
    print("Model loaded.")
    send_status("Model ready")
    llm_ref.append(llm)
    return llm

DONE_PATTERN = re.compile(r'/done', re.IGNORECASE)

SEARCH_ADDON = (
    "\n\nYou have access to a web search tool. To use it, output EXACTLY this format on its own line:"
    "\n/search query=\"your search terms here\""
    "\nExample: /search query=\"how to make origami\""
    "\nDo not write the query as plain text. Only use the /search command to search."
    "\nSearch only as many times as genuinely needed."
    "\nOnce you have enough information, write /done on its own line and then give your full answer."
)

def generate_response(user_input: str, llm: Llama, history: list) -> str:
    with open(os.path.join(BASE_DIR, "system-prompt.txt"), "r", encoding="utf-8") as f:
        base_prompt = f.read()

    system_prompt = base_prompt + SEARCH_ADDON
    send_status("Thinking...")

    for iteration in range(10):
        if stop_event.is_set():
            return None

        messages = [
            {"role": "system", "content": system_prompt},
            *history,
            {"role": "user", "content": user_input},
        ]

        result_holder = [None]
        error_holder = [None]

        def run_inference():
            try:
                result_holder[0] = llm.create_chat_completion(
                    messages=messages,
                    max_tokens=2048,
                    temperature=0.7,
                    top_p=0.8,
                    top_k=20,
                    repeat_penalty=1.05,
                )
            except Exception as e:
                error_holder[0] = e

        t = threading.Thread(target=run_inference, daemon=True)
        t.start()

        while t.is_alive():
            if stop_event.is_set():
                try:
                    llm.reset()
                except Exception:
                    pass
                t.join(timeout=2)
                return None
            t.join(timeout=0.1)

        if stop_event.is_set() or error_holder[0] is not None or result_holder[0] is None:
            return None

        raw = result_holder[0]["choices"][0]["message"]["content"].strip()
        tool_used = bool(TOOL_PATTERN.search(raw))
        done_signalled = bool(DONE_PATTERN.search(raw))

        clean_raw = DONE_PATTERN.sub("", raw).strip()
        response, tool_outputs = parse_and_execute(clean_raw)

        if stop_event.is_set():
            return None

        if not tool_used or done_signalled:
            return response

        history.append({"role": "assistant", "content": raw})
        combined_output = "\n".join(tool_outputs)
        history.append({"role": "user", "content": f"Tool results:\n{combined_output}"})

    return response

def main():
    start_prompt_server()
    llm = load_model()
    history: list[dict] = []


    while True:
        try:
            user_input = prompt_queue.get()
        except (KeyboardInterrupt, EOFError):
            break

        if not user_input:
            continue

        print(f"\n[prompt] {user_input}\n")
        response = generate_response(user_input, llm, history)

        if response is None:
            continue

        history.append({"role": "user", "content": user_input})
        history.append({"role": "assistant", "content": response})
        if len(history) > 20:
            history = history[-20:]

        print(f"[response] {response}")
        send_response(response)

if __name__ == "__main__":
    main()