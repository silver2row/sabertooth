import os
import termios
import threading
import time
from flask import Flask, render_template, request, jsonify

# --- Configuration ---
UART_DEVICE = "/dev/serial0"  # Change to /dev/ttyAMA0, /dev/ttyS0, or /dev/ttyUSB0 as needed
BAUD_RATE = termios.B9600
SABERTOOTH_ADDR = 128         # Default address when DIP switches 4, 5, 6 are ON
WATCHDOG_TIMEOUT = 0.6        # Seconds before auto-stop if no commands arrive

app = Flask(__name__)


class PurePythonSabertooth:
    """Pure Python 3 Linux UART driver for Sabertooth 2x12 (Packetized Serial)."""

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
        self.fd = os.open(self.device, os.O_RDWR | os.O_NOCTTY | os.O_NDELAY)
        attrs = termios.tcgetattr(self.fd)

        attrs[0] = 0  # iflag: raw input
        attrs[1] = 0  # oflag: raw output
        attrs[2] = termios.CS8 | termios.CREAD | termios.CLOCAL  # 8N1
        attrs[3] = 0  # lflag: non-canonical
        attrs[4] = BAUD_RATE
        attrs[5] = BAUD_RATE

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
        """Sets individual motor speed from -127 to +127."""
        speed = max(-127, min(127, int(speed)))
        if motor == 1:
            cmd = self.CMD_M1_FORWARD if speed >= 0 else self.CMD_M1_REVERSE
        elif motor == 2:
            cmd = self.CMD_M2_FORWARD if speed >= 0 else self.CMD_M2_REVERSE
        else:
            return
        self.send_packet(cmd, abs(speed))

    def drive_mixed(self, throttle: float, turn: float) -> tuple[int, int]:
        """
        Mixes normalized throttle (-1.0 to 1.0) and turn (-1.0 to 1.0)
        into differential left (M1) and right (M2) speeds (-127 to +127).
        """
        throttle = max(-1.0, min(1.0, float(throttle)))
        turn = max(-1.0, min(1.0, float(turn)))

        left = throttle + turn
        right = throttle - turn

        # Normalize proportionally if combined magnitude exceeds 1.0
        max_mag = max(abs(left), abs(right), 1.0)
        left /= max_mag
        right /= max_mag

        m1 = int(round(left * 127))
        m2 = int(round(right * 127))

        self.set_motor(1, m1)
        self.set_motor(2, m2)
        return m1, m2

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
    """Stops motors if no command arrives within WATCHDOG_TIMEOUT."""
    while True:
        time.sleep(0.05)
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
    return render_template("index_one.html", uart_status=uart_status)


@app.route("/api/drive", methods=["POST"])
def drive():
    data = request.get_json(silent=True) or {}
    throttle = float(data.get("y", 0.0))
    turn = float(data.get("x", 0.0))

    if sabertooth:
        m1, m2 = sabertooth.drive_mixed(throttle, turn)
    else:
        # Compute values for UI telemetry even if UART is disconnected
        left = throttle + turn
        right = throttle - turn
        max_mag = max(abs(left), abs(right), 1.0)
        m1 = int(round((left / max_mag) * 127))
        m2 = int(round((right / max_mag) * 127))

    with state_lock:
        state["m1"] = m1
        state["m2"] = m2
        state["last_update"] = time.monotonic()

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
