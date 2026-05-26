"""
Rohde & Schwarz NGE100 Power Supply - VISA Connection Module

Communicates with the R&S NGE100 via pyvisa (USB TMC, LAN/TCP-IP, etc.).
Requires pyvisa and a VISA backend — either NI-VISA or pyvisa-py.

Presents the same public API as NGE100Connection so NGE100Controller and
NGE100Channel/NGE100Protection work identically regardless of transport.

Date: 2026-05-04
"""

import threading
from typing import Optional, List, Tuple

try:
    import pyvisa
    _PYVISA_AVAILABLE = True
except ImportError:
    _PYVISA_AVAILABLE = False


class NGE100VisaConnection:
    """
    VISA-based connection to the R&S NGE100 series power supply.

    Supports any VISA transport the installed backend provides:
      USB TMC  →  USB0::0x0AAD::<pid>::<serial>::INSTR
      LAN      →  TCPIP0::<ip>::INSTR  (requires NGE-K101 option)
      GPIB     →  GPIB0::<addr>::INSTR  (via USB-GPIB adapter)

    Unlike the serial (VCP) connection, VISA handles framing and
    synchronisation internally, so no manual sleep delays are needed.
    """

    RS_USB_VID = "0x0AAD"
    RS_MODELS  = ["NGE100", "NGE102", "NGE103"]

    def __init__(self, resource_string: Optional[str] = None,
                 timeout_ms: int = 3000):
        """
        Args:
            resource_string: VISA resource string, e.g.
                             'USB0::0x0AAD::0x0197::12345::INSTR'.
                             If None, call discover_devices() then connect().
            timeout_ms: I/O timeout in milliseconds (default 3 000).
        """
        if not _PYVISA_AVAILABLE:
            raise ImportError(
                "pyvisa is not installed. Run: pip install pyvisa pyvisa-py"
            )

        self._resource_string = resource_string
        self._timeout_ms = timeout_ms
        self._rm = None
        self._inst = None
        self._connected = False
        self._idn_string: Optional[str] = None
        self._lock = threading.Lock()

    # =========================================================================
    # Properties  (same names as NGE100Connection)
    # =========================================================================

    @property
    def is_connected(self) -> bool:
        return self._connected

    @property
    def idn(self) -> Optional[str]:
        return self._idn_string

    @property
    def port(self) -> Optional[str]:
        """Returns the VISA resource string (named 'port' for API compatibility)."""
        return self._resource_string

    # =========================================================================
    # Discovery
    # =========================================================================

    @staticmethod
    def is_available() -> bool:
        """Return True if pyvisa is installed."""
        return _PYVISA_AVAILABLE

    def list_resources(self) -> List[str]:
        """
        Return all VISA resource strings visible to the backend.

        Does NOT query each instrument — use discover_devices() for that.
        """
        rm = pyvisa.ResourceManager()
        try:
            return list(rm.list_resources())
        finally:
            rm.close()

    def discover_devices(self, filter_rs: bool = True) -> List[Tuple[str, str]]:
        """
        Scan VISA resources for R&S NGE100 instruments.

        Queries *IDN? on every resource; slow if many instruments are present.

        Args:
            filter_rs: If True, return only R&S NGE instruments.

        Returns:
            List of (resource_string, idn_string) tuples.
        """
        found = []
        try:
            rm = pyvisa.ResourceManager()
            resources = rm.list_resources()

            for res_str in resources:
                print(f"  Trying: {res_str}...", end=" ", flush=True)
                try:
                    inst = rm.open_resource(res_str)
                    inst.timeout = 500
                    inst.read_termination  = "\n"
                    inst.write_termination = "\n"
                    idn = inst.query("*IDN?").strip()
                    inst.close()

                    if not idn:
                        print("No response")
                        continue

                    print(f"OK  {idn[:60]}")

                    if filter_rs:
                        for model in NGE100VisaConnection.RS_MODELS:
                            if model.upper() in idn.upper():
                                found.append((res_str, idn))
                                print(f"   -> R&S {model} found.")
                                break
                    else:
                        found.append((res_str, idn))

                except Exception as e:
                    print(f"ERROR: {e}")

            rm.close()
        except Exception as e:
            print(f"VISA discovery error: {e}")

        return found

    # =========================================================================
    # Connect / Disconnect
    # =========================================================================

    def connect(self, resource_string: Optional[str] = None) -> bool:
        """
        Open a VISA session and verify the instrument responds.

        Args:
            resource_string: VISA resource string; overrides __init__ value.

        Returns:
            True on success, False on failure.
        """
        if resource_string:
            self._resource_string = resource_string

        if not self._resource_string:
            print("Error: No VISA resource string specified")
            return False

        try:
            self._rm   = pyvisa.ResourceManager()
            self._inst = self._rm.open_resource(self._resource_string)
            self._inst.timeout           = self._timeout_ms
            self._inst.read_termination  = "\n"
            self._inst.write_termination = "\n"

            self._idn_string = self._inst.query("*IDN?").strip()

            if self._idn_string:
                self._connected = True
                print(f"Connected via VISA to: {self._idn_string}")
                return True
            else:
                print("Error: No response from instrument")
                self._inst.close()
                self._inst = None
                return False

        except Exception as e:
            print(f"VISA connection error: {e}")
            self._connected = False
            return False

    def disconnect(self) -> None:
        """Send SYST:LOC, close the VISA session, and release the resource manager."""
        with self._lock:
            if self._inst:
                try:
                    self._inst.write("SYST:LOC")
                except Exception:
                    pass
                try:
                    self._inst.close()
                except Exception:
                    pass
                self._inst = None
            if self._rm:
                try:
                    self._rm.close()
                except Exception:
                    pass
                self._rm = None
            self._connected = False
            self._idn_string = None
        print("Disconnected from VISA instrument")

    # =========================================================================
    # SCPI Communication
    # =========================================================================

    def write(self, command: str, sync: bool = False) -> bool:
        """
        Send a SCPI command (no response expected).

        Args:
            command: SCPI command string.
            sync: If True, poll *OPC? to confirm completion.
        """
        with self._lock:
            if not self._connected or not self._inst:
                print("Error: Not connected to instrument")
                return False
            try:
                self._inst.write(command)
                if sync:
                    self._inst.query("*OPC?")
                return True
            except Exception as e:
                print(f"VISA write error: {e}")
                return False

    def query(self, command: str, retries: int = 1) -> Optional[str]:
        """
        Send a SCPI query and return the response.

        Args:
            command: SCPI query string (should end with '?').
            retries: Number of additional attempts on empty/error response.
        """
        with self._lock:
            if not self._connected or not self._inst:
                print("Error: Not connected to instrument")
                return None

            for attempt in range(1 + retries):
                try:
                    response = self._inst.query(command).strip()
                    if response:
                        return response
                except Exception as e:
                    if attempt >= retries:
                        print(f"VISA query error: {e}")
                        return None

        return None

    # =========================================================================
    # IEEE 488.2 Common Commands  (same names as NGE100Connection)
    # =========================================================================

    def reset(self) -> bool:
        return self.write("*RST")

    def clear_status(self) -> bool:
        return self.write("*CLS")

    def wait_for_operation_complete(self) -> bool:
        return self.query("*OPC?") == "1"

    def get_error(self) -> Optional[str]:
        return self.query("SYST:ERR?")

    def set_remote(self) -> bool:
        return self.write("SYST:REM")

    def set_local(self) -> bool:
        return self.write("SYST:LOC")

    def beep(self) -> bool:
        return self.write("SYST:BEEP")

    # =========================================================================
    # Context Manager
    # =========================================================================

    def __enter__(self):
        if self._resource_string and not self._connected:
            self.connect()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.disconnect()
        return False

    def close(self) -> None:
        self.disconnect()

    def __del__(self):
        if self._inst is not None:
            try:
                self.close()
            except Exception:
                pass


# =============================================================================
# Module Test
# =============================================================================
if __name__ == "__main__":
    if not NGE100VisaConnection.is_available():
        print("pyvisa is not installed. Run: pip install pyvisa pyvisa-py")
        raise SystemExit(1)

    print("=" * 60)
    print("NGE100 VISA Connection Module - Evaluation Mode")
    print("=" * 60)

    conn = NGE100VisaConnection()

    print("\n--- All VISA Resources ---")
    for r in conn.list_resources():
        print(f"  {r}")

    print("\n--- Discovering R&S NGE Devices ---")
    devices = conn.discover_devices()

    if devices:
        resource, idn = devices[0]
        print(f"\nConnecting to: {resource}")
        if conn.connect(resource):
            print(f"IDN  : {conn.idn}")
            print(f"OPC? : {conn.query('*OPC?')}")
            print(f"ERR? : {conn.get_error()}")
        conn.close()
    else:
        print("No R&S NGE devices found via VISA.")

    print("\n" + "=" * 60)
    print("Evaluation complete.")
