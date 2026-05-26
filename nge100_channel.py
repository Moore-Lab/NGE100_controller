"""
Rohde & Schwarz NGE100 Power Supply - Channel Module

Handles per-channel voltage/current setting, output control, live measurements,
and EasyRamp configuration for the R&S NGE100 series.

The NGE100 uses a "select-then-command" model: each method selects the target
channel via INST:NSEL before issuing the actual SCPI command.

Date: 2026-05-04
"""

from typing import Optional


class NGE100Channel:
    """
    Controls voltage, current, output state, measurements, and EasyRamp
    for a single channel of the R&S NGE100 power supply.

    Specifications (NGE102 / NGE103):
        Voltage range  : 0 V to 32 V (10 mV resolution)
        Current range  : 0 A to 3 A  (1 mA resolution)
        Power range    : 0 W to 32 W
    """

    MAX_VOLTAGE = 32.0
    MIN_VOLTAGE = 0.0
    MAX_CURRENT = 3.0
    MIN_CURRENT = 0.0

    def __init__(self, connection):
        """
        Args:
            connection: NGE100Connection instance.
        """
        self._conn = connection

    # =========================================================================
    # Internal Helper
    # =========================================================================

    def _select(self, channel: int) -> bool:
        """Select the active channel (1, 2, or 3)."""
        return self._conn.write(f"INST:NSEL {channel}")

    # =========================================================================
    # Voltage / Current Setpoints
    # =========================================================================

    def set_voltage(self, channel: int, voltage: float) -> bool:
        """
        Set the output voltage setpoint.

        Args:
            channel: Channel number (1, 2, or 3).
            voltage: Voltage in volts (0 to 32 V).
        """
        if not self._select(channel):
            return False
        return self._conn.write(f"VOLT {voltage:.4f}")

    def get_voltage_setpoint(self, channel: int) -> Optional[float]:
        """Query the programmed voltage setpoint (not the measured value)."""
        if not self._select(channel):
            return None
        response = self._conn.query("VOLT?")
        if response:
            try:
                return float(response)
            except ValueError:
                return None
        return None

    def set_current(self, channel: int, current: float) -> bool:
        """
        Set the output current limit.

        Args:
            channel: Channel number (1, 2, or 3).
            current: Current limit in amperes (0 to 3 A).
        """
        if not self._select(channel):
            return False
        return self._conn.write(f"CURR {current:.4f}")

    def get_current_setpoint(self, channel: int) -> Optional[float]:
        """Query the programmed current limit (not the measured value)."""
        if not self._select(channel):
            return None
        response = self._conn.query("CURR?")
        if response:
            try:
                return float(response)
            except ValueError:
                return None
        return None

    def apply(self, channel: int, voltage: float, current: float) -> bool:
        """
        Set voltage and current limit simultaneously with a single command.

        Args:
            channel: Channel number (1, 2, or 3).
            voltage: Voltage in volts.
            current: Current limit in amperes.
        """
        if not self._select(channel):
            return False
        return self._conn.write(f'APPL "{voltage:.4f},{current:.4f}"')

    def get_apply(self, channel: int) -> Optional[str]:
        """Query the voltage and current setpoints in 'V, A' format."""
        if not self._select(channel):
            return None
        return self._conn.query("APPL?")

    # =========================================================================
    # Output State
    # =========================================================================

    def output_on(self, channel: int) -> bool:
        """Enable the output for the selected channel."""
        if not self._select(channel):
            return False
        return self._conn.write("OUTP ON")

    def output_off(self, channel: int) -> bool:
        """Disable the output for the selected channel."""
        if not self._select(channel):
            return False
        return self._conn.write("OUTP OFF")

    def set_output_state(self, channel: int, enabled: bool) -> bool:
        """Set the output state for the selected channel."""
        if not self._select(channel):
            return False
        return self._conn.write(f"OUTP {'ON' if enabled else 'OFF'}")

    def get_output_state(self, channel: int) -> Optional[bool]:
        """
        Query whether the channel output is currently enabled.

        Returns:
            True if on, False if off, None if query failed.
        """
        if not self._select(channel):
            return None
        response = self._conn.query("OUTP?")
        if response is not None:
            return response.strip() in ("1", "ON")
        return None

    def is_output_on(self, channel: int) -> bool:
        """Return True if the channel output is currently enabled."""
        return self.get_output_state(channel) is True

    # =========================================================================
    # Channel Select (for master output grouping)
    # =========================================================================

    def set_channel_selected(self, channel: int, selected: bool) -> bool:
        """
        Arm or disarm a channel for the master output switch (OUTPut:GENeral).

        When OUTPut:GENeral is turned ON, only channels with OUTPut:SELect ON
        will become active.
        """
        if not self._select(channel):
            return False
        return self._conn.write(f"OUTP:SEL {'ON' if selected else 'OFF'}")

    def get_channel_selected(self, channel: int) -> Optional[bool]:
        """Query whether the channel is armed for the master output switch."""
        if not self._select(channel):
            return None
        response = self._conn.query("OUTP:SEL?")
        if response is not None:
            return response.strip() in ("1", "ON")
        return None

    # =========================================================================
    # Live Measurements
    # =========================================================================

    def measure_voltage(self, channel: int) -> Optional[float]:
        """Measure the actual output voltage in volts."""
        if not self._select(channel):
            return None
        response = self._conn.query("MEAS:VOLT?")
        if response:
            try:
                return float(response)
            except ValueError:
                return None
        return None

    def measure_current(self, channel: int) -> Optional[float]:
        """Measure the actual output current in amperes."""
        if not self._select(channel):
            return None
        response = self._conn.query("MEAS:CURR?")
        if response:
            try:
                return float(response)
            except ValueError:
                return None
        return None

    def measure_power(self, channel: int) -> Optional[float]:
        """Measure the actual output power in watts."""
        if not self._select(channel):
            return None
        response = self._conn.query("MEAS:POW?")
        if response:
            try:
                return float(response)
            except ValueError:
                return None
        return None

    def measure_all(self, channel: int) -> dict:
        """
        Measure voltage, current, and power for a channel.

        Returns:
            dict with keys 'voltage', 'current', 'power' (floats or None).
        """
        return {
            'voltage': self.measure_voltage(channel),
            'current': self.measure_current(channel),
            'power':   self.measure_power(channel),
        }

    # =========================================================================
    # EasyRamp
    # =========================================================================

    def set_easyramp_state(self, channel: int, enabled: bool) -> bool:
        """
        Enable or disable the EasyRamp soft-start function for a channel.

        When enabled, the output voltage ramps up gradually over the configured
        duration instead of stepping immediately to the setpoint.
        """
        if not self._select(channel):
            return False
        return self._conn.write(f"VOLT:RAMP {'ON' if enabled else 'OFF'}")

    def get_easyramp_state(self, channel: int) -> Optional[bool]:
        """Query whether EasyRamp is enabled for the channel."""
        if not self._select(channel):
            return None
        response = self._conn.query("VOLT:RAMP?")
        if response is not None:
            return response.strip().upper() in ("1", "ON")
        return None

    def set_easyramp_duration(self, channel: int, duration_ms: float) -> bool:
        """
        Set the EasyRamp ramp duration.

        Args:
            channel: Channel number.
            duration_ms: Ramp duration in milliseconds (10 ms to 10 000 ms,
                         adjustable in 10 ms steps).
        """
        if not self._select(channel):
            return False
        return self._conn.write(f"VOLT:RAMP:DUR {int(duration_ms)}")

    def get_easyramp_duration(self, channel: int) -> Optional[float]:
        """Query the EasyRamp duration in milliseconds."""
        if not self._select(channel):
            return None
        response = self._conn.query("VOLT:RAMP:DUR?")
        if response:
            try:
                return float(response)
            except ValueError:
                return None
        return None


