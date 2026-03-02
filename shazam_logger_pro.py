import os
import sys
import json
import time
import struct
import threading
import subprocess
import collections
import webbrowser
import argparse
import queue
from datetime import datetime
from urllib.parse import quote

# GUI Imports
import tkinter as tk
from tkinter import ttk, messagebox
import numpy as np

# ================= CONFIGURATION =================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LOG_FILE_JSON = os.path.join(BASE_DIR, "songs_log.json")
LOG_FILE_TXT = os.path.join(BASE_DIR, "songs_log.txt")
CONFIG_FILE = os.path.join(BASE_DIR, "app_config.json")
DEBUG_FILE_DIR = os.path.join(BASE_DIR, "tmp_scans")

if not os.path.exists(DEBUG_FILE_DIR):
    os.makedirs(DEBUG_FILE_DIR)

DEFAULT_CONFIG = {
    "duration": 16,
    "source": "default"
}

# ================= SHARED UTILITIES =================
def load_json(path, default):
    if os.path.exists(path):
        try:
            with open(path, "r") as f: return json.load(f)
        except: return default
    return default

def save_json(path, data):
    with open(path, "w") as f: json.dump(data, f, indent=4)

def log_to_txt(title, artist):
    timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    with open(LOG_FILE_TXT, "a") as f:
        f.write(f"{timestamp}\nTitle: {title}\nArtist: {artist}\n{'-'*40}\n")

