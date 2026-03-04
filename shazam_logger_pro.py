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

def log_to_txt(title, artist, url=""):
    timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    with open(LOG_FILE_TXT, "a") as f:
        f.write(f"{timestamp}\nTitle: {title}\nArtist: {artist}\nSpotify: {url}\n{'-'*40}\n")

# ================= DESKTOP GUI =================
class ShazamLoggerGUI(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Shazam Logger Pro (Spotify Links)")
        self.geometry("1000x700")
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
        self.refresh_history_table()
        threading.Thread(target=self.visualizer_thread, daemon=True).start()
        threading.Thread(target=self.identification_worker, daemon=True).start()

    def setup_ui(self):
        header = tk.Frame(self, bg="#1e293b", height=10)
        header.pack(side="top", fill="x")

        container = tk.Frame(self, bg="#0f172a")
        container.pack(fill="both", expand=True, padx=20, pady=20)
        
        # LEFT PANEL (Controls)
        left = tk.Frame(container, bg="#0f172a", width=300)
        left.pack(side="left", fill="y", padx=(0, 20))
        left.pack_propagate(False)
        
        status_card = tk.Frame(left, bg="#1e293b", padx=20, pady=20)
        status_card.pack(fill="x")
        self.status_label = tk.Label(status_card, text="SYSTEM READY", fg="#10b981", bg="#1e293b", font=("Helvetica", 14, "bold"))
        self.status_label.pack()
        self.mon_btn = tk.Button(status_card, text="START MONITORING", bg="#1db954", fg="black", font=("Helvetica", 10, "bold"), command=self.toggle_monitoring, bd=0, padx=10, pady=5)
        self.mon_btn.pack(pady=15)

        tk.Label(left, text="AUDIO SOURCE", fg="#94a3b8", bg="#0f172a", font=("Helvetica", 8, "bold")).pack(anchor="w", pady=(20,5))
        self.source_var = tk.StringVar(value=self.config.get("source", "default"))
        self.source_menu = ttk.Combobox(left, textvariable=self.source_var, state="readonly")
        self.source_menu.pack(fill="x")
        
        tk.Label(left, text="INPUT LEVEL", fg="#94a3b8", bg="#0f172a", font=("Helvetica", 8, "bold")).pack(anchor="w", pady=(20,5))
        self.vol_bar = ttk.Progressbar(left, orient="horizontal", mode="determinate")
        self.vol_bar.pack(fill="x")

        tk.Label(left, text="SPOTIFY LINKS: AUTO", fg="#1db954", bg="#0f172a", font=("Helvetica", 8, "bold")).pack(pady=30)

        # RIGHT PANEL (History & Logs)
        right = tk.Frame(container, bg="#0f172a")
        right.pack(side="right", fill="both", expand=True)

        # History Table
        tk.Label(right, text="SONG HISTORY (Double-click to open in Spotify)", fg="#94a3b8", bg="#0f172a", font=("Helvetica", 9, "bold")).pack(anchor="w")
        
        table_frame = tk.Frame(right, bg="#1e293b")
        table_frame.pack(fill="both", expand=True, pady=(5,10))
        
        columns = ("time", "title", "artist")
        self.tree = ttk.Treeview(table_frame, columns=columns, show="headings", selectmode="browse")
        self.tree.heading("time", text="TIME")
        self.tree.heading("title", text="TITLE")
        self.tree.heading("artist", text="ARTIST")
        self.tree.column("time", width=150)
        self.tree.column("title", width=250)
        self.tree.column("artist", width=200)
        
        scrollbar = ttk.Scrollbar(table_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        
        self.tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        
        self.tree.bind("<Double-1>", self.on_tree_double_click)

        # Management Action Bar
        action_bar = tk.Frame(right, bg="#0f172a")
        action_bar.pack(fill="x", pady=(0, 20))
        
        tk.Button(action_bar, text="OPEN IN SPOTIFY", bg="#1db954", fg="black", font=("Helvetica", 8, "bold"), command=self.open_selected_link, padx=10).pack(side="left", padx=5)
        tk.Button(action_bar, text="DELETE", bg="#ef4444", fg="white", font=("Helvetica", 8, "bold"), command=self.delete_selected, padx=10).pack(side="left", padx=5)
        tk.Button(action_bar, text="CLEAR HISTORY", bg="#475569", fg="white", font=("Helvetica", 8, "bold"), command=self.clear_history, padx=10).pack(side="right", padx=5)

        # Console (System Logs)
        tk.Label(right, text="SYSTEM CONSOLE", fg="#94a3b8", bg="#0f172a", font=("Helvetica", 9, "bold")).pack(anchor="w")
        self.console = tk.Text(right, bg="black", fg="#10b981", font=("Courier", 9), bd=0, height=10)
        self.console.pack(fill="x", pady=(5,0))
        self.console.tag_configure("link", foreground="#1db954", underline=1)
        self.console.tag_bind("link", "<Enter>", lambda e: self.console.config(cursor="hand2"))
        self.console.tag_bind("link", "<Leave>", lambda e: self.console.config(cursor=""))

    def log_msg(self, msg, color="#10b981", url=None):
        ts = datetime.now().strftime("%H:%M:%S")
        self.after(0, lambda: self._do_log(ts, msg, color, url))

    def _do_log(self, ts, msg, color, url):
        self.console.insert("1.0", f"[{ts}] ", "gray")
        if url:
            start = self.console.index("insert")
            self.console.insert("insert", msg, ("link", url))
            self.console.tag_bind(url, "<Button-1>", lambda e, u=url: webbrowser.open(u))
        else:
            self.console.insert("insert", msg)
        self.console.insert("insert", "\n")

    def refresh_history_table(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        for log in self.logs:
            self.tree.insert("", "end", values=(log.get("time"), log.get("title"), log.get("artist")), tags=(log.get("key"),))

    def on_tree_double_click(self, event):
        self.open_selected_link()

    def open_selected_link(self):
        selection = self.tree.selection()
        if not selection: return
        tags = self.tree.item(selection[0], "tags")
        if not tags: return
        key = tags[0]
        for log in self.logs:
            if log.get("key") == key:
                url = log.get("spotify_url")
                
                # Preferred format for opening
                desktop_uri = None
                if url and "open.spotify.com/track/" in url:
                    track_id = url.split("open.spotify.com/track/")[-1].split("?")[0]
                    desktop_uri = f"spotify:track:{track_id}"
                
                if not url:
                    query = quote(f"{log.get('title')} {log.get('artist')}")
                    url = f"https://open.spotify.com/search/{query}"
                    desktop_uri = f"spotify:search:{query}"
                
                self.log_msg(f"Opening Spotify for {log.get('title')}...")
                try:
                    webbrowser.open(desktop_uri if desktop_uri else url)
                except:
                    webbrowser.open(url)
                break

    def delete_selected(self):
        selection = self.tree.selection()
        if not selection: return
        tags = self.tree.item(selection[0], "tags")
        key = tags[0]
        if messagebox.askyesno("Confirm", "Delete this song?"):
            self.logs = [log for log in self.logs if log.get("key") != key]
            self.seen_tracks.discard(key)
            save_json(LOG_FILE_JSON, self.logs)
            self.refresh_history_table()

    def clear_history(self):
        if messagebox.askyesno("Confirm", "Clear history?"):
            self.logs = []
            self.seen_tracks = set()
            save_json(LOG_FILE_JSON, self.logs)
            self.refresh_history_table()

    def toggle_monitoring(self):
        if not self.is_monitoring:
            self.is_monitoring = True
            self.mon_btn.config(text="STOP MONITORING", bg="#ef4444", fg="white")
            self.log_msg("Monitoring active.", "#1db954")
            threading.Thread(target=self.monitoring_thread, daemon=True).start()
        else:
            self.is_monitoring = False
            self.mon_btn.config(text="START MONITORING", bg="#1db954", fg="black")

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
        key = track.get("key", "none")
        if key in self.seen_tracks: return
        self.seen_tracks.add(key)
        
        title = track.get("title", "Unknown")
        artist = track.get("subtitle", "Unknown")
        
        # Spotify link discovery
        spotify_url = ""
        hub = track.get("hub", {})
        providers = hub.get("providers", [])
        for provider in providers:
            if provider.get("type") == "SPOTIFY":
                actions = provider.get("actions", [])
                for action in actions:
                    if action.get("uri"):
                        uri = action.get("uri")
                        if uri.startswith("spotify:track:"):
                            spotify_url = f"https://open.spotify.com/track/{uri.split(':')[-1]}"
                        break
        
        if not spotify_url:
            query = quote(f"{title} {artist}")
            spotify_url = f"https://open.spotify.com/search/{query}"
        
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.log_msg(f"MATCH: {title} - {artist}", url=spotify_url)
            
        new_entry = {"time": timestamp, "title": title, "artist": artist, "key": key, "spotify_url": spotify_url}
        self.logs.insert(0, new_entry)
        save_json(LOG_FILE_JSON, self.logs)
        log_to_txt(title, artist, spotify_url)
        self.after(0, self.refresh_history_table)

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

if __name__ == "__main__":
    try:
        app = ShazamLoggerGUI()
        app.mainloop()
    except Exception as e:
        print(f"Error: {e}")