# =============================================================================
# Module Test
# =============================================================================
if __name__ == "__main__":
    from nge100_connection import NGE100Connection
    import time

    KNOWN_PORT = 'COM3'

    print("=" * 60)
    print("NGE100 Channel Module - Evaluation Mode")
    print("=" * 60)

    conn = NGE100Connection()

    if conn.connect(KNOWN_PORT):
        ch = NGE100Channel(conn)

        print("\n--- Set CH1: 5 V, 1 A ---")
        ch.set_voltage(1, 5.0)
        ch.set_current(1, 1.0)
        time.sleep(0.2)
        print(f"  Setpoint V: {ch.get_voltage_setpoint(1)} V")
        print(f"  Setpoint I: {ch.get_current_setpoint(1)} A")

        print("\n--- Enable CH1 output ---")
        ch.output_on(1)
        time.sleep(0.5)
        print(f"  Output state: {'ON' if ch.is_output_on(1) else 'OFF'}")

        print("\n--- Measure CH1 ---")
        meas = ch.measure_all(1)
        print(f"  Voltage : {meas['voltage']} V")
        print(f"  Current : {meas['current']} A")
        print(f"  Power   : {meas['power']} W")

        print("\n--- Disable CH1 output ---")
        ch.output_off(1)
        time.sleep(0.2)

    conn.close()

    print("\n" + "=" * 60)
    print("Evaluation complete.")