# ================= DESKTOP GUI =================
class ShazamLoggerGUI(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Shazam Logger Pro")
        self.geometry("800x600")
        self.configure(bg="#0f172a")
        
        self.is_monitoring = False
        self.stop_threads = False
        self.logs = load_json(LOG_FILE_JSON, [])
        self.config = load_json(CONFIG_FILE, DEFAULT_CONFIG)
        self.seen_tracks = {log.get('key') for log in self.logs if log.get('key')}
        self.work_queue = queue.Queue()
        
        self.setup_ui()
        self.after(100, self.async_init)

    def async_init(self):
        self.refresh_sources()
        threading.Thread(target=self.visualizer_thread, daemon=True).start()
        threading.Thread(target=self.identification_worker, daemon=True).start()

    def setup_ui(self):
        header = tk.Frame(self, bg="#1e293b", height=10)
        header.pack(side="top", fill="x")

        container = tk.Frame(self, bg="#0f172a")
        container.pack(fill="both", expand=True, padx=20, pady=20)
        
        # Left (Controls)
        left = tk.Frame(container, bg="#0f172a")
        left.pack(side="left", fill="both", expand=True, padx=(0, 10))
        
        status_card = tk.Frame(left, bg="#1e293b", padx=20, pady=20)
        status_card.pack(fill="x")
        self.status_label = tk.Label(status_card, text="SYSTEM READY", fg="#10b981", bg="#1e293b", font=("Helvetica", 14, "bold"))
        self.status_label.pack()
        self.mon_btn = tk.Button(status_card, text="START MONITORING", bg="#3b82f6", fg="white", font=("Helvetica", 10, "bold"), command=self.toggle_monitoring)
        self.mon_btn.pack(pady=15)

        self.source_var = tk.StringVar(value=self.config.get("source", "default"))
        self.source_menu = ttk.Combobox(left, textvariable=self.source_var, state="readonly")
        self.source_menu.pack(fill="x", pady=10)
        self.vol_bar = ttk.Progressbar(left, orient="horizontal", mode="determinate")
        self.vol_bar.pack(fill="x")

        # Right (Console ONLY)
        right = tk.Frame(container, bg="#0f172a")
        right.pack(side="right", fill="both", expand=True)
        tk.Label(right, text="SYSTEM LOG", fg="#94a3b8", bg="#0f172a", font=("Helvetica", 9, "bold")).pack(anchor="w")
        self.console = tk.Text(right, bg="black", fg="#10b981", font=("Courier", 9), bd=0)
        self.console.pack(fill="both", expand=True, pady=(5,0))

    def log_msg(self, msg, color="white"):
        ts = datetime.now().strftime("%H:%M:%S")
        self.after(0, lambda: self.console.insert("1.0", f"[{ts}] {msg}\n"))

    def toggle_monitoring(self):
        if not self.is_monitoring:
            self.is_monitoring = True
            self.mon_btn.config(text="STOP MONITORING", bg="#ef4444")
            self.log_msg("Monitoring active (Gapless).", "blue")
            threading.Thread(target=self.monitoring_thread, daemon=True).start()
        else:
            self.is_monitoring = False
            self.mon_btn.config(text="START MONITORING", bg="#3b82f6")

    def monitoring_thread(self):
        source = self.source_var.get()
        CHANNELS, RATE = 2, 44100
        WINDOW, STEP = 10, 5
        BUF_SIZE = RATE * CHANNELS * 2 * WINDOW
        try:
            p = subprocess.Popen(["parec", "-d", source, f"--channels={CHANNELS}", "--format=s16le", f"--rate={RATE}"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            buffer = collections.deque(maxlen=BUF_SIZE)
            last_snapshot = time.time()
            while self.is_monitoring:
                data = p.stdout.read(8192)
                if not data: break
                buffer.extend(data)
                if time.time() - last_snapshot >= STEP and len(buffer) >= BUF_SIZE:
                    last_snapshot = time.time()
                    self.work_queue.put((bytes(buffer), RATE, CHANNELS))
                    q_size = self.work_queue.qsize()
                    if q_size > 1: self.after(0, lambda s=q_size: self.status_label.config(text=f"QUEUE: {s}", fg="#f59e0b"))
            p.terminate()
        except: pass

    def identification_worker(self):
        import scipy.io.wavfile as wav
        while not self.stop_threads:
            try:
                snapshot, rate, channels = self.work_queue.get(timeout=1)
                temp_wav = os.path.join(DEBUG_FILE_DIR, f"scan_{int(time.time()*1000)}.wav")
                wav.write(temp_wav, rate, np.frombuffer(snapshot, dtype=np.int16).reshape(-1, channels))
                self.after(0, lambda: self.status_label.config(text="ANALYZING...", fg="#a855f7"))
                proc = subprocess.run(["songrec", "recognize", "-j", temp_wav], capture_output=True, text=True)
                if proc.returncode == 0:
                    res = json.loads(proc.stdout)
                    if "track" in res: self.handle_match(res["track"])
                if os.path.exists(temp_wav): os.remove(temp_wav)
                self.work_queue.task_done()
                if self.work_queue.empty():
                    status = "● LISTENING..." if self.is_monitoring else "SYSTEM READY"
                    color = "#3b82f6" if self.is_monitoring else "#10b981"
                    self.after(0, lambda: self.status_label.config(text=status, fg=color))
            except queue.Empty: continue
            except: pass

    def handle_match(self, track):
        key, title, artist = track.get("key", "none"), track.get("title", "Unknown"), track.get("subtitle", "Unknown")
        if key in self.seen_tracks: return
        self.seen_tracks.add(key)
        self.logs.insert(0, {"time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "title": title, "artist": artist, "key": key})
        save_json(LOG_FILE_JSON, self.logs)
        log_to_txt(title, artist)
        self.log_msg(f"MATCH: {title} - {artist}")

    def visualizer_thread(self):
        while not self.stop_threads:
            try:
                source = self.source_var.get()
                p = subprocess.Popen(["parec", "-d", source, "--channels=1", "--format=s16le", "--latency-msec=30", "--raw"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
                data = p.stdout.read(800)
                p.terminate()
                if data:
                    rms = np.sqrt(np.mean(np.frombuffer(data, dtype=np.int16).astype(np.float32)**2))
                    self.after(0, lambda l=min(100, (rms/16384)*500): self.vol_bar.configure(value=l))
            except: pass
            time.sleep(0.03)

    def refresh_sources(self):
        try:
            out = subprocess.check_output(["pactl", "list", "sources", "short"], text=True)
            srcs = [l.split("\t")[1] for l in out.strip().split("\n") if len(l.split("\t"))>=2]
            self.source_menu['values'] = srcs
            if self.source_var.get() not in srcs and srcs: self.source_var.set(srcs[0])
        except: pass

# ================= MAIN =================
if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    args = parser.parse_args()
    try:
        app = ShazamLoggerGUI()
        app.mainloop()
    except Exception as e:
        print(f"Error: {e}")
