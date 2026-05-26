"""
Rohde & Schwarz NGE100 Power Supply - Connection Module

Handles serial communication with the R&S NGE100 over USB VCP (Virtual COM Port).
Provides device discovery, connection management, and low-level SCPI communication.

Date: 2026-05-04
"""

import serial
import serial.tools.list_ports
from typing import Optional, List, Tuple
import threading
import time


class NGE100Connection:
    """
    Manages serial (USB VCP) connection to the R&S NGE100 power supply.

    Handles:
    - COM port discovery and listing
    - Connection establishment and teardown
    - Low-level SCPI command sending and querying
    """

    RS_USB_VID = 0x0AAD          # Rohde & Schwarz USB Vendor ID
    RS_MODELS = ["NGE100", "NGE102", "NGE103"]

    DEFAULT_BAUDRATE = 9600
    DEFAULT_TIMEOUT = 2          # seconds

    def __init__(self, port: Optional[str] = None,
                 baudrate: int = DEFAULT_BAUDRATE,
                 timeout: float = DEFAULT_TIMEOUT):
        """
        Args:
            port: COM port (e.g. 'COM3'). If None, call discover_devices() then connect().
            baudrate: Serial baud rate (default 9600 for USB VCP).
            timeout: Read timeout in seconds.
        """
        self._port = port
        self._baudrate = baudrate
        self._timeout = timeout
        self._serial: Optional[serial.Serial] = None
        self._connected = False
        self._idn_string: Optional[str] = None
        self._lock = threading.Lock()

    # =========================================================================
    # Properties
    # =========================================================================

    @property
    def is_connected(self) -> bool:
        return self._connected

    @property
    def idn(self) -> Optional[str]:
        return self._idn_string

    @property
    def port(self) -> Optional[str]:
        return self._port

    # =========================================================================
    # Discovery
    # =========================================================================

    def list_com_ports(self) -> List[str]:
        """List all available COM ports."""
        ports = serial.tools.list_ports.comports()
        port_list = [p.device for p in ports]
        print(f"Found {len(port_list)} COM port(s): {port_list}")
        return port_list

    def discover_devices(self, filter_rs: bool = True) -> List[Tuple[str, str]]:
        """
        Scan COM ports for R&S NGE100 instruments.

        Skips Bluetooth ports and optionally filters by R&S USB Vendor ID.

        Args:
            filter_rs: If True, only return R&S NGE devices.

        Returns:
            List of (port_name, idn_string) tuples.
        """
        devices = []
        ports = serial.tools.list_ports.comports()

        for p in ports:
            port_name = p.device
            hwid = (p.hwid or "").upper()

            if "BTHENUM" in hwid:
                print(f"  Skipping: {port_name} (Bluetooth)")
                continue

            if filter_rs and p.vid is not None and p.vid != self.RS_USB_VID:
                print(f"  Skipping: {port_name} (VID {p.vid:#06x} != R&S)")
                continue

            print(f"  Trying: {port_name}...", end=" ")
            try:
                ser = serial.Serial(
                    port=port_name,
                    baudrate=self._baudrate,
                    bytesize=serial.EIGHTBITS,
                    parity=serial.PARITY_NONE,
                    stopbits=serial.STOPBITS_ONE,
                    timeout=0.5,
                    write_timeout=0.5,
                )
                time.sleep(0.1)
                ser.reset_input_buffer()
                ser.write(b"*IDN?\n")
                time.sleep(0.3)
                response = ser.readline().decode('ascii', errors='ignore').strip()
                ser.close()

                if not response:
                    print("No response - skipping")
                    continue

                print(f"OK - {response[:60]}")

                if filter_rs:
                    for model in self.RS_MODELS:
                        if model.upper() in response.upper():
                            devices.append((port_name, response))
                            print(f"   -> R&S {model} found.")
                            break
                else:
                    devices.append((port_name, response))

            except Exception as e:
                print(f"ERROR: {e} - skipping")

        return devices

    # =========================================================================
    # Connect / Disconnect
    # =========================================================================

    def connect(self, port: Optional[str] = None) -> bool:
        """
        Open the serial port and verify the instrument responds.

        Args:
            port: COM port string; overrides the one set in __init__ if provided.

        Returns:
            True if connection successful, False otherwise.
        """
        if port:
            self._port = port

        if not self._port:
            print("Error: No COM port specified")
            return False

        try:
            self._serial = serial.Serial(
                port=self._port,
                baudrate=self._baudrate,
                bytesize=serial.EIGHTBITS,
                parity=serial.PARITY_NONE,
                stopbits=serial.STOPBITS_ONE,
                timeout=self._timeout,
            )
            time.sleep(0.2)
            self._serial.reset_input_buffer()

            self._idn_string = self.query("*IDN?")

            if self._idn_string:
                self._connected = True
                print(f"Connected to: {self._idn_string}")
                return True
            else:
                print("Error: No response from instrument")
                self._serial.close()
                self._serial = None
                return False

        except Exception as e:
            print(f"Connection error: {e}")
            self._connected = False
            return False

    def disconnect(self) -> None:
        """Release the instrument to local control and close the port."""
        with self._lock:
            if self._serial and self._serial.is_open:
                try:
                    self._serial.write(b"SYST:LOC\n")
                    time.sleep(0.05)
                except Exception:
                    pass
                try:
                    self._serial.close()
                except Exception:
                    pass
            self._serial = None
            self._connected = False
            self._idn_string = None
        print("Disconnected from instrument")

    # =========================================================================
    # SCPI Communication
    # =========================================================================

    def write(self, command: str, sync: bool = False) -> bool:
        """
        Send a SCPI command (no response expected).

        Args:
            command: SCPI command string.
            sync: If True, wait for *OPC? to confirm completion.

        Returns:
            True if successful, False otherwise.
        """
        with self._lock:
            if not self._connected or not self._serial:
                print("Error: Not connected to instrument")
                return False

            try:
                self._serial.write((command + "\n").encode('ascii'))
                time.sleep(0.05)
                if sync:
                    self._sync_locked()
                return True
            except Exception as e:
                print(f"Write error: {e}")
                return False

    def _sync_locked(self) -> None:
        """Wait for *OPC?. Must be called while _lock is already held."""
        try:
            time.sleep(0.05)
            self._serial.reset_input_buffer()
            self._serial.write(b"*OPC?\n")
            time.sleep(0.1)
            self._serial.readline()
        except Exception:
            pass

    def query(self, command: str, retries: int = 1) -> Optional[str]:
        """
        Send a SCPI query and return the response.

        Args:
            command: SCPI query string (should end with '?').
            retries: Number of additional attempts on empty response.

        Returns:
            Response string, or None on error.
        """
        with self._lock:
            if not self._serial:
                print("Error: Not connected to instrument")
                return None

            for attempt in range(1 + retries):
                try:
                    self._serial.reset_input_buffer()
                    time.sleep(0.05)
                    self._serial.write((command + "\n").encode('ascii'))
                    time.sleep(0.15)
                    response = self._serial.readline().decode('ascii', errors='ignore').strip()
                    if response:
                        return response
                    if attempt < retries:
                        time.sleep(0.3)
                except Exception as e:
                    print(f"Query error: {e}")
                    return None

        return None

    # =========================================================================
    # IEEE 488.2 Common Commands
    # =========================================================================

    def reset(self) -> bool:
        """Reset the instrument to factory defaults (*RST)."""
        return self.write("*RST")

    def clear_status(self) -> bool:
        """Clear all status registers and the error queue (*CLS)."""
        return self.write("*CLS")

    def wait_for_operation_complete(self) -> bool:
        """Block until all pending operations finish (*OPC?)."""
        response = self.query("*OPC?")
        return response == "1"

    def get_error(self) -> Optional[str]:
        """Query the error queue (SYST:ERR?)."""
        return self.query("SYST:ERR?")

    def set_remote(self) -> bool:
        """Lock the front panel (SYST:REM)."""
        return self.write("SYST:REM")

    def set_local(self) -> bool:
        """Unlock the front panel (SYST:LOC)."""
        return self.write("SYST:LOC")

    def beep(self) -> bool:
        """Emit a single beep from the instrument."""
        return self.write("SYST:BEEP")

    # =========================================================================
    # Context Manager
    # =========================================================================

    def __enter__(self):
        if self._port and not self._connected:
            self.connect()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.disconnect()
        return False

    def close(self) -> None:
        self.disconnect()

    def __del__(self):
        if self._serial is not None:
            try:
                self.close()
            except Exception:
                pass


# =============================================================================
# Module Test
# =============================================================================
if __name__ == "__main__":
    print("=" * 60)
    print("NGE100 Connection Module - Evaluation Mode")
    print("=" * 60)

    conn = NGE100Connection()

    print("\n--- Listing COM Ports ---")
    conn.list_com_ports()

    print("\n--- Discovering R&S NGE Devices ---")
    devices = conn.discover_devices()

    if devices:
        port = devices[0][0]
        print(f"\nFound device on: {port}")

        if conn.connect(port):
            print(f"IDN: {conn.idn}")

            opc = conn.query("*OPC?")
            print(f"*OPC? -> {opc}")

            err = conn.get_error()
            print(f"SYST:ERR? -> {err}")

        conn.close()
    else:
        print("No R&S NGE devices found.")

    print("\n" + "=" * 60)
    print("Evaluation complete.")
