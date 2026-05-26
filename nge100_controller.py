"""
Rohde & Schwarz NGE100 Power Supply - Main Controller Module

Provides a unified, high-level API for controlling the R&S NGE100 series
power supplies (NGE102: 2-channel, NGE103: 3-channel).

Supports both transport layers:
  - Serial / USB VCP  via NGE100Connection    (nge100_connection.py)
  - VISA (USB TMC, LAN, …) via NGE100VisaConnection (nge100_visa_connection.py)

Pass a pre-built connection object via the `connection` parameter, or let the
controller create a serial connection from `port` / `baudrate` / `timeout`.

Basic usage (serial):
    ps = NGE100Controller()
    if ps.connect('COM3'):
        ps.apply(1, 5.0, 1.0)
        ps.output_on(1)
        print(ps.measure_voltage(1))
        ps.disconnect()

Basic usage (VISA):
    from nge100_visa_connection import NGE100VisaConnection
    conn = NGE100VisaConnection('USB0::0x0AAD::0x0197::12345::INSTR')
    conn.connect()
    ps = NGE100Controller(connection=conn)
    ps.output_on(1)

Context-manager usage:
    with NGE100Controller('COM3') as ps:
        ps.apply(1, 12.0, 0.5)
        ps.output_on(1)

Date: 2026-05-04
"""

from typing import Optional, List, Tuple

from nge100_connection import NGE100Connection
from nge100_channel import NGE100Channel
from nge100_protection import NGE100Protection


