import asyncio
import websockets
import pyaudiowpatch as pyaudio
import numpy as np
import socket
import threading
import sys
import os
import json
import time
import qrcode
from pycaw.pycaw import AudioUtilities

# Configuration
HTTP_PORT = 9090
WS_PORT = 9091
SAMPLE_RATE = 48000
CHANNELS = 2
BLOCK_SIZE = 512

# Global state
connected_clients = set()
loop = None
stop_event = threading.Event()
active_speaker_name = "Unknown Device"
pyaudio_instance = None
audio_stream = None

# Dual Playback & Volume Control globals
dual_playback = False
original_mute_state = 0

def set_laptop_mute(mute_enabled):
    try:
        volume = AudioUtilities.GetSpeakers().EndpointVolume
        volume.SetMute(1 if mute_enabled else 0, None)
        print(f"[Volume] Laptop speakers {'MUTED' if mute_enabled else 'UNMUTED'}.")
    except Exception as e:
        print(f"[Volume] Error setting laptop mute: {e}")

async def set_dual_playback_state(enabled):
    global dual_playback
    dual_playback = enabled
    print(f"[Server] Dual Playback set to: {dual_playback}")
    if connected_clients:
        set_laptop_mute(not dual_playback)
    # Broadcast state change to all connected clients
    await broadcast_json({
        "type": "dual_playback_status",
        "enabled": dual_playback
    })

async def broadcast_json(packet):
    if not connected_clients:
        return
    message_str = json.dumps(packet)
    tasks = [client.send(message_str) for client in list(connected_clients)]
    if tasks:
        await asyncio.gather(*tasks, return_exceptions=True)

# Background console thread to read terminal commands
def console_input_thread_func():
    global dual_playback
    print("[Server] Interactive Console: Type 'd' and press Enter to toggle Dual Playback!")
    while not stop_event.is_set():
        try:
            line = sys.stdin.readline().strip().lower()
            if line == 'd':
                new_state = not dual_playback
                if loop is not None:
                    asyncio.run_coroutine_threadsafe(set_dual_playback_state(new_state), loop)
        except Exception:
            time.sleep(1)

# Audio callback function for PyAudioWPatch
def pyaudio_callback(in_data, frame_count, time_info, status):
    if not connected_clients:
        return (None, pyaudio.paContinue)
    try:
        # Convert float32 [-1.0, 1.0] to int16 [-32768, 32767] with clip protection
        float_data = np.frombuffer(in_data, dtype=np.float32)
        int16_data = np.clip(float_data * 32767.0, -32768.0, 32767.0).astype(np.int16)
        bytes_data = int16_data.tobytes()
        
        # Broadcast the binary payload to the asyncio WebSocket handler
        if loop is not None and not stop_event.is_set():
            asyncio.run_coroutine_threadsafe(broadcast(bytes_data), loop)
    except Exception:
        pass
    return (None, pyaudio.paContinue)

# Broadcast helper for asyncio websockets
async def broadcast(data):
    if not connected_clients:
        return
    tasks = []
    for client in list(connected_clients):
        try:
            # Drop frame if the client's write buffer is backed up (> 64KB, ~32 blocks of audio)
            # This prevents WebSocket buffer overflow and client disconnects!
            if client.transport and client.transport.get_write_buffer_size() > 65536:
                continue
        except Exception:
            pass
        tasks.append(client.send(data))
    if tasks:
        await asyncio.gather(*tasks, return_exceptions=True)

