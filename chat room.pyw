import tkinter as tk
from tkinter import font as tkfont
import threading
import json
import requests
import subprocess
from http.server import HTTPServer, BaseHTTPRequestHandler
from datetime import datetime
import sys
import time
import collections

try:
    import psutil
    _PSUTIL = True
except ImportError:
    _PSUTIL = False

try:
    import pynvml
    pynvml.nvmlInit()
    _GPU_HANDLE = pynvml.nvmlDeviceGetHandleByIndex(0)
    _NVML = True
except Exception:
    _NVML = False

def _query_nvidia_smi():
    try:
        out = subprocess.check_output(
            ["nvidia-smi",
             "--query-gpu=utilization.gpu,memory.used,memory.total",
             "--format=csv,noheader,nounits"],
            timeout=2,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
        ).decode().strip().splitlines()[0]
        parts = [p.strip() for p in out.split(",")]
        return float(parts[0]), float(parts[1]), float(parts[2])
    except Exception:
        return None

_SMI_AVAILABLE = _query_nvidia_smi() is not None

SELF_HOST = "127.0.0.1"
SELF_PORT = 5001
MAIN_PORT = 5002

WINDOW_WIDTH  = 1040
WINDOW_HEIGHT = 790
WINDOW_X      = 30
WINDOW_Y      = 80

SIDE_W = 290

BG_COLOR       = "#0a0f0a"
PANEL_COLOR    = "#0d130d"
ACCENT         = "#1a7a35"
ACCENT2        = "#1a7a35"
TEXT_COLOR     = "#33e05a"
MUTED          = "#1f4a2a"
STATUS_COLOR   = "#1f4a2a"
USER_BUBBLE_BG = "#0a0f0a"
AI_BUBBLE_BG   = "#101a11"

G_BG       = "#050d05"
G_GRID     = "#0d1f0d"
G_LINE     = "#00ff41"
G_FILL     = "#0a2e14"
G_BORDER   = "#1a7a35"
G_LABEL_FG = "#00cc33"

FONT_MONO  = ("Courier New", 13)
FONT_LABEL = ("Courier New", 10)
FONT_INPUT = ("Courier New", 14)
FONT_TITLE = ("Courier New", 12, "bold")
FONT_GRAPH = ("Courier New", 8)
FONT_GHEAD = ("Courier New", 9, "bold")

ALPHA   = 1.0
HISTORY = 60
POLL_MS = 1000


def _blend_hex(c1: str, c2: str, t: float) -> str:
    r1, g1, b1 = int(c1[1:3], 16), int(c1[3:5], 16), int(c1[5:7], 16)
    r2, g2, b2 = int(c2[1:3], 16), int(c2[3:5], 16), int(c2[5:7], 16)
    r = int(r1 + (r2 - r1) * t)
    g = int(g1 + (g2 - g1) * t)
    b = int(b1 + (b2 - b1) * t)
    return f"#{r:02x}{g:02x}{b:02x}"