class NGE100Controller:
    """
    Unified controller for the R&S NGE100 series DC power supply.

    All channel-specific methods accept a `channel` argument (1, 2, or 3).
    Channel 3 is only valid on the NGE103 model.
    """

    def __init__(self, port: Optional[str] = None,
                 baudrate: int = 9600,
                 timeout: float = 2.0,
                 connection=None):
        """
        Args:
            port:       COM port string (e.g. 'COM3'). Ignored when `connection`
                        is supplied.
            baudrate:   Serial baud rate (default 9600 for USB VCP).
            timeout:    Read timeout in seconds.
            connection: Pre-built connection object (NGE100Connection or
                        NGE100VisaConnection). When provided, `port`, `baudrate`,
                        and `timeout` are ignored and connect() must already have
                        been called on the object.
        """
        if connection is not None:
            self._connection = connection
        else:
            self._connection = NGE100Connection(port, baudrate, timeout)
        self._channel: Optional[NGE100Channel] = None
        self._protection: Optional[NGE100Protection] = None
        self._num_channels: int = 0   # set after connect from IDN string

    # =========================================================================
    # Properties
    # =========================================================================

    @property
    def is_connected(self) -> bool:
        return self._connection.is_connected

    @property
    def idn(self) -> Optional[str]:
        return self._connection.idn

    @property
    def num_channels(self) -> int:
        """Number of output channels detected from IDN (2 or 3; 0 if not connected)."""
        return self._num_channels

    @property
    def connection(self) -> NGE100Connection:
        return self._connection

    @property
    def channel(self) -> Optional[NGE100Channel]:
        return self._channel

    @property
    def protection(self) -> Optional[NGE100Protection]:
        return self._protection

    # =========================================================================
    # Connection Management
    # =========================================================================

    def discover_devices(self) -> List[Tuple[str, str]]:
        """Scan COM ports and return a list of (port, idn) for R&S NGE devices."""
        return self._connection.discover_devices()

    def connect(self, port: Optional[str] = None) -> bool:
        """
        Connect to the instrument.

        If a pre-built connection was supplied to __init__ and is already
        connected, this method just wires up the channel/protection helpers
        without opening a new serial session.

        Args:
            port: COM port or VISA resource string. Ignored when the
                  controller was constructed with a pre-built connection.

        Returns:
            True on success, False on failure.
        """
        if self._connection.is_connected or self._connection.connect(port):
            self._channel = NGE100Channel(self._connection)
            self._protection = NGE100Protection(self._connection)
            self._num_channels = self._detect_num_channels()
            return True
        return False

    def auto_connect(self) -> bool:
        """Auto-discover and connect to the first available R&S NGE device."""
        devices = self.discover_devices()
        if devices:
            port, idn = devices[0]
            print(f"Auto-connecting to: {idn}")
            return self.connect(port)
        print("No R&S NGE devices found.")
        return False

    def disconnect(self) -> None:
        """Release the instrument to local control and close the serial port."""
        self._connection.disconnect()
        self._channel = None
        self._protection = None
        self._num_channels = 0

    def reset(self) -> bool:
        """Reset the instrument to factory defaults (*RST)."""
        return self._connection.reset()

    def _detect_num_channels(self) -> int:
        """Infer the channel count from the IDN string."""
        idn = self._connection.idn or ""
        if "NGE103" in idn.upper():
            return 3
        if "NGE102" in idn.upper():
            return 2
        return 2  # safe default for unknown NGE100 variant

    # =========================================================================
    # Voltage / Current / Apply
    # =========================================================================

    def set_voltage(self, channel: int, voltage: float) -> bool:
        """
        Set the output voltage setpoint.

        Args:
            channel: Output channel (1, 2, or 3).
            voltage: Target voltage in volts (0 to 32 V).
        """
        return self._channel.set_voltage(channel, voltage) if self._channel else False

    def get_voltage_setpoint(self, channel: int) -> Optional[float]:
        """Query the programmed voltage setpoint in volts."""
        return self._channel.get_voltage_setpoint(channel) if self._channel else None

    def set_current(self, channel: int, current: float) -> bool:
        """
        Set the output current limit.

        Args:
            channel: Output channel (1, 2, or 3).
            current: Current limit in amperes (0 to 3 A).
        """
        return self._channel.set_current(channel, current) if self._channel else False

    def get_current_setpoint(self, channel: int) -> Optional[float]:
        """Query the programmed current limit in amperes."""
        return self._channel.get_current_setpoint(channel) if self._channel else None

    def apply(self, channel: int, voltage: float, current: float) -> bool:
        """
        Set voltage and current simultaneously.

        Args:
            channel: Output channel (1, 2, or 3).
            voltage: Voltage in volts.
            current: Current limit in amperes.
        """
        return self._channel.apply(channel, voltage, current) if self._channel else False

    # =========================================================================
    # Output Control
    # =========================================================================

    def output_on(self, channel: int) -> bool:
        """Enable the output on the specified channel."""
        return self._channel.output_on(channel) if self._channel else False

    def output_off(self, channel: int) -> bool:
        """Disable the output on the specified channel."""
        return self._channel.output_off(channel) if self._channel else False

    def is_output_on(self, channel: int) -> bool:
        """Return True if the channel output is currently enabled."""
        return self._channel.is_output_on(channel) if self._channel else False

    def master_output_on(self) -> bool:
        """
        Enable the master output switch.

        All channels that have been armed with select_channel(..., True) will
        become active simultaneously.
        """
        return self._connection.write("OUTP:GEN ON")

    def master_output_off(self) -> bool:
        """Disable the master output switch (turns off all active channels)."""
        return self._connection.write("OUTP:GEN OFF")

    def select_channel(self, channel: int, selected: bool) -> bool:
        """
        Arm or disarm a channel for the master output switch.

        Args:
            channel: Channel number (1, 2, or 3).
            selected: True to arm, False to disarm.
        """
        return self._channel.set_channel_selected(channel, selected) if self._channel else False

    def all_outputs_on(self) -> bool:
        """
        Convenience: arm all channels and enable the master output.

        Equivalent to:
            select_channel(1, True), select_channel(2, True), master_output_on()
        """
        if not self._channel:
            return False
        for ch in range(1, self._num_channels + 1):
            self._channel.set_channel_selected(ch, True)
        return self.master_output_on()

    def all_outputs_off(self) -> bool:
        """Convenience: disable the master output (all channels off)."""
        return self.master_output_off()

    # =========================================================================
    # Measurements
    # =========================================================================

    def measure_voltage(self, channel: int) -> Optional[float]:
        """Return the measured output voltage in volts."""
        return self._channel.measure_voltage(channel) if self._channel else None

    def measure_current(self, channel: int) -> Optional[float]:
        """Return the measured output current in amperes."""
        return self._channel.measure_current(channel) if self._channel else None

    def measure_power(self, channel: int) -> Optional[float]:
        """Return the measured output power in watts."""
        return self._channel.measure_power(channel) if self._channel else None

    def measure_all(self, channel: int) -> dict:
        """
        Return measured voltage, current, and power for a channel.

        Returns:
            dict with keys 'voltage' (V), 'current' (A), 'power' (W).
        """
        if self._channel:
            return self._channel.measure_all(channel)
        return {'voltage': None, 'current': None, 'power': None}

    # =========================================================================
    # OVP Shortcuts
    # =========================================================================

    def set_ovp(self, channel: int, voltage: float, enabled: bool = True) -> bool:
        """
        Configure OVP level and optionally enable it.

        Args:
            channel: Channel number.
            voltage: OVP threshold in volts.
            enabled: Whether to enable OVP (default True).
        """
        if not self._protection:
            return False
        self._protection.set_ovp_level(channel, voltage)
        return self._protection.set_ovp_state(channel, enabled)

    def clear_ovp(self, channel: int) -> bool:
        """Reset the OVP trip state for the channel."""
        return self._protection.clear_ovp(channel) if self._protection else False

    def is_ovp_tripped(self, channel: int) -> Optional[bool]:
        """Return True if OVP has tripped on the channel."""
        return self._protection.is_ovp_tripped(channel) if self._protection else None

    # =========================================================================
    # OPP Shortcuts
    # =========================================================================

    def set_opp(self, channel: int, power: float, enabled: bool = True) -> bool:
        """
        Configure OPP level and optionally enable it.

        Args:
            channel: Channel number.
            power: OPP threshold in watts.
            enabled: Whether to enable OPP (default True).
        """
        if not self._protection:
            return False
        self._protection.set_opp_level(channel, power)
        return self._protection.set_opp_state(channel, enabled)

    def clear_opp(self, channel: int) -> bool:
        """Reset the OPP trip state for the channel."""
        return self._protection.clear_opp(channel) if self._protection else False

    def is_opp_tripped(self, channel: int) -> Optional[bool]:
        """Return True if OPP has tripped on the channel."""
        return self._protection.is_opp_tripped(channel) if self._protection else None

    # =========================================================================
    # Fuse Shortcuts
    # =========================================================================

    def set_fuse(self, channel: int, enabled: bool, delay_ms: Optional[float] = None) -> bool:
        """
        Enable or disable the electronic fuse, optionally setting the delay.

        Args:
            channel: Channel number.
            enabled: True to enable the fuse.
            delay_ms: Optional trip delay in milliseconds (0 to 10 000).
        """
        if not self._protection:
            return False
        if delay_ms is not None:
            self._protection.set_fuse_delay(channel, delay_ms)
        return self._protection.set_fuse_state(channel, enabled)

    def is_fuse_tripped(self, channel: int) -> Optional[bool]:
        """Return True if the fuse has tripped on the channel."""
        return self._protection.is_fuse_tripped(channel) if self._protection else None

    # =========================================================================
    # EasyRamp Shortcuts
    # =========================================================================

    def set_easyramp(self, channel: int, duration_ms: float, enabled: bool = True) -> bool:
        """
        Configure the EasyRamp soft-start for a channel.

        Args:
            channel: Channel number.
            duration_ms: Ramp duration in milliseconds (10 to 10 000 ms).
            enabled: Whether to enable EasyRamp (default True).
        """
        if not self._channel:
            return False
        self._channel.set_easyramp_duration(channel, duration_ms)
        return self._channel.set_easyramp_state(channel, enabled)

    # =========================================================================
    # Status
    # =========================================================================

    def get_status(self) -> dict:
        """
        Return a dictionary summarising the full instrument state.

        Returns:
            dict with 'connected', 'idn', 'num_channels', and per-channel
            'channels' sub-dict containing setpoints, measurements, output
            state, and protection status.
        """
        status: dict = {
            'connected':    self.is_connected,
            'idn':          self.idn,
            'num_channels': self._num_channels,
        }

        if not self.is_connected:
            return status

        status['channels'] = {}
        for ch in range(1, self._num_channels + 1):
            ch_status: dict = {}

            # Setpoints
            ch_status['voltage_set'] = self.get_voltage_setpoint(ch)
            ch_status['current_set'] = self.get_current_setpoint(ch)

            # Output state
            ch_status['output_on'] = self.is_output_on(ch)

            # Measurements
            meas = self.measure_all(ch)
            ch_status['measured_voltage'] = meas['voltage']
            ch_status['measured_current'] = meas['current']
            ch_status['measured_power']   = meas['power']

            # Protection
            if self._protection:
                ch_status['protection'] = self._protection.get_protection_status(ch)

            status['channels'][ch] = ch_status

        return status

    def print_status(self) -> None:
        """Print a formatted instrument status summary to stdout."""
        status = self.get_status()

        print("\n" + "=" * 55)
        print("R&S NGE100 Status")
        print("=" * 55)
        print(f"Connected    : {status['connected']}")

        if not status['connected']:
            print("=" * 55)
            return

        print(f"IDN          : {status['idn']}")
        print(f"Channels     : {status['num_channels']}")

        for ch, ch_st in status.get('channels', {}).items():
            print(f"\n--- Channel {ch} ---")
            print(f"  Output     : {'ON' if ch_st['output_on'] else 'OFF'}")
            print(f"  Set V      : {ch_st['voltage_set']} V")
            print(f"  Set I      : {ch_st['current_set']} A")
            print(f"  Meas V     : {ch_st['measured_voltage']} V")
            print(f"  Meas I     : {ch_st['measured_current']} A")
            print(f"  Meas P     : {ch_st['measured_power']} W")
            prot = ch_st.get('protection', {})
            if prot:
                ovp_str = (f"{'ON' if prot['ovp_enabled'] else 'OFF'} "
                           f"@ {prot['ovp_level']} V "
                           f"({'tripped' if prot['ovp_tripped'] else 'OK'})")
                opp_str = (f"{'ON' if prot['opp_enabled'] else 'OFF'} "
                           f"@ {prot['opp_level']} W "
                           f"({'tripped' if prot['opp_tripped'] else 'OK'})")
                fuse_str = (f"{'ON' if prot['fuse_enabled'] else 'OFF'} "
                            f"delay {prot['fuse_delay_ms']} ms "
                            f"({'tripped' if prot['fuse_tripped'] else 'OK'})")
                print(f"  OVP        : {ovp_str}")
                print(f"  OPP        : {opp_str}")
                print(f"  Fuse       : {fuse_str}")

        print("=" * 55)

    # =========================================================================
    # Context Manager
    # =========================================================================

    def __enter__(self):
        if not self.is_connected:
            self.auto_connect()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.disconnect()
        return False


