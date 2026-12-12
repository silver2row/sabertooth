import os
import termios
import threading
import time
from flask import Flask, render_template, request, jsonify

# --- Configuration ---
UART_DEVICE = "/dev/serial0"  # Change to /dev/ttyAMA0, /dev/ttyS0, or /dev/ttyUSB0 as needed
BAUD_RATE = termios.B9600
SABERTOOTH_ADDR = 128         # Default address when DIP switches 4, 5, 6 are ON
WATCHDOG_TIMEOUT = 1.0        # Seconds before auto-stop if no commands arrive

app = Flask(__name__)


class PurePythonSabertooth:
    """Pure Python 3 Linux UART driver for Sabertooth 2x12 (Packetized Serial)."""

    # Sabertooth Packetized Serial Command IDs
    CMD_M1_FORWARD = 0
    CMD_M1_REVERSE = 1
    CMD_M2_FORWARD = 4
    CMD_M2_REVERSE = 5

    def __init__(self, device: str, address: int = 128):
        self.device = device
        self.address = address
        self.lock = threading.Lock()
        self.fd = None
        self._open_port()

    def _open_port(self):
        # Open UART in read/write non-blocking mode without controlling terminal
        self.fd = os.open(self.device, os.O_RDWR | os.O_NOCTTY | os.O_NDELAY)
        attrs = termios.tcgetattr(self.fd)

        # Configure 8N1 raw mode at 9600 baud
        attrs[0] = 0  # iflag: no input processing
        attrs[1] = 0  # oflag: no output processing
        attrs[2] = termios.CS8 | termios.CREAD | termios.CLOCAL  # cflag: 8-bit, local
        attrs[3] = 0  # lflag: non-canonical (raw)
        attrs[4] = BAUD_RATE  # ispeed
        attrs[5] = BAUD_RATE  # ospeed

        termios.tcflush(self.fd, termios.TCIOFLUSH)
        termios.tcsetattr(self.fd, termios.TCSANOW, attrs)

    def send_packet(self, command: int, value: int):
        """Constructs and writes a 4-byte Sabertooth packet with 7-bit checksum."""
        value = max(0, min(127, int(value)))
        checksum = (self.address + command + value) & 0x7F
        packet = bytes([self.address, command, value, checksum])

        with self.lock:
            if self.fd is not None:
                os.write(self.fd, packet)

    def set_motor(self, motor: int, speed: int):
        """
        Sets motor speed from -127 (full reverse) to +127 (full forward).
        motor: 1 or 2
        """
        speed = max(-127, min(127, int(speed)))
        if motor == 1:
            cmd = self.CMD_M1_FORWARD if speed >= 0 else self.CMD_M1_REVERSE
        elif motor == 2:
            cmd = self.CMD_M2_FORWARD if speed >= 0 else self.CMD_M2_REVERSE
        else:
            return

        self.send_packet(cmd, abs(speed))

    def stop_all(self):
        self.set_motor(1, 0)
        self.set_motor(2, 0)

    def close(self):
        if self.fd is not None:
            self.stop_all()
            os.close(self.fd)
            self.fd = None


# Initialize hardware interface
try:
    sabertooth = PurePythonSabertooth(UART_DEVICE, SABERTOOTH_ADDR)
    uart_status = f"Connected to {UART_DEVICE}"
except OSError as e:
    sabertooth = None
    uart_status = f"UART Error ({UART_DEVICE}): {e}"

# Shared state for safety watchdog
state = {"m1": 0, "m2": 0, "last_update": time.monotonic()}
state_lock = threading.Lock()


def safety_watchdog():
    """Stops motors if no command is received within WATCHDOG_TIMEOUT."""
    while True:
        time.sleep(0.1)
        if sabertooth is None:
            continue
        with state_lock:
            elapsed = time.monotonic() - state["last_update"]
            if elapsed > WATCHDOG_TIMEOUT and (state["m1"] != 0 or state["m2"] != 0):
                state["m1"] = 0
                state["m2"] = 0
                sabertooth.stop_all()


threading.Thread(target=safety_watchdog, daemon=True).start()


@app.route("/")
def index():
    return render_template("index.html", uart_status=uart_status)


@app.route("/api/drive", methods=["POST"])
def drive():
    data = request.get_json(silent=True) or {}
    m1 = max(-127, min(127, int(data.get("m1", 0))))
    m2 = max(-127, min(127, int(data.get("m2", 0))))

    with state_lock:
        state["m1"] = m1
        state["m2"] = m2
        state["last_update"] = time.monotonic()

    if sabertooth:
        sabertooth.set_motor(1, m1)
        sabertooth.set_motor(2, m2)

    return jsonify({"status": "ok", "m1": m1, "m2": m2})


@app.route("/api/stop", methods=["POST"])
def emergency_stop():
    with state_lock:
        state["m1"] = 0
        state["m2"] = 0
        state["last_update"] = time.monotonic()

    if sabertooth:
        sabertooth.stop_all()

    return jsonify({"status": "stopped", "m1": 0, "m2": 0})


if __name__ == "__main__":
    try:
        app.run(host="0.0.0.0", port=5000, debug=False)
    finally:
        if sabertooth:
            sabertooth.close()
