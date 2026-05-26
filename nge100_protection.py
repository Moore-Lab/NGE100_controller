"""
Rohde & Schwarz NGE100 Power Supply - Protection Module

Handles OVP (Over-Voltage Protection), OPP (Over-Power Protection), and
electronic fuse configuration for each channel of the R&S NGE100.

Date: 2026-05-04
"""

from typing import Optional


class NGE100Protection:
    """
    Configures and queries protection features for the R&S NGE100.

    Covers:
    - OVP : Over-Voltage Protection  (threshold, mode, state, trip/clear)
    - OPP : Over-Power Protection     (threshold, state, trip/clear)
    - Fuse: Electronic fuse           (state, delay, linking, trip)
    """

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
    # OVP — Over-Voltage Protection
    # =========================================================================

    def set_ovp_state(self, channel: int, enabled: bool) -> bool:
        """Enable or disable OVP for the channel."""
        if not self._select(channel):
            return False
        return self._conn.write(f"VOLT:PROT {'ON' if enabled else 'OFF'}")

    def get_ovp_state(self, channel: int) -> Optional[bool]:
        """Query OVP enabled state. Returns True/False/None."""
        if not self._select(channel):
            return None
        response = self._conn.query("VOLT:PROT?")
        if response:
            return response.strip() in ("1", "ON")
        return None

    def set_ovp_level(self, channel: int, voltage: float) -> bool:
        """
        Set the OVP trip threshold.

        Args:
            channel: Channel number.
            voltage: Threshold in volts (0 V to 32 V, 100 mV steps).
        """
        if not self._select(channel):
            return False
        return self._conn.write(f"VOLT:PROT:LEV {voltage:.3f}")

    def get_ovp_level(self, channel: int) -> Optional[float]:
        """Query the OVP threshold in volts."""
        if not self._select(channel):
            return None
        response = self._conn.query("VOLT:PROT:LEV?")
        if response:
            try:
                return float(response)
            except ValueError:
                return None
        return None

    def set_ovp_mode(self, channel: int, mode: str) -> bool:
        """
        Set the OVP operating mode.

        Args:
            channel: Channel number.
            mode: 'MEAS' — trips when measured voltage exceeds threshold.
                  'PROT' — prevents output from turning on if threshold would be
                           exceeded; also monitors the measured value.
        """
        if not self._select(channel):
            return False
        return self._conn.write(f"VOLT:PROT:MODE {mode.upper()}")

    def get_ovp_mode(self, channel: int) -> Optional[str]:
        """Query the OVP mode ('MEAS' or 'PROT')."""
        if not self._select(channel):
            return None
        return self._conn.query("VOLT:PROT:MODE?")

    def is_ovp_tripped(self, channel: int) -> Optional[bool]:
        """
        Query whether OVP has tripped on the channel.

        Returns:
            True if tripped, False if not, None if query failed.
        """
        if not self._select(channel):
            return None
        response = self._conn.query("VOLT:PROT:TRIP?")
        if response:
            return response.strip().upper() in ("1", "ON")
        return None

    def clear_ovp(self, channel: int) -> bool:
        """Reset the OVP trip state and clear the OVP message on the display."""
        if not self._select(channel):
            return False
        return self._conn.write("VOLT:PROT:CLE")

    # =========================================================================
    # OPP — Over-Power Protection
    # =========================================================================

    def set_opp_state(self, channel: int, enabled: bool) -> bool:
        """Enable or disable OPP for the channel."""
        if not self._select(channel):
            return False
        return self._conn.write(f"POW:PROT {'ON' if enabled else 'OFF'}")

    def get_opp_state(self, channel: int) -> Optional[bool]:
        """Query OPP enabled state. Returns True/False/None."""
        if not self._select(channel):
            return None
        response = self._conn.query("POW:PROT?")
        if response:
            return response.strip() in ("1", "ON")
        return None

    def set_opp_level(self, channel: int, power: float) -> bool:
        """
        Set the OPP trip threshold.

        Args:
            channel: Channel number.
            power: Threshold in watts (0 W to 32 W, 100 mW steps).
        """
        if not self._select(channel):
            return False
        return self._conn.write(f"POW:PROT:LEV {power:.3f}")

    def get_opp_level(self, channel: int) -> Optional[float]:
        """Query the OPP threshold in watts."""
        if not self._select(channel):
            return None
        response = self._conn.query("POW:PROT:LEV?")
        if response:
            try:
                return float(response)
            except ValueError:
                return None
        return None

    def is_opp_tripped(self, channel: int) -> Optional[bool]:
        """
        Query whether OPP has tripped on the channel.

        Returns:
            True if tripped, False if not, None if query failed.
        """
        if not self._select(channel):
            return None
        response = self._conn.query("POW:PROT:TRIP?")
        if response:
            return response.strip() in ("1",)
        return None

    def clear_opp(self, channel: int) -> bool:
        """Reset the OPP trip state and clear the OPP message on the display."""
        if not self._select(channel):
            return False
        return self._conn.write("POW:PROT:CLE")

    # =========================================================================
    # Electronic Fuse
    # =========================================================================

    def set_fuse_state(self, channel: int, enabled: bool) -> bool:
        """Enable or disable the electronic fuse for the channel."""
        if not self._select(channel):
            return False
        return self._conn.write(f"FUSE {'ON' if enabled else 'OFF'}")

    def get_fuse_state(self, channel: int) -> Optional[bool]:
        """Query electronic fuse enabled state. Returns True/False/None."""
        if not self._select(channel):
            return None
        response = self._conn.query("FUSE?")
        if response:
            return response.strip() in ("1", "ON")
        return None

    def set_fuse_delay(self, channel: int, delay_ms: float) -> bool:
        """
        Set the fuse trip delay.

        Args:
            channel: Channel number.
            delay_ms: Delay in milliseconds (0 ms to 10 000 ms, 10 ms steps).
        """
        if not self._select(channel):
            return False
        return self._conn.write(f"FUSE:DEL {int(delay_ms)}")

    def get_fuse_delay(self, channel: int) -> Optional[float]:
        """Query the fuse trip delay in milliseconds."""
        if not self._select(channel):
            return None
        response = self._conn.query("FUSE:DEL?")
        if response:
            try:
                return float(response)
            except ValueError:
                return None
        return None

    def link_fuses(self, channel: int, linked_channel: int) -> bool:
        """
        Link the fuse of `channel` to `linked_channel`.

        When the linked channel's fuse trips, this channel's output is also
        turned off.

        Args:
            channel: The channel whose fuse to configure (1-3).
            linked_channel: The channel to link to (1-3).
        """
        if not self._select(channel):
            return False
        return self._conn.write(f"FUSE:LINK {linked_channel}")

    def unlink_fuses(self, channel: int, linked_channel: int) -> bool:
        """Remove the fuse link between `channel` and `linked_channel`."""
        if not self._select(channel):
            return False
        return self._conn.write(f"FUSE:UNL {linked_channel}")

    def is_fuse_linked(self, channel: int, linked_channel: int) -> Optional[bool]:
        """
        Query whether `channel`'s fuse is linked to `linked_channel`.

        Returns:
            True if linked, False if not, None if query failed.
        """
        if not self._select(channel):
            return None
        response = self._conn.query(f"FUSE:LINK? {linked_channel}")
        if response:
            return response.strip() in ("1", "ON")
        return None

    def is_fuse_tripped(self, channel: int) -> Optional[bool]:
        """
        Query whether the fuse has tripped on the channel.

        Returns:
            True if tripped, False if not, None if query failed.
        """
        if not self._select(channel):
            return None
        response = self._conn.query("FUSE:TRIP?")
        if response:
            return response.strip().upper() in ("1", "ON")
        return None

    # =========================================================================
    # Convenience: full protection status for a channel
    # =========================================================================

    def get_protection_status(self, channel: int) -> dict:
        """
        Return a summary of all protection states for a channel.

        Returns:
            dict with keys:
                ovp_enabled, ovp_level, ovp_mode, ovp_tripped,
                opp_enabled, opp_level, opp_tripped,
                fuse_enabled, fuse_delay_ms, fuse_tripped
        """
        return {
            'ovp_enabled':  self.get_ovp_state(channel),
            'ovp_level':    self.get_ovp_level(channel),
            'ovp_mode':     self.get_ovp_mode(channel),
            'ovp_tripped':  self.is_ovp_tripped(channel),
            'opp_enabled':  self.get_opp_state(channel),
            'opp_level':    self.get_opp_level(channel),
            'opp_tripped':  self.is_opp_tripped(channel),
            'fuse_enabled': self.get_fuse_state(channel),
            'fuse_delay_ms': self.get_fuse_delay(channel),
            'fuse_tripped': self.is_fuse_tripped(channel),
        }


# =============================================================================
# Module Test
# =============================================================================
if __name__ == "__main__":
    from nge100_connection import NGE100Connection

    KNOWN_PORT = 'COM3'

    print("=" * 60)
    print("NGE100 Protection Module - Evaluation Mode")
    print("=" * 60)

    conn = NGE100Connection()

    if conn.connect(KNOWN_PORT):
        prot = NGE100Protection(conn)

        for ch in [1, 2]:
            print(f"\n--- CH{ch} Protection Status ---")
            status = prot.get_protection_status(ch)
            for k, v in status.items():
                print(f"  {k}: {v}")

    conn.close()

    print("\n" + "=" * 60)
    print("Evaluation complete.")