class SparkGraph(tk.Frame):
    def __init__(self, parent, title: str, unit: str = "%", y_max: float = 100.0, **kw):
        super().__init__(parent, bg=G_BG, **kw)
        self.title    = title
        self.unit     = unit
        self.y_max    = y_max
        self.data     = collections.deque([0.0] * HISTORY, maxlen=HISTORY)
        self._current = 0.0

        hdr = tk.Frame(self, bg=G_BG)
        hdr.pack(fill=tk.X, padx=4, pady=(4, 0))
        tk.Label(hdr, text=f"▸ {title}", bg=G_BG, fg=G_LABEL_FG,
                 font=FONT_GHEAD).pack(side=tk.LEFT)
        self._val_lbl = tk.Label(hdr, text=f"0.0 {unit}", bg=G_BG, fg=G_LINE,
                                 font=FONT_GHEAD)
        self._val_lbl.pack(side=tk.RIGHT)

        self.canvas = tk.Canvas(self, bg=G_BG, bd=0, highlightthickness=1,
                                highlightbackground=G_BORDER)
        self.canvas.pack(fill=tk.BOTH, expand=True, padx=4, pady=(2, 4))
        self.canvas.bind("<Configure>", lambda e: self._redraw())

    def push(self, value: float):
        self._current = value
        self.data.append(value)
        self._val_lbl.config(text=f"{value:.1f} {self.unit}")
        self._redraw()

    def _redraw(self):
        c = self.canvas
        w = c.winfo_width()
        h = c.winfo_height()
        if w < 2 or h < 2:
            return

        c.delete("all")

        for frac in (0.25, 0.5, 0.75):
            y = h - frac * h
            c.create_line(0, y, w, y, fill=G_GRID, dash=(2, 4))

        for frac, lbl in ((0.25, "25%"), (0.5, "50%"), (0.75, "75%")):
            y = h - frac * h
            c.create_text(w - 2, y, anchor="e", text=lbl, fill=MUTED, font=FONT_GRAPH)

        n = len(self.data)
        if n < 2:
            return
        step = w / (n - 1)
        pts = []
        for i, v in enumerate(self.data):
            px = i * step
            py = h - (v / self.y_max) * h
            py = max(0, min(h, py))
            pts.append((px, py))

        poly = [pts[0][0], h] + [coord for pt in pts for coord in pt] + [pts[-1][0], h]
        c.create_polygon(*poly, fill=G_FILL, outline="")

        flat = [coord for pt in pts for coord in pt]
        c.create_line(*flat, fill=G_LINE, width=1, smooth=True)

        cx, cy = pts[-1]
        r = 3
        c.create_oval(cx - r, cy - r, cx + r, cy + r, fill=G_LINE, outline=G_LINE)


class OverlayApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self._build_window()
        self._build_ui()
        self._start_server()
        self._start_monitor()

    def _build_window(self):
        r = self.root
        r.title("AI Hacking Agent")
        r.geometry(f"{WINDOW_WIDTH}x{WINDOW_HEIGHT}+{WINDOW_X}+{WINDOW_Y}")
        r.configure(bg=BG_COLOR)
        r.attributes("-alpha", ALPHA)
        r.attributes("-topmost", True)
        r.overrideredirect(True)
        if sys.platform == "win32":
            r.attributes("-transparentcolor", "")
        r.resizable(True, True)
        r.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self):
        r = self.root

        title_bar = tk.Frame(r, bg=PANEL_COLOR, height=36)
        title_bar.pack(fill=tk.X, side=tk.TOP)
        title_bar.pack_propagate(False)

        tk.Label(title_bar, text="Chat Room", bg=PANEL_COLOR, fg=ACCENT,
                 font=FONT_TITLE).pack(side=tk.LEFT, padx=12, pady=8)

        self.status_var = tk.StringVar(value="◈  waiting for main.py…")
        tk.Label(title_bar, textvariable=self.status_var, bg=PANEL_COLOR,
                 fg=STATUS_COLOR, font=FONT_LABEL).pack(side=tk.RIGHT, padx=12, pady=8)

        close_btn = tk.Button(
            title_bar, text="✕", command=self._on_close,
            bg=PANEL_COLOR, fg=MUTED, font=("Courier New", 11),
            relief=tk.FLAT, bd=0, padx=8, pady=4, cursor="hand2",
            activebackground=ACCENT2, activeforeground=ACCENT,
        )
        close_btn.pack(side=tk.RIGHT)

        title_bar.bind("<ButtonPress-1>", self._drag_start)
        title_bar.bind("<B1-Motion>",     self._drag_motion)

        tk.Frame(r, bg=ACCENT2, height=1).pack(fill=tk.X)

        body = tk.Frame(r, bg=BG_COLOR)
        body.pack(fill=tk.BOTH, expand=True)

        chat_frame = tk.Frame(body, bg=BG_COLOR)
        chat_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.chat_text = tk.Text(
            chat_frame, bg=BG_COLOR, fg=TEXT_COLOR, font=FONT_MONO,
            wrap=tk.WORD, state=tk.DISABLED, bd=0, padx=14, pady=10,
            cursor="arrow", selectbackground=ACCENT2, insertbackground=ACCENT,
            relief=tk.FLAT, spacing1=2, spacing3=4,
        )
        self.chat_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.chat_text.tag_configure("user_label",
            foreground=ACCENT, font=("Courier New", 9, "bold"))
        self.chat_text.tag_configure("user_text",
            foreground=TEXT_COLOR, font=FONT_MONO, lmargin1=12, lmargin2=12)
        self.chat_text.tag_configure("ai_label",
            foreground=ACCENT2, font=("Courier New", 9, "bold"))
        self.chat_text.tag_configure("ai_text",
            foreground=TEXT_COLOR, font=FONT_MONO, lmargin1=12, lmargin2=12)
        self.chat_text.tag_configure("status_text",
            foreground=STATUS_COLOR, font=("Courier New", 13, "bold"), lmargin1=12)
        self.chat_text.tag_configure("ts",
            foreground=MUTED, font=("Courier New", 8))
        self.chat_text.tag_configure("divider",
            foreground=ACCENT2, font=("Courier New", 6))

        self._build_stats_panel(body)

        tk.Frame(r, bg=ACCENT2, height=1).pack(fill=tk.X)

        input_frame = tk.Frame(r, bg=PANEL_COLOR, pady=8, padx=10)
        input_frame.pack(fill=tk.X, side=tk.BOTTOM)

        tk.Label(input_frame, text="▶", bg=PANEL_COLOR, fg=ACCENT,
                 font=("Courier New", 13, "bold")).pack(side=tk.LEFT, padx=(0, 6))

        self.input_var = tk.StringVar()
        self.input_entry = tk.Entry(
            input_frame, textvariable=self.input_var, bg=AI_BUBBLE_BG,
            fg=TEXT_COLOR, font=FONT_INPUT, insertbackground=ACCENT,
            relief=tk.FLAT, bd=0, highlightthickness=1,
            highlightbackground=ACCENT2, highlightcolor=ACCENT,
        )
        self.input_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=6)
        self.input_entry.bind("<Return>", self._send_prompt)
        self.input_entry.bind("<Shift-Return>", lambda e: None)

        send_btn = tk.Button(
            input_frame, text="SEND", command=self._send_prompt,
            bg=ACCENT2, fg="#000000", font=("Courier New", 9, "bold"),
            relief=tk.FLAT, bd=0, padx=10, pady=6, cursor="hand2",
            activebackground=ACCENT, activeforeground=BG_COLOR,
        )
        send_btn.pack(side=tk.LEFT, padx=(6, 0))

        clr_btn = tk.Button(
            input_frame, text="CLR", command=self._clear_chat,
            bg=BG_COLOR, fg=MUTED, font=("Courier New", 8),
            relief=tk.FLAT, bd=0, padx=6, pady=6, cursor="hand2",
        )
        clr_btn.pack(side=tk.LEFT, padx=(4, 0))

        stop_btn = tk.Button(
            input_frame, text="■ STOP", command=self._send_stop,
            bg=BG_COLOR, fg="#8b2020", font=("Courier New", 8, "bold"),
            relief=tk.FLAT, bd=0, padx=6, pady=6, cursor="hand2",
            activebackground="#3a0a0a", activeforeground="#cc3333",
        )
        stop_btn.pack(side=tk.LEFT, padx=(4, 0))

    def _build_stats_panel(self, parent):
        tk.Frame(parent, bg=ACCENT2, width=1).pack(side=tk.LEFT, fill=tk.Y)

        panel = tk.Frame(parent, bg=G_BG, width=SIDE_W)
        panel.pack(side=tk.LEFT, fill=tk.Y)
        panel.pack_propagate(False)

        hdr = tk.Frame(panel, bg=PANEL_COLOR, height=28)
        hdr.pack(fill=tk.X)
        hdr.pack_propagate(False)
        tk.Label(hdr, text="[ SYS MONITOR ]", bg=PANEL_COLOR, fg=G_LABEL_FG,
                 font=FONT_GHEAD).pack(side=tk.LEFT, padx=8, pady=4)
        tk.Frame(panel, bg=ACCENT2, height=1).pack(fill=tk.X)

        graphs_frame = tk.Frame(panel, bg=G_BG)
        graphs_frame.pack(fill=tk.BOTH, expand=True)
        for row in range(4):
            graphs_frame.rowconfigure(row, weight=1, uniform="graph_row")
        graphs_frame.columnconfigure(0, weight=1)

        def make_graph(row, title, unit="%", y_max=100.0):
            g = SparkGraph(graphs_frame, title=title, unit=unit, y_max=y_max)
            g.grid(row=row, column=0, sticky="nsew", padx=6, pady=3)
            return g

        self.g_gpu_core = make_graph(0, "GPU 3D")
        self.g_gpu_vram = make_graph(1, "GPU memory", unit="GB", y_max=1.0)
        self.g_cpu      = make_graph(2, "CPU %")
        self.g_ram      = make_graph(3, "RAM usage", unit="GB", y_max=1.0)

        self._vram_total_gb = 1.0
        self._ram_total_gb  = 1.0

        if _NVML:
            try:
                info = pynvml.nvmlDeviceGetMemoryInfo(_GPU_HANDLE)
                self._vram_total_gb = info.total / (1024 ** 3)
                self.g_gpu_vram.y_max = self._vram_total_gb
            except Exception:
                pass
        elif _SMI_AVAILABLE:
            result = _query_nvidia_smi()
            if result:
                self._vram_total_gb = result[2] / 1024
                self.g_gpu_vram.y_max = self._vram_total_gb
        else:
            self.g_gpu_vram._val_lbl.config(text="N/A")
            self.g_gpu_core._val_lbl.config(text="N/A")

        if _PSUTIL:
            self._ram_total_gb = psutil.virtual_memory().total / (1024 ** 3)
            self.g_ram.y_max = self._ram_total_gb

        tk.Frame(panel, bg=ACCENT2, height=1).pack(fill=tk.X, side=tk.BOTTOM)
        bottom = tk.Frame(panel, bg=PANEL_COLOR, height=22)
        bottom.pack(fill=tk.X, side=tk.BOTTOM)
        bottom.pack_propagate(False)
        self._clock_lbl = tk.Label(bottom, text="", bg=PANEL_COLOR,
                                   fg=MUTED, font=FONT_GRAPH)
        self._clock_lbl.pack(side=tk.LEFT, padx=6)

    def _start_monitor(self):
        self._poll_hardware()

    def _poll_hardware(self):
        if _PSUTIL:
            self.g_cpu.push(psutil.cpu_percent(interval=None))
            vm = psutil.virtual_memory()
            used_gb = vm.used / (1024 ** 3)
            self.g_ram.push(used_gb)
            self.g_ram._val_lbl.config(
                text=f"{used_gb:.1f} / {self._ram_total_gb:.1f} GB")

        if _NVML:
            try:
                util = pynvml.nvmlDeviceGetUtilizationRates(_GPU_HANDLE)
                self.g_gpu_core.push(float(util.gpu))
                info = pynvml.nvmlDeviceGetMemoryInfo(_GPU_HANDLE)
                used_gb = info.used / (1024 ** 3)
                self.g_gpu_vram.push(used_gb)
                self.g_gpu_vram._val_lbl.config(
                    text=f"{used_gb:.1f} / {self._vram_total_gb:.1f} GB")
            except Exception:
                pass
        elif _SMI_AVAILABLE:
            result = _query_nvidia_smi()
            if result:
                gpu_util, vram_used_mb, _ = result
                self.g_gpu_core.push(gpu_util)
                used_gb = vram_used_mb / 1024
                self.g_gpu_vram.push(used_gb)
                self.g_gpu_vram._val_lbl.config(
                    text=f"{used_gb:.1f} / {self._vram_total_gb:.1f} GB")

        self._clock_lbl.config(text=f"◷ {datetime.now().strftime('%H:%M:%S')}")
        self.root.after(POLL_MS, self._poll_hardware)

    def _ts(self):
        return datetime.now().strftime("%H:%M:%S")

    def _scroll_bottom(self):
        self.chat_text.see(tk.END)

    def _append(self, tag_pairs: list, end="\n"):
        self.chat_text.config(state=tk.NORMAL)
        for text, tag in tag_pairs:
            self.chat_text.insert(tk.END, text, tag)
        self.chat_text.insert(tk.END, end)
        self.chat_text.config(state=tk.DISABLED)
        self._scroll_bottom()

    def _append_status(self, msg: str):
        self._status_mark = self.chat_text.index("end-1c")
        self._append([(f"◈ {msg}", "status_text")])

    def _append_user(self, msg: str):
        self._append([
            (f"YOU  {self._ts()}\n", "user_label"),
            (f"{msg}", "user_text"),
        ])
        self._append([("─" * 100, "divider")], end="\n\n")

    def _append_ai(self, msg: str):
        self._clear_status_line()
        self._append([
            (f"\nNaniel   {self._ts()}\n", "ai_label"),
            (f"{msg}", "ai_text"),
        ])
        self._append([("─" * 100, "divider")], end="\n\n")

    def _clear_chat(self):
        self._status_mark = None
        self.chat_text.config(state=tk.NORMAL)
        self.chat_text.delete("1.0", tk.END)
        self.chat_text.config(state=tk.DISABLED)

    def _drag_start(self, event):
        self._drag_x = event.x_root - self.root.winfo_x()
        self._drag_y = event.y_root - self.root.winfo_y()

    def _clear_status_line(self):
        if getattr(self, "_status_mark", None):
            self.chat_text.config(state=tk.NORMAL)
            self.chat_text.delete(self._status_mark, tk.END)
            self._status_mark = None
            self.chat_text.config(state=tk.DISABLED)

    def _drag_motion(self, event):
        x = event.x_root - self._drag_x
        y = event.y_root - self._drag_y
        self.root.geometry(f"+{x}+{y}")

    def _send_stop(self):
        def post():
            try:
                requests.post(f"http://{SELF_HOST}:{MAIN_PORT}/stop", timeout=3)
            except Exception:
                pass
        threading.Thread(target=post, daemon=True).start()
        self.root.after(0, self._append_status, "■ stopped")

    def _send_prompt(self, event=None):
        text = self.input_var.get().strip()
        if not text:
            return
        self.input_var.set("")
        self._append_user(text)

        def post():
            try:
                requests.post(
                    f"http://{SELF_HOST}:{MAIN_PORT}/prompt",
                    json={"prompt": text},
                    timeout=5,
                )
            except Exception as e:
                self.root.after(0, self._append_status,
                                f"⚠ Could not reach main.py: {e}")

        threading.Thread(target=post, daemon=True).start()

    def receive_message(self, payload: dict):
        msg_type = payload.get("type", "response")
        text = payload.get("text", "")
        if msg_type == "status":
            self.root.after(0, self.status_var.set, f"{text}")
            self.root.after(0, self._append_status, text)
        elif msg_type == "response":
            self.root.after(0, self.status_var.set, "\n")
            self.root.after(0, self._append_ai, text)

    def _start_server(self):
        app = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                if self.path == "/message":
                    length = int(self.headers.get("Content-Length", 0))
                    body = self.rfile.read(length)
                    try:
                        payload = json.loads(body)
                        app.receive_message(payload)
                    except Exception:
                        pass
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(b"ok")
                else:
                    self.send_response(404)
                    self.end_headers()

        def run():
            server = HTTPServer((SELF_HOST, SELF_PORT), Handler)
            server.serve_forever()

        threading.Thread(target=run, daemon=True).start()

    def _on_close(self):
        self.root.destroy()
        sys.exit(0)


def main():
    root = tk.Tk()
    app = OverlayApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
