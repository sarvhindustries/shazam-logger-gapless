# Shazam Logger Pro

A powerful, All-in-One Desktop application that listens to your computer's audio, identifies songs using the Shazam engine, and logs them to your local history—all without missing a single second of sound.

## Features

- **Gapless Monitoring:** Uses a Producer-Consumer queue to capture 100% of your audio with 50% overlap, ensuring no sound is ever missed.
- **Unified Desktop GUI:** A clean, professional interface featuring real-time controls and a system log.
- **Live Visualizer:** High-frequency RMS audio visualizer for real-time input level feedback.
- **Spotify Integration:** Automatically finds Spotify links and provides easy "Double-click to open" or "Open in Spotify" functionality.
- **Song History:** Persistent history table with ability to delete entries or clear the entire log.
- **Privacy Focused:** No external API keys required (uses `songrec` as the identification engine).
- **Persistent Logs:** Saves detections automatically to both `JSON` and `TXT` formats on your desktop.

## Requirements

- **Python 3.8+**
- **Dependencies:** `tkinter`, `numpy`, `scipy`, `requests`, `spotipy` (optional for playlist handler)
- **External Tools:** `songrec`, `parec` (PulseAudio)

## Installation

1. Clone the repository:
   ```bash
   git clone https://github.com/sarvhindustries/shazam-logger-gapless.git
   ```
2. Install dependencies:
   ```bash
   pip install numpy scipy requests spotipy
   ```
3. Run the app:
   ```bash
   python shazam_logger_pro.py
   ```

## Usage

1. Select your audio source (e.g., your headphones' monitor stream) from the dropdown.
2. Click **START MONITORING**.
3. Watch the logs and history as songs are identified in real-time.
