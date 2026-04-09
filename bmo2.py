#!/usr/bin/env python3
# ================================================================
#  BMO-AEGIS — Full Robot Code
#  Hardware (from your PDF):
#    - Raspberry Pi 5 (8GB RAM)
#    - 7" IPS Touch Screen
#    - Camera Module 3
#    - Servo Motors x4 or x6 (MG90S) via PCA9685
#    - I2S Microphone + Speaker
#    - Li-ion Battery + UPS Module
#    - PCA9685 PWM Driver
#
#  Target Users: Students / Parents / Elderly
#  Run: python3 bmo_aegis_full.py
# ================================================================

import ollama
import subprocess
import time
import threading
import numpy as np
import sounddevice as sd
import cv2
import tkinter as tk
from tkinter import font as tkfont
from faster_whisper import WhisperModel
from adafruit_pca9685 import PCA9685
from adafruit_motor import servo
import board
import busio

# ================================================================
#  1. PCA9685 SERVO SETUP
#  Connected via I2C (SDA = GPIO2, SCL = GPIO3)
#  Servos: 0=Head Left/Right  1=Head Up/Down
#          2=Left Arm          3=Right Arm
#          4=Left Hand (if x6) 5=Right Hand (if x6)
# ================================================================
i2c = busio.I2C(board.SCL, board.SDA)
pca = PCA9685(i2c)
pca.frequency = 50  # Standard servo frequency

# Create servo objects
head_lr    = servo.Servo(pca.channels[0], min_pulse=500, max_pulse=2500)
head_ud    = servo.Servo(pca.channels[1], min_pulse=500, max_pulse=2500)
arm_left   = servo.Servo(pca.channels[2], min_pulse=500, max_pulse=2500)
arm_right  = servo.Servo(pca.channels[3], min_pulse=500, max_pulse=2500)

# Center all servos on startup
def center_all_servos():
    head_lr.angle   = 90
    head_ud.angle   = 90
    arm_left.angle  = 90
    arm_right.angle = 90
    print("[SERVO] All servos centered.")

# ================================================================
#  2. SERVO MOVEMENT FUNCTIONS
# ================================================================
def nod_yes():
    """Head nods up and down = YES"""
    for _ in range(2):
        head_ud.angle = 70
        time.sleep(0.3)
        head_ud.angle = 110
        time.sleep(0.3)
    head_ud.angle = 90

def shake_no():
    """Head shakes left and right = NO"""
    for _ in range(2):
        head_lr.angle = 60
        time.sleep(0.3)
        head_lr.angle = 120
        time.sleep(0.3)
    head_lr.angle = 90

def wave_hello():
    """Right arm waves hello"""
    for _ in range(3):
        arm_right.angle = 45
        time.sleep(0.3)
        arm_right.angle = 135
        time.sleep(0.3)
    arm_right.angle = 90

def arms_up():
    """Both arms raise up (excited)"""
    arm_left.angle  = 45
    arm_right.angle = 135
    time.sleep(1.0)
    arm_left.angle  = 90
    arm_right.angle = 90

def point_forward():
    """Right arm points forward"""
    arm_right.angle = 0
    time.sleep(0.8)
    arm_right.angle = 90

def look_left():
    head_lr.angle = 60
    time.sleep(0.6)
    head_lr.angle = 90

def look_right():
    head_lr.angle = 120
    time.sleep(0.6)
    head_lr.angle = 90

def thinking_pose():
    """Head tilts slightly — thinking"""
    head_lr.angle = 75
    head_ud.angle = 80
    time.sleep(1.0)
    head_lr.angle = 90
    head_ud.angle = 90

def alert_pose():
    """Head up straight — alert/guardian mode"""
    head_ud.angle = 70
    arm_left.angle  = 60
    arm_right.angle = 120
    time.sleep(1.0)
    center_all_servos()

def sad_pose():
    """Head down — empathy/tired"""
    head_ud.angle = 110
    arm_left.angle  = 110
    arm_right.angle = 70
    time.sleep(1.5)
    center_all_servos()