# =============================================================================
# Module Test
# =============================================================================
if __name__ == "__main__":
    import time

    KNOWN_PORT = 'COM3'

    print("=" * 60)
    print("R&S NGE100 Controller - Evaluation Mode")
    print("=" * 60)

    ps = NGE100Controller()

    print(f"\nConnecting to: {KNOWN_PORT}")

    if ps.connect(KNOWN_PORT):

        # ── Initial status ──────────────────────────────────────────────────
        print("\n--- Initial Status ---")
        ps.print_status()

        # ── Configure CH1: 5 V / 0.5 A ──────────────────────────────────────
        print("\n--- Configure CH1: 5 V, 0.5 A ---")
        ps.apply(1, 5.0, 0.5)
        time.sleep(0.2)

        # ── Set OVP at 5.5 V ────────────────────────────────────────────────
        print("--- Enable OVP @ 5.5 V on CH1 ---")
        ps.set_ovp(1, 5.5)
        time.sleep(0.1)

        # ── Enable output ────────────────────────────────────────────────────
        print("\n--- Enable CH1 Output ---")
        ps.output_on(1)
        time.sleep(1.0)

        # ── Measure ─────────────────────────────────────────────────────────
        meas = ps.measure_all(1)
        print(f"  Measured: {meas['voltage']:.3f} V  "
              f"{meas['current']:.3f} A  "
              f"{meas['power']:.3f} W")

        # ── Configure CH2: 12 V / 1 A (if available) ────────────────────────
        if ps.num_channels >= 2:
            print("\n--- Configure CH2: 12 V, 1 A ---")
            ps.apply(2, 12.0, 1.0)
            ps.output_on(2)
            time.sleep(0.5)
            meas2 = ps.measure_all(2)
            print(f"  Measured: {meas2['voltage']:.3f} V  "
                  f"{meas2['current']:.3f} A  "
                  f"{meas2['power']:.3f} W")

        # ── Final status ─────────────────────────────────────────────────────
        print("\n--- Final Status ---")
        ps.print_status()

        # ── Disable all outputs ──────────────────────────────────────────────
        print("\n--- Disabling all outputs ---")
        ps.output_off(1)
        if ps.num_channels >= 2:
            ps.output_off(2)

        # ── Reset ────────────────────────────────────────────────────────────
        print("\n--- Reset ---")
        ps.reset()
        time.sleep(0.5)

    ps.disconnect()

    print("\n" + "=" * 60)
    print("Evaluation complete.")