# WASAPI loopback capture thread using PyAudioWPatch callback mode
def capture_thread_func():
    global active_speaker_name, pyaudio_instance, audio_stream
    print("[Capture] PyAudioWPatch loopback thread started.")
    
    pyaudio_instance = pyaudio.PyAudio()
    
    while not stop_event.is_set():
        # If no clients are connected, turn off recording to save CPU
        if not connected_clients:
            if audio_stream is not None:
                print("[Capture] No active listeners. Stopping WASAPI recorder...")
                try:
                    audio_stream.stop_stream()
                    audio_stream.close()
                except Exception:
                    pass
                audio_stream = None
                active_speaker_name = "Unknown Device"
            time.sleep(0.1)
            continue
            
        # Initialize recorder on first client connection
        if audio_stream is None:
            print("[Capture] Clients connected! Initializing WASAPI loopback...")
            try:
                # Get WASAPI Host API info
                wasapi_info = pyaudio_instance.get_host_api_info_by_type(pyaudio.paWASAPI)
                default_speakers = pyaudio_instance.get_device_info_by_index(wasapi_info["defaultOutputDevice"])
                active_speaker_name = default_speakers["name"]
                
                # Find loopback device
                loopback_device = None
                for loopback in pyaudio_instance.get_loopback_device_info_generator():
                    if default_speakers["name"] in loopback["name"]:
                        loopback_device = loopback
                        break
                        
                if loopback_device is None:
                    # Fallback to first available loopback device
                    for loopback in pyaudio_instance.get_loopback_device_info_generator():
                        loopback_device = loopback
                        break
                        
                if loopback_device is None:
                    raise RuntimeError("No WASAPI loopback device found on this system!")
                    
                # Open non-blocking callback stream
                audio_stream = pyaudio_instance.open(
                    format=pyaudio.paFloat32,
                    channels=CHANNELS,
                    rate=SAMPLE_RATE,
                    input=True,
                    input_device_index=loopback_device["index"],
                    frames_per_buffer=BLOCK_SIZE,
                    stream_callback=pyaudio_callback
                )
                
                audio_stream.start_stream()
                print(f"[Capture] WASAPI loopback active on: {loopback_device['name']} ({SAMPLE_RATE}Hz, {CHANNELS}ch)")
                
            except Exception as e:
                print(f"[Capture] Error starting WASAPI loopback: {e}")
                active_speaker_name = "Error starting capture device"
                if audio_stream is not None:
                    try:
                        audio_stream.close()
                    except Exception:
                        pass
                    audio_stream = None
                time.sleep(1.0)
                continue
                
        time.sleep(0.1)
        
    # Final cleanup on exit
    if audio_stream is not None:
        print("[Capture] Cleaning up WASAPI loopback on shutdown...")
        try:
            audio_stream.stop_stream()
            audio_stream.close()
        except Exception:
            pass
    if pyaudio_instance is not None:
        try:
            pyaudio_instance.terminate()
        except Exception:
            pass

# WebSocket client connection handler
async def ws_handler(websocket):
    global original_mute_state
    
    # Register client
    connected_clients.add(websocket)
    print(f"[WS] Client connected: {websocket.remote_address} (Total: {len(connected_clients)})")
    
    # Save original speaker mute state and mute speakers on first client connect
    if len(connected_clients) == 1:
        try:
            volume = AudioUtilities.GetSpeakers().EndpointVolume
            original_mute_state = volume.GetMute()
            if not dual_playback:
                volume.SetMute(1, None)
                print("[Volume] First client connected. Muted PC speakers (Dual Playback: OFF).")
        except Exception as e:
            print(f"[Volume] Error reading initial speakers state: {e}")
            
    # Send welcome configurations
    welcome_packet = {
        "type": "welcome",
        "sampleRate": SAMPLE_RATE,
        "channels": CHANNELS,
        "blockSize": BLOCK_SIZE,
        "dualPlayback": dual_playback
    }
    
    try:
        await websocket.send(json.dumps(welcome_packet))
        
        # Keep client connection open and listen for dual playback toggle events
        async for message in websocket:
            try:
                msg = json.loads(message)
                if msg.get("type") == "toggle_dual_playback":
                    enabled = msg.get("enabled", False)
                    await set_dual_playback_state(enabled)
            except Exception as e:
                print(f"[WS] Error processing control packet: {e}")
            
    except websockets.exceptions.ConnectionClosed:
        pass
    finally:
        # Unregister client
        connected_clients.remove(websocket)
        print(f"[WS] Client disconnected: {websocket.remote_address} (Total: {len(connected_clients)})")
        
        # Restore laptop speakers mute state when last client disconnects
        if not connected_clients:
            try:
                volume = AudioUtilities.GetSpeakers().EndpointVolume
                volume.SetMute(original_mute_state, None)
                print(f"[Volume] All clients disconnected. Restored laptop speakers mute to: {'MUTED' if original_mute_state else 'UNMUTED'}.")
            except Exception as e:
                print(f"[Volume] Error restoring speakers mute state: {e}")

