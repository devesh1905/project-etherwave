# ⚡ Project EtherWave

**Ultra-Low-Latency Lossless Audio Streamer**  
Stream bit-perfect, uncompressed system audio from your Windows PC to any device's browser over Wi-Fi.

---

Project EtherWave is an open-source utility designed to capture your Windows system audio in real-time and stream it losslessly to a mobile phone, tablet, or secondary computer. Operating without proprietary client apps, it leverages WebSockets and the Web Audio API to play audio with sub-100ms latency directly inside any modern web browser.

It features a hardware-inspired user interface influenced by Swedish audio engineering aesthetics (**Teenage Engineering** style), containing a live canvas waveform visualizer, independent stereo volume meters, and real-time network diagnostic statistics.

---

## 📸 Interface Preview

```
┌────────────────────────────────────────────────────────┐
│  PROJECT ETHERWAVE                         ● Active    │
│  http://192.168.1.15:9090                              │
│ ┌────────────────────────────────────────────────────┐ │
│ │  ▶ CONNECT STREAM                                  │ │
│ │                                                    │ │
│ │  〰〰〰〰〰〰〰〰〰〰〰〰〰〰 Waveform 〰〰〰〰〰〰〰〰〰〰〰〰〰〰  │ │
│ │                                                    │ │
│ │  L [■■■■■■■■■■■■■■■■■■■■■■■                       ]│ │
│ │  R [■■■■■■■■■■■■■■■■■■■■■■■■■■■                    ]│ │
│ │ ────────────────────────────────────────────────── │ │
│ │  DUAL PLAYBACK [ On ] (Laptop Speakers + Phone)      │ │
│ │ ────────────────────────────────────────────────── │ │
│ │  LATENCY      BUFFER         FORMAT        BITRATE │ │
│ │  32.4 ms      1536 smpl      PCM16         1.5 Mbps│ │
│ └────────────────────────────────────────────────────┘ │
└────────────────────────────────────────────────────────┘
```

---

## ✨ Features

*   **Lossless Raw PCM Audio:** No compression artifacts. Streams high-fidelity `16-bit` stereo audio at `48,000 Hz` (matching CD/Studio quality).
*   **Sub-100ms Latency:** Utilizes custom-coded, high-performance ring buffering and **Web Audio API Worklets** with self-healing latency compensation (automatic jump-ahead and resyncing on buffer accumulation).
*   **Zero-Install Client:** Works on iOS, Android, and other computers simply by scanning a QR code generated directly inside the server's terminal console.
*   **Dual Playback Mode:** Dynamically toggle whether system audio plays on both the PC and the phone simultaneously, or mutes the PC speaker to play only on the client device.
*   **Smart Device Management:** 
    *   Saves and restores original Windows mute states automatically.
    *   Stops recording audio input in Python when no clients are connected, minimizing CPU footprint to near 0%.
*   **Legacy Browser Fallback:** Seamlessly degrades to an optimized script-processor pipeline for browsers without AudioWorklet support or insecure/HTTP local network origins.

---

## 🛠️ Architecture Flow

The system captures audio at the kernel level using WASAPI loopback, packets it into binary chunks, and transmits it over high-speed WebSockets.

```mermaid
graph TD
    subgraph "Windows PC (Host Server)"
        A[Windows Audio Session API - WASAPI] -->|Loopback Record| B(PyAudioWPatch)
        B -->|PCM Float32 to Int16 Conversion| C(Python app.py)
        C -->|Web Server - Port 9090| D[Serve static index.html]
        C -->|WebSocket Server - Port 9091| E[Broadcast Binary Payloads]
        F(PyCaw API) <-->|Auto Mute / Dual Playback Control| C
    end

    subgraph "Client Device (Mobile Browser)"
        D -->|HTTP Request| G[Browser Web Page UI]
        E -->|WebSockets connection| H[Ring Buffer]
        H -->|Audio Worklet / ScriptProcessor| I[Web Audio API DAC]
        I -->|Output| J((Speakers/Headphones))
        I -->|Visualizer Frame Data| K[Canvas UI Waveform & VU Meters]
    end
```

---

## 📋 Prerequisites

*   **Host System:** Windows 10 or 11
*   **Python:** Version 3.10 or higher
*   **Network:** Both the PC and client must be on the same local area network (LAN). A **5GHz Wi-Fi** or Ethernet network is highly recommended to prevent packet jitter.

---

## 🔧 System Calibration

For bit-perfect streaming and minimum latency, calibrate your Windows Audio settings:

1.  Press `Win + R`, type **`mmsys.cpl`**, and hit Enter to open Sound Settings.
2.  Right-click your **Default Speakers/Output Device** and choose **Properties**.
3.  Go to the **Advanced** tab and set the Default Format to:
    *   **`24-bit, 48000 Hz (Studio Quality)`** or **`16-bit, 48000 Hz`** (matches the `48000 Hz` internal sample rate).
4.  Navigate to the **Enhancements** (or Spatial Sound) tab and check **`Disable all enhancements`** (bypasses OS processing delay).

---

## 🚀 Getting Started

No manual environment setup is required. The launcher script takes care of the workspace isolation, dependencies, and execution.

1.  Clone or download this repository to your local machine.
2.  Double-click **`Launch_EtherWave.bat`**. The launcher will:
    *   Verify your Python installation.
    *   Create a virtual environment (`.venv`) if it doesn't exist.
    *   Install the required dependencies (`sounddevice`, `numpy`, `websockets`, `qrcode`, `PyAudioWPatch`, `pycaw`, `comtypes`) silently.
    *   Execute `app.py`.
3.  A **QR Code** will be printed in the command prompt window along with the local IP address (e.g., `http://192.168.1.15:9090`).
4.  Scan the QR code with your phone or open the URL in your browser.
5.  Press **`Connect Stream`** on the web page to activate audio.

---

## ⌨️ Console Interactive Commands

While the python server is running in the terminal:
*   Press **`d`** and hit **`Enter`** to instantly toggle **Dual Playback** (activate or deactivate PC speaker mute).
*   Press **`Ctrl + C`** to gracefully shutdown the server, restore your laptop's original volume configurations, and terminate processes.

---

## ⚙️ Project File Map

*   [`app.py`](file:///d:/Project%20EtherWave/app.py) — The main server script orchestrating WASAPI captures, WebSocket connections, client sessions, and device mute control.
*   [`templates/index.html`](file:///d:/Project%20EtherWave/templates/index.html) — Single-page visual app utilizing HTML5 Canvas, Web Audio API, ring-buffering, and control triggers.
*   [`Launch_EtherWave.bat`](file:///d:/Project%20EtherWave/Launch_EtherWave.bat) — The fully-automated batch file to configure environment dependencies and start the app instantly.
*   [`requirements.txt`](file:///d:/Project%20EtherWave/requirements.txt) — List of required Python packages.

---

## 🛡️ License

Created by **Devesh**. Powered by Web Audio API & WASAPI Loopback. Feel free to modify and expand!