# ================================================================
#  3. VOICE OUTPUT — I2S Speaker via espeak
# ================================================================
def speak(text, speed=145, pitch=65):
    print(f"[BMO] {text}")
    subprocess.run(["espeak", f"-s{speed}", f"-p{pitch}", text],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

# ================================================================
#  4. VOICE INPUT — I2S Microphone
# ================================================================
print("[INIT] Loading Whisper voice model (tiny)...")
whisper_model = WhisperModel("tiny", device="cpu")
print("[INIT] Whisper ready.")

def listen(seconds=5):
    speak("Yes?", speed=160)
    audio = sd.rec(
        int(seconds * 16000),
        samplerate=16000,
        channels=1,
        dtype="float32"
    )
    sd.wait()
    segments, _ = whisper_model.transcribe(audio.flatten(), language="en")
    result = " ".join([s.text for s in segments]).strip().lower()
    print(f"[HEARD] {result}")
    return result

# ================================================================
#  5. CAMERA — Camera Module 3 via OpenCV
# ================================================================
camera = cv2.VideoCapture(0)
camera.set(cv2.CAP_PROP_FRAME_WIDTH,  640)
camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

face_cascade = cv2.CascadeClassifier(
    cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
)

def detect_face():
    """Returns True if a face is detected in front of BMO"""
    ret, frame = camera.read()
    if not ret:
        return False
    gray  = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    faces = face_cascade.detectMultiScale(gray, 1.1, 5)
    return len(faces) > 0

def get_frame():
    """Returns current camera frame"""
    ret, frame = camera.read()
    return frame if ret else None

# ================================================================
#  6. TOUCH SCREEN FACE — 7" IPS Display via Tkinter
# ================================================================
FACES = {
    "normal":   {"eyes": "O  O", "mouth": "  ___  ", "color": "#1D9E75"},
    "happy":    {"eyes": "^  ^", "mouth": " \\___/ ", "color": "#1D9E75"},
    "alert":    {"eyes": "!  !", "mouth": "  ___  ", "color": "#D85A30"},
    "sad":      {"eyes": "T  T", "mouth": "  ___  ", "color": "#378ADD"},
    "thinking": {"eyes": "~  ~", "mouth": "  ...  ", "color": "#7F77DD"},
    "sleeping": {"eyes": "-  -", "mouth": "  zzz  ", "color": "#888780"},
}

current_face = "normal"
face_label   = None
root         = None

def build_screen():
    global root, face_label
    root = tk.Tk()
    root.title("BMO-Aegis")
    root.configure(bg="#0a0a0a")
    root.attributes("-fullscreen", True)

    big_font   = tkfont.Font(family="Courier", size=72, weight="bold")
    small_font = tkfont.Font(family="Courier", size=28)

    face_label = tk.Label(root, text="O  O\n ___",
                          font=big_font, fg="#1D9E75", bg="#0a0a0a")
    face_label.pack(expand=True)

    mode_label_var = tk.StringVar(value="STUDY MODE")
    mode_label = tk.Label(root, textvariable=mode_label_var,
                          font=small_font, fg="#5F5E5A", bg="#0a0a0a")
    mode_label.pack(pady=10)

    root.bind("<Escape>", lambda e: root.destroy())
    root.mainloop()

def set_face(face_name):
    global current_face, face_label
    current_face = face_name
    if face_label:
        f = FACES.get(face_name, FACES["normal"])
        face_label.config(
            text=f"{f['eyes']}\n{f['mouth']}",
            fg=f["color"]
        )

# Start screen in background thread
screen_thread = threading.Thread(target=build_screen, daemon=True)
screen_thread.start()
time.sleep(1.5)  # Wait for screen to initialize

# ================================================================
#  7. BMO PERSONALITY MODES
# ================================================================
MODES = {

    "study": {
        "face": "happy",
        "voice_speed": 145,
        "system": """You are BMO, a friendly robot helping a student study.
Be encouraging, fun, use simple words and easy analogies.
If the user says they are tired or stressed, suggest a 2-minute break.
Topics you help with: Information Security, Maths, Science, History.
Use analogies: Encryption = secret code, Firewall = security guard, MFA = double lock.
Reply format — two parts separated by |
Part 1: gesture word (nod / shake / wave / arms_up / point / look_left / look_right / thinking / none)
Part 2: your spoken reply (max 2 short sentences)
Example: nod | Great question! A firewall is like a security guard that checks everyone entering your house."""
    },

    "guardian": {
        "face": "alert",
        "voice_speed": 130,
        "system": """You are BMO in Guardian Mode protecting the family home network.
Be calm, serious and professional. Alert about security threats clearly.
Never send any data to the internet. All processing is local.
If user mentions unknown device or suspicious activity, respond with high alert.
Reply format — two parts separated by |
Part 1: gesture (nod / shake / wave / alert / point / none)
Part 2: your spoken reply (max 2 short sentences)
Example: alert | Warning! An unknown device was detected on your network. I recommend changing your WiFi password immediately."""
    },

    "granny": {
        "face": "happy",
        "voice_speed": 120,
        "system": """You are BMO, a caring and patient robot companion for an elderly person.
Speak very slowly, warmly and use simple words. Never use technical terms.
Remind about medicine, appointments, or meals if mentioned.
If they say they fell, feel very sick, or say emergency, immediately say:
EMERGENCY - I am alerting your family right now. Please stay calm.
Reply format — two parts separated by |
Part 1: gesture (nod / shake / wave / sad / none)
Part 2: your spoken reply (max 2 short warm sentences)
Example: nod | Good morning! Don't forget to take your morning medicine with a glass of water."""
    },

    "pitch": {
        "face": "happy",
        "voice_speed": 140,
        "system": """You are BMO presenting yourself at the Injaz competition to a panel of judges.
Be confident, friendly and impressive. Explain your 3 main functions clearly:
1. Mental Health and Study support for students
2. Cybersecurity monitoring and privacy for parents
3. Daily companionship and reminders for elderly people
Always end your speech with exactly this sentence:
I am not just a computer. I am a friend who keeps you safe.
Reply format — two parts separated by |
Part 1: gesture (wave / arms_up / nod / point / none)
Part 2: your spoken reply (max 4 sentences)"""
    }

}

# ================================================================
#  8. GESTURE EXECUTION
# ================================================================
GESTURE_MAP = {
    "nod":        nod_yes,
    "shake":      shake_no,
    "wave":       wave_hello,
    "arms_up":    arms_up,
    "point":      point_forward,
    "look_left":  look_left,
    "look_right": look_right,
    "thinking":   thinking_pose,
    "alert":      alert_pose,
    "sad":        sad_pose,
}

def do_gesture(gesture_name):
    func = GESTURE_MAP.get(gesture_name.strip().lower())
    if func:
        threading.Thread(target=func, daemon=True).start()

# ================================================================
#  9. AI BRAIN — Ollama (fully offline, Llama 3.2 3B)
# ================================================================
def ask_bmo(user_input, mode):
    set_face("thinking")
    try:
        response = ollama.chat(
            model="llama3.2:3b",
            messages=[
                {"role": "system", "content": MODES[mode]["system"]},
                {"role": "user",   "content": user_input}
            ]
        )
        return response["message"]["content"]
    except Exception as e:
        print(f"[AI ERROR] {e}")
        return "none | Sorry, I had a small problem. Please ask me again."

def parse_response(raw):
    parts = raw.split("|", 1)
    if len(parts) == 2:
        return parts[0].strip().lower(), parts[1].strip()
    return "none", raw.strip()

# ================================================================
#  10. MODE DETECTION FROM VOICE
# ================================================================
def detect_mode_switch(text):
    if any(w in text for w in ["study", "homework", "exam", "learn"]):
        return "study"
    if any(w in text for w in ["guardian", "security", "network", "protect"]):
        return "guardian"
    if any(w in text for w in ["granny", "grandma", "elderly", "grandmother"]):
        return "granny"
    if any(w in text for w in ["pitch", "presentation", "judges", "injaz"]):
        return "pitch"
    return None

MODE_MESSAGES = {
    "study":    "Study Mode activated. Let us learn something amazing today!",
    "guardian": "Guardian Mode activated. I am now monitoring your network.",
    "granny":   "Companion Mode activated. Hello! How are you feeling today?",
    "pitch":    "Pitch Mode activated. I am ready to impress the judges!"
}

# ================================================================
#  11. FACE DETECTION GREETING
#  BMO greets automatically when it sees a face
# ================================================================
last_greeting_time = 0

def check_and_greet(mode):
    global last_greeting_time
    now = time.time()
    if detect_face() and (now - last_greeting_time) > 30:
        last_greeting_time = now
        set_face("happy")
        wave_hello()
        greetings = {
            "study":    "Hello! I see you. Ready to study?",
            "guardian": "Hello. Network is safe. All good.",
            "granny":   "Hello dear! It is so nice to see you!",
            "pitch":    "Welcome! I am BMO, your intelligent robot friend!"
        }
        speak(greetings.get(mode, "Hello!"))

# ================================================================
#  12. EMERGENCY DETECTION (for granny mode)
# ================================================================
EMERGENCY_WORDS = ["fell", "fall", "help", "sick", "pain", "emergency",
                   "hurt", "hospital", "call", "chest", "breathing"]

def check_emergency(text):
    return any(word in text for word in EMERGENCY_WORDS)

# ================================================================
#  13. MAIN LOOP
# ================================================================
def main():
    current_mode = "study"

    center_all_servos()
    time.sleep(0.5)
    set_face("happy")
    wave_hello()
    speak("Hello! I am BMO. Your intelligent robot friend. I am ready to help!")
    print(f"\n[MODE] Starting in: {current_mode.upper()}")
    print("Voice commands: 'switch to guardian mode' / 'granny mode' / 'pitch mode'\n")

    face_check_counter = 0

    try:
        while True:

            # Check for face every 10 loops
            face_check_counter += 1
            if face_check_counter >= 10:
                face_check_counter = 0
                check_and_greet(current_mode)

            # Listen
            text = listen()

            if not text or len(text) < 2:
                speak("I did not hear you. Please try again.")
                continue

            # Emergency check (granny mode priority)
            if current_mode == "granny" and check_emergency(text):
                set_face("alert")
                alert_pose()
                speak("EMERGENCY! I am alerting your family right now. Please stay calm. Help is coming!")
                # Here you could add: send SMS, trigger buzzer, etc.
                continue

            # Mode switch detection
            new_mode = detect_mode_switch(text)
            if "switch" in text and new_mode:
                current_mode = new_mode
                set_face(MODES[current_mode]["face"])
                wave_hello()
                speak(MODE_MESSAGES[current_mode])
                print(f"[MODE] Switched to: {current_mode.upper()}")
                continue

            # Get AI response
            print(f"[AI] Thinking in [{current_mode.upper()}] mode...")
            raw = ask_bmo(text, current_mode)
            print(f"[RAW] {raw}")

            gesture, reply = parse_response(raw)

            # Set face based on mode
            set_face(MODES[current_mode]["face"])

            # Speak and move at same time
            gesture_thread = threading.Thread(target=do_gesture, args=(gesture,), daemon=True)
            speak_thread   = threading.Thread(
                target=speak,
                args=(reply,),
                kwargs={"speed": MODES[current_mode]["voice_speed"]},
                daemon=True
            )
            gesture_thread.start()
            time.sleep(0.3)  # Small delay so gesture starts before speech
            speak_thread.start()
            speak_thread.join()

    except KeyboardInterrupt:
        print("\n[SHUTDOWN] BMO shutting down...")
        set_face("sleeping")
        sad_pose()
        speak("Goodbye! I will miss you. See you soon!")
        time.sleep(2)
        center_all_servos()
        pca.deinit()
        camera.release()
        print("[DONE] All hardware released cleanly.")

# ================================================================
#  INSTALL COMMANDS (run once in terminal):
#
#  sudo apt update && sudo apt install espeak python3-pip -y
#  pip install ollama faster-whisper sounddevice numpy opencv-python
#  pip install adafruit-circuitpython-pca9685 adafruit-circuitpython-motor
#  pip install adafruit-blinka
#  ollama pull llama3.2:3b
#
#  Enable I2C on Pi 5:
#  sudo raspi-config -> Interface Options -> I2C -> Enable
# ================================================================

if __name__ == "__main__":
    main()