# Discover laptop's local IP address
def get_local_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(('8.8.8.8', 1))
        IP = s.getsockname()[0]
    except Exception:
        IP = '127.0.0.1'
    finally:
        s.close()
    return IP

# Start the background HTTP web hosting server
def start_http_server(ip, port, directory):
    import http.server
    
    class SilentHTTPRequestHandler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=directory, **kwargs)
            
        def log_message(self, format, *args):
            # Suppress normal web requests logs to keep terminal neat
            pass
            
    server = http.server.ThreadingHTTPServer((ip, port), SilentHTTPRequestHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server

# Generate and print a robust QR code in the terminal
def print_terminal_qr(url):
    qr = qrcode.QRCode(version=1, box_size=1, border=1)
    qr.add_data(url)
    qr.make(fit=True)
    
    matrix = qr.get_matrix()
    
    print("\n" + "=" * 54)
    print(" SCAN THIS QR CODE WITH YOUR PHONE TO CONNECT:")
    print("=" * 54)
    print("+" + "-" * (len(matrix) * 2) + "+")
    for row in matrix:
        line = "|" + "".join("██" if cell else "  " for cell in row) + "|"
        try:
            print(line)
        except UnicodeEncodeError:
            # Fallback to standard ASCII if terminal lacks unicode support
            line = "|" + "".join("##" if cell else "  " for cell in row) + "|"
            print(line)
    print("+" + "-" * (len(matrix) * 2) + "+")
    print(f" Or open this URL manually in your phone's browser:")
    print(f" ---> {url}")
    print("=" * 54 + "\n")

# Main async entry point
async def main():
    global loop
    loop = asyncio.get_running_loop()
    
    local_ip = get_local_ip()
    http_url = f"http://{local_ip}:{HTTP_PORT}"
    
    # Start web server
    web_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'templates')
    if not os.path.exists(web_dir):
        # Fallback if templates directory is adjacent
        web_dir = os.path.join(os.getcwd(), 'templates')
        
    http_server = start_http_server('0.0.0.0', HTTP_PORT, web_dir)
    print(f"[HTTP] Web Server hosting static files on {http_url}")
    
    # Display local connection QR Code
    print_terminal_qr(http_url)
    
    # Start WebSocket Server
    ws_server = await websockets.serve(
        ws_handler,
        "0.0.0.0",
        WS_PORT,
        max_size=2**20 # 1MB limit per packet
    )
    print(f"[WS] WebSocket Server listening on ws://{local_ip}:{WS_PORT}")
    
    # Start loopback capture thread
    capture_thread = threading.Thread(target=capture_thread_func, name="WASAPICaptureThread", daemon=True)
    capture_thread.start()
    
    # Start interactive terminal console thread
    console_thread = threading.Thread(target=console_input_thread_func, name="ConsoleInputThread", daemon=True)
    console_thread.start()
    
    print("[Server] Project EtherWave is running (Created by Devesh).")
    print("[Server] Press Ctrl+C to terminate the server safely.\n")
    
    try:
        # Run event loop forever until cancelled
        await asyncio.Future()
    except asyncio.CancelledError:
        pass
    except KeyboardInterrupt:
        print("\n[Server] Terminating server...")
    finally:
        # Stop background threads and servers
        stop_event.set()
        capture_thread.join(timeout=2.0)
        console_thread.join(timeout=1.0)
        ws_server.close()
        await ws_server.wait_closed()
        http_server.shutdown()
        print("[Server] Clean shutdown complete.")

if __name__ == "__main__":
    # Ensure Windows asyncio policy is compatible
    if sys.platform == 'win32':
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
        
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n[Server] Process terminated.")
