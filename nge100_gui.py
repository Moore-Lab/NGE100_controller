"""
Rohde & Schwarz NGE100 Power Supply - GUI Application

tkinter-based interface for controlling the R&S NGE100 (NGE102 / NGE103).
Live measurements are polled every 500 ms when connected.

Date: 2026-05-04
"""

import tkinter as tk
from tkinter import ttk, messagebox
from typing import Optional, List
import threading
import time

from nge100_controller import NGE100Controller
from nge100_connection import NGE100Connection
from nge100_visa_connection import NGE100VisaConnection, _PYVISA_AVAILABLE


# =============================================================================
# Connection Frame
# =============================================================================

class ConnectionFrame(ttk.LabelFrame):
    """
    Connection controls supporting both Serial (USB VCP) and VISA transports.

    Callback signature:
        on_connect(resource: str, use_visa: bool) -> bool
        on_disconnect()
    """

    def __init__(self, parent, on_connect, on_disconnect):
        super().__init__(parent, text="Connection", padding=10)
        self._on_connect_cb = on_connect
        self._on_disconnect_cb = on_disconnect
        self._serial_devices: List = []   # [(port, idn), ...]
        self._visa_devices: List   = []   # [(resource, idn), ...]
        self._create_widgets()

    # ------------------------------------------------------------------
    # Widget construction
    # ------------------------------------------------------------------

    def _create_widgets(self):
        # ── Row 0: transport selector ──────────────────────────────────
        self._transport_var = tk.StringVar(value="serial")
        ttk.Radiobutton(self, text="Serial (USB VCP)",
                        variable=self._transport_var, value="serial",
                        command=self._on_transport_change
                        ).grid(row=0, column=0, sticky="w", padx=5, pady=2)

        visa_rb = ttk.Radiobutton(self, text="VISA (USB TMC / LAN)",
                                   variable=self._transport_var, value="visa",
                                   command=self._on_transport_change)
        visa_rb.grid(row=0, column=1, sticky="w", padx=5, pady=2)
        if not _PYVISA_AVAILABLE:
            visa_rb.config(state="disabled")
            ttk.Label(self, text="(pyvisa not installed)",
                      foreground="gray").grid(row=0, column=2, sticky="w", padx=4)

        # ── Row 1: serial panel ────────────────────────────────────────
        self._serial_panel = ttk.Frame(self)
        self._serial_panel.grid(row=1, column=0, columnspan=5, sticky="ew", pady=3)
        self._build_serial_panel()

        # ── Row 1: VISA panel (hidden initially) ───────────────────────
        self._visa_panel = ttk.Frame(self)
        self._build_visa_panel()

        # ── Row 2: connect / disconnect / status ───────────────────────
        btn_row = ttk.Frame(self)
        btn_row.grid(row=2, column=0, columnspan=5, sticky="ew", pady=5)

        self._connect_btn = ttk.Button(btn_row, text="Connect",
                                       command=self._connect)
        self._connect_btn.pack(side="left", padx=5)

        self._disconnect_btn = ttk.Button(btn_row, text="Disconnect",
                                          command=self._disconnect,
                                          state="disabled")
        self._disconnect_btn.pack(side="left", padx=5)

        self._status_label = ttk.Label(btn_row, text="Not connected",
                                       foreground="red")
        self._status_label.pack(side="left", padx=20)

        self.columnconfigure(0, weight=1)

    def _build_serial_panel(self):
        p = self._serial_panel

        self._serial_mode_var = tk.StringVar(value="scan")
        ttk.Radiobutton(p, text="Scan", variable=self._serial_mode_var,
                        value="scan", command=self._on_serial_mode_change
                        ).pack(side="left", padx=(0, 4))
        ttk.Radiobutton(p, text="Manual", variable=self._serial_mode_var,
                        value="manual", command=self._on_serial_mode_change
                        ).pack(side="left", padx=(0, 8))

        # Scan sub-widgets
        self._serial_combo = ttk.Combobox(p, width=50, state="readonly")
        self._serial_combo.pack(side="left", padx=4)
        self._serial_scan_btn = ttk.Button(p, text="Scan",
                                            command=self._scan_serial)
        self._serial_scan_btn.pack(side="left", padx=4)

        # Manual sub-widgets (hidden initially)
        self._serial_manual_lbl = ttk.Label(p, text="COM Port:")
        self._serial_com_entry  = ttk.Entry(p, width=10)
        self._serial_com_entry.insert(0, "COM3")

    def _build_visa_panel(self):
        p = self._visa_panel

        ttk.Label(p, text="Resource:").pack(side="left", padx=(0, 4))
        self._visa_combo = ttk.Combobox(p, width=50)
        self._visa_combo.pack(side="left", padx=4)

        self._visa_scan_btn = ttk.Button(p, text="List Resources",
                                          command=self._scan_visa)
        self._visa_scan_btn.pack(side="left", padx=4)

    # ------------------------------------------------------------------
    # Transport / mode switching
    # ------------------------------------------------------------------

    def _on_transport_change(self):
        if self._transport_var.get() == "serial":
            self._visa_panel.grid_remove()
            self._serial_panel.grid(row=1, column=0, columnspan=5,
                                    sticky="ew", pady=3)
        else:
            self._serial_panel.grid_remove()
            self._visa_panel.grid(row=1, column=0, columnspan=5,
                                  sticky="ew", pady=3)

    def _on_serial_mode_change(self):
        if self._serial_mode_var.get() == "scan":
            self._serial_manual_lbl.pack_forget()
            self._serial_com_entry.pack_forget()
            self._serial_combo.pack(side="left", padx=4)
            self._serial_scan_btn.pack(side="left", padx=4)
        else:
            self._serial_combo.pack_forget()
            self._serial_scan_btn.pack_forget()
            self._serial_manual_lbl.pack(side="left", padx=(0, 4))
            self._serial_com_entry.pack(side="left", padx=4)

    # ------------------------------------------------------------------
    # Serial scanning
    # ------------------------------------------------------------------

    def _scan_serial(self):
        self._serial_scan_btn.config(state="disabled")
        self._status_label.config(text="Scanning serial ports...",
                                   foreground="orange")
        self.update()

        def worker():
            conn = NGE100Connection()
            devices = conn.discover_devices()
            conn.close()
            self._serial_devices = devices
            self.after(0, self._update_serial_list)

        threading.Thread(target=worker, daemon=True).start()

    def _update_serial_list(self):
        self._serial_scan_btn.config(state="normal")
        if self._serial_devices:
            self._serial_combo['values'] = [
                f"{idn}  ({port})" for port, idn in self._serial_devices
            ]
            self._serial_combo.current(0)
            self._status_label.config(
                text=f"Found {len(self._serial_devices)} serial device(s)",
                foreground="green"
            )
        else:
            self._serial_combo['values'] = []
            self._serial_combo.set("")
            self._status_label.config(text="No serial devices found",
                                       foreground="red")

    # ------------------------------------------------------------------
    # VISA scanning
    # ------------------------------------------------------------------

    def _scan_visa(self):
        if not _PYVISA_AVAILABLE:
            messagebox.showerror("VISA unavailable",
                                 "pyvisa is not installed.\n"
                                 "Run: pip install pyvisa pyvisa-py")
            return

        self._visa_scan_btn.config(state="disabled")
        self._status_label.config(text="Scanning VISA resources...",
                                   foreground="orange")
        self.update()

        def worker():
            try:
                resources = NGE100VisaConnection().list_resources()
            except Exception as e:
                resources = []
                print(f"VISA list error: {e}")
            self.after(0, lambda: self._update_visa_list(resources))

        threading.Thread(target=worker, daemon=True).start()

    def _update_visa_list(self, resources: List[str]):
        self._visa_scan_btn.config(state="normal")
        if resources:
            self._visa_combo['values'] = resources
            self._visa_combo.current(0)
            self._status_label.config(
                text=f"Found {len(resources)} VISA resource(s)",
                foreground="green"
            )
        else:
            self._visa_combo['values'] = []
            self._visa_combo.set("")
            self._status_label.config(text="No VISA resources found",
                                       foreground="red")

    # ------------------------------------------------------------------
    # Connect / disconnect
    # ------------------------------------------------------------------

    def _connect(self):
        use_visa = (self._transport_var.get() == "visa")

        if use_visa:
            resource = self._visa_combo.get().strip()
            if not resource:
                messagebox.showwarning("No Resource",
                                       "Enter or select a VISA resource string.")
                return
        else:
            if self._serial_mode_var.get() == "scan":
                if not self._serial_devices:
                    messagebox.showwarning("No Device",
                                           "Please scan for serial devices first.")
                    return
                idx = self._serial_combo.current()
                if idx < 0:
                    messagebox.showwarning("No Device", "Please select a device.")
                    return
                resource = self._serial_devices[idx][0]
            else:
                resource = self._serial_com_entry.get().strip()
                if not resource:
                    messagebox.showwarning("No Port",
                                           "Please enter a COM port (e.g. COM3).")
                    return

        self._status_label.config(text="Connecting...", foreground="orange")
        self.update()

        if self._on_connect_cb(resource, use_visa):
            self._connect_btn.config(state="disabled")
            self._disconnect_btn.config(state="normal")
            self._serial_scan_btn.config(state="disabled")
            self._visa_scan_btn.config(state="disabled")
            self._status_label.config(text="Connected", foreground="green")
        else:
            self._status_label.config(text="Connection failed", foreground="red")

    def _disconnect(self):
        self._on_disconnect_cb()
        self._connect_btn.config(state="normal")
        self._disconnect_btn.config(state="disabled")
        self._serial_scan_btn.config(state="normal")
        self._visa_scan_btn.config(state="normal")
        self._status_label.config(text="Disconnected", foreground="red")


# =============================================================================
# Channel Frame
# =============================================================================

PRESETS = {
    "3.3 V / 1 A":  (3.3,  1.0),
    "5 V / 1 A":    (5.0,  1.0),
    "5 V / 3 A":    (5.0,  3.0),
    "12 V / 0.5 A": (12.0, 0.5),
    "12 V / 1 A":   (12.0, 1.0),
    "24 V / 0.5 A": (24.0, 0.5),
}


class ChannelFrame(ttk.LabelFrame):
    """Controls for a single NGE100 output channel."""

    def __init__(self, parent, channel: int, controller_getter):
        super().__init__(parent, text=f"Channel {channel}", padding=10)
        self.channel = channel
        self._get_ctrl = controller_getter
        self._create_widgets()
        self.set_enabled(False)

    # ------------------------------------------------------------------
    # Widget construction
    # ------------------------------------------------------------------

    def _create_widgets(self):
        # ── Output toggle ──────────────────────────────────────────────
        out_frame = ttk.Frame(self)
        out_frame.grid(row=0, column=0, columnspan=4, sticky="ew", pady=(0, 8))

        self._out_var = tk.BooleanVar(value=False)
        self._out_btn = ttk.Checkbutton(
            out_frame, text="Output  ON", variable=self._out_var,
            command=self._toggle_output, style="Toggle.TCheckbutton"
        )
        self._out_btn.pack(side="left", padx=(0, 8))

        self._indicator = tk.Canvas(out_frame, width=22, height=22,
                                    highlightthickness=0)
        self._indicator.pack(side="left")
        self._draw_indicator(False)

        # ── Setpoints ─────────────────────────────────────────────────
        sp_frame = ttk.LabelFrame(self, text="Setpoints", padding=6)
        sp_frame.grid(row=1, column=0, columnspan=4, sticky="ew", pady=4)

        ttk.Label(sp_frame, text="Voltage:").grid(row=0, column=0, sticky="e", padx=4, pady=3)
        self._volt_var = tk.StringVar(value="0.000")
        self._volt_entry = ttk.Entry(sp_frame, textvariable=self._volt_var, width=10)
        self._volt_entry.grid(row=0, column=1, padx=4, pady=3)
        ttk.Label(sp_frame, text="V").grid(row=0, column=2, sticky="w")

        ttk.Label(sp_frame, text="Current:").grid(row=0, column=3, sticky="e", padx=(16, 4), pady=3)
        self._curr_var = tk.StringVar(value="0.100")
        self._curr_entry = ttk.Entry(sp_frame, textvariable=self._curr_var, width=10)
        self._curr_entry.grid(row=0, column=4, padx=4, pady=3)
        ttk.Label(sp_frame, text="A").grid(row=0, column=5, sticky="w")

        self._apply_btn = ttk.Button(sp_frame, text="Apply",
                                     command=self._apply_setpoints)
        self._apply_btn.grid(row=0, column=6, padx=(16, 4), pady=3)

        # Preset menu
        self._preset_var = tk.StringVar(value="Presets")
        preset_menu = ttk.OptionMenu(
            sp_frame, self._preset_var, "Presets",
            *PRESETS.keys(),
            command=self._apply_preset
        )
        preset_menu.grid(row=0, column=7, padx=4, pady=3)

        # ── Measurements ──────────────────────────────────────────────
        meas_frame = ttk.LabelFrame(self, text="Measurements", padding=6)
        meas_frame.grid(row=2, column=0, columnspan=4, sticky="ew", pady=4)

        for col, (label, attr, unit) in enumerate([
            ("Voltage", "_meas_v", "V"),
            ("Current", "_meas_i", "A"),
            ("Power",   "_meas_p", "W"),
        ]):
            ttk.Label(meas_frame, text=f"{label}:").grid(
                row=0, column=col * 3, sticky="e", padx=(8 if col else 4, 4))
            var = tk.StringVar(value="—")
            setattr(self, attr + "_var", var)
            lbl = ttk.Label(meas_frame, textvariable=var, width=9,
                            font=("Courier", 11, "bold"), anchor="e")
            lbl.grid(row=0, column=col * 3 + 1, padx=2)
            ttk.Label(meas_frame, text=unit).grid(
                row=0, column=col * 3 + 2, sticky="w", padx=(0, 8))

        # ── Protection ────────────────────────────────────────────────
        prot_frame = ttk.LabelFrame(self, text="Protection", padding=6)
        prot_frame.grid(row=3, column=0, columnspan=4, sticky="ew", pady=4)

        # OVP
        self._ovp_en = tk.BooleanVar(value=False)
        ttk.Checkbutton(prot_frame, text="OVP", variable=self._ovp_en
                        ).grid(row=0, column=0, sticky="w", padx=4)
        ttk.Label(prot_frame, text="Level:").grid(row=0, column=1, sticky="e", padx=4)
        self._ovp_level = tk.StringVar(value="33.0")
        ttk.Entry(prot_frame, textvariable=self._ovp_level, width=7
                  ).grid(row=0, column=2, padx=2)
        ttk.Label(prot_frame, text="V").grid(row=0, column=3, sticky="w")

        ttk.Label(prot_frame, text="Mode:").grid(row=0, column=4, sticky="e", padx=(12, 4))
        self._ovp_mode = tk.StringVar(value="MEAS")
        ttk.Combobox(prot_frame, textvariable=self._ovp_mode,
                     values=["MEAS", "PROT"], width=6, state="readonly"
                     ).grid(row=0, column=5, padx=2)

        self._ovp_trip_lbl = ttk.Label(prot_frame, text="", foreground="red",
                                        font=("TkDefaultFont", 9, "bold"))
        self._ovp_trip_lbl.grid(row=0, column=6, padx=8)

        self._clear_ovp_btn = ttk.Button(prot_frame, text="Clear OVP",
                                          command=self._clear_ovp)
        self._clear_ovp_btn.grid(row=0, column=7, padx=4)

        # OPP
        self._opp_en = tk.BooleanVar(value=False)
        ttk.Checkbutton(prot_frame, text="OPP", variable=self._opp_en
                        ).grid(row=1, column=0, sticky="w", padx=4, pady=(4, 0))
        ttk.Label(prot_frame, text="Level:").grid(row=1, column=1, sticky="e", padx=4, pady=(4, 0))
        self._opp_level = tk.StringVar(value="32.0")
        ttk.Entry(prot_frame, textvariable=self._opp_level, width=7
                  ).grid(row=1, column=2, padx=2, pady=(4, 0))
        ttk.Label(prot_frame, text="W").grid(row=1, column=3, sticky="w", pady=(4, 0))

        self._opp_trip_lbl = ttk.Label(prot_frame, text="", foreground="red",
                                        font=("TkDefaultFont", 9, "bold"))
        self._opp_trip_lbl.grid(row=1, column=6, padx=8, pady=(4, 0))

        self._clear_opp_btn = ttk.Button(prot_frame, text="Clear OPP",
                                          command=self._clear_opp)
        self._clear_opp_btn.grid(row=1, column=7, padx=4, pady=(4, 0))

        # Fuse
        self._fuse_en = tk.BooleanVar(value=False)
        ttk.Checkbutton(prot_frame, text="Fuse", variable=self._fuse_en
                        ).grid(row=2, column=0, sticky="w", padx=4, pady=(4, 0))
        ttk.Label(prot_frame, text="Delay:").grid(row=2, column=1, sticky="e", padx=4, pady=(4, 0))
        self._fuse_delay = tk.StringVar(value="0")
        ttk.Entry(prot_frame, textvariable=self._fuse_delay, width=7
                  ).grid(row=2, column=2, padx=2, pady=(4, 0))
        ttk.Label(prot_frame, text="ms").grid(row=2, column=3, sticky="w", pady=(4, 0))

        self._fuse_trip_lbl = ttk.Label(prot_frame, text="", foreground="red",
                                         font=("TkDefaultFont", 9, "bold"))
        self._fuse_trip_lbl.grid(row=2, column=6, padx=8, pady=(4, 0))

        self._apply_prot_btn = ttk.Button(prot_frame, text="Apply Protection",
                                           command=self._apply_protection)
        self._apply_prot_btn.grid(row=2, column=7, padx=4, pady=(4, 0))

        # ── EasyRamp ──────────────────────────────────────────────────
        ramp_frame = ttk.LabelFrame(self, text="EasyRamp", padding=6)
        ramp_frame.grid(row=4, column=0, columnspan=4, sticky="ew", pady=4)

        self._ramp_en = tk.BooleanVar(value=False)
        ttk.Checkbutton(ramp_frame, text="Enable", variable=self._ramp_en
                        ).grid(row=0, column=0, sticky="w", padx=4)
        ttk.Label(ramp_frame, text="Duration:").grid(row=0, column=1, sticky="e", padx=4)
        self._ramp_dur = tk.StringVar(value="100")
        ttk.Entry(ramp_frame, textvariable=self._ramp_dur, width=8
                  ).grid(row=0, column=2, padx=2)
        ttk.Label(ramp_frame, text="ms").grid(row=0, column=3, sticky="w")
        ttk.Button(ramp_frame, text="Apply EasyRamp",
                   command=self._apply_ramp
                   ).grid(row=0, column=4, padx=(16, 4))

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _draw_indicator(self, on: bool):
        self._indicator.delete("all")
        color = "#22cc22" if on else "#555555"
        self._indicator.create_oval(2, 2, 20, 20, fill=color, outline="#222222", width=1)

    def set_enabled(self, enabled: bool):
        state = "normal" if enabled else "disabled"
        self._set_children_state(self, state)

    def _set_children_state(self, widget, state):
        try:
            if isinstance(widget, (ttk.Entry, ttk.Button, ttk.Checkbutton,
                                   ttk.Radiobutton, ttk.OptionMenu)):
                widget.config(state=state)
            elif isinstance(widget, ttk.Combobox):
                widget.config(state="readonly" if state == "normal" else "disabled")
        except tk.TclError:
            pass
        for child in widget.winfo_children():
            self._set_children_state(child, state)

    # ------------------------------------------------------------------
    # Output toggle
    # ------------------------------------------------------------------

    def _toggle_output(self):
        ctrl = self._get_ctrl()
        if not ctrl or not ctrl.is_connected:
            self._out_var.set(False)
            self._draw_indicator(False)
            return
        if self._out_var.get():
            ok = ctrl.output_on(self.channel)
        else:
            ok = ctrl.output_off(self.channel)
        if not ok:
            self._out_var.set(not self._out_var.get())
        self._draw_indicator(self._out_var.get())

    # ------------------------------------------------------------------
    # Setpoints
    # ------------------------------------------------------------------

    def _apply_setpoints(self):
        ctrl = self._get_ctrl()
        if not ctrl or not ctrl.is_connected:
            messagebox.showwarning("Not Connected", "Please connect first.")
            return
        try:
            v = float(self._volt_var.get())
            i = float(self._curr_var.get())
        except ValueError:
            messagebox.showerror("Invalid Value", "Enter numeric voltage and current.")
            return
        if not (0.0 <= v <= 32.0):
            messagebox.showerror("Out of Range", "Voltage must be 0–32 V.")
            return
        if not (0.0 <= i <= 3.0):
            messagebox.showerror("Out of Range", "Current must be 0–3 A.")
            return
        ctrl.apply(self.channel, v, i)

    def _apply_preset(self, name: str):
        v, i = PRESETS[name]
        self._volt_var.set(f"{v:.3f}")
        self._curr_var.set(f"{i:.3f}")
        self._preset_var.set("Presets")
        self._apply_setpoints()

    # ------------------------------------------------------------------
    # Protection
    # ------------------------------------------------------------------

    def _apply_protection(self):
        ctrl = self._get_ctrl()
        if not ctrl or not ctrl.is_connected:
            messagebox.showwarning("Not Connected", "Please connect first.")
            return
        try:
            ovp_v  = float(self._ovp_level.get())
            opp_w  = float(self._opp_level.get())
            delay  = float(self._fuse_delay.get())
        except ValueError:
            messagebox.showerror("Invalid Value", "Enter numeric protection values.")
            return

        ctrl.protection.set_ovp_level(self.channel, ovp_v)
        ctrl.protection.set_ovp_mode(self.channel, self._ovp_mode.get())
        ctrl.protection.set_ovp_state(self.channel, self._ovp_en.get())

        ctrl.protection.set_opp_level(self.channel, opp_w)
        ctrl.protection.set_opp_state(self.channel, self._opp_en.get())

        ctrl.protection.set_fuse_delay(self.channel, delay)
        ctrl.protection.set_fuse_state(self.channel, self._fuse_en.get())

    def _clear_ovp(self):
        ctrl = self._get_ctrl()
        if ctrl and ctrl.is_connected:
            ctrl.clear_ovp(self.channel)
            self._ovp_trip_lbl.config(text="")

    def _clear_opp(self):
        ctrl = self._get_ctrl()
        if ctrl and ctrl.is_connected:
            ctrl.clear_opp(self.channel)
            self._opp_trip_lbl.config(text="")

    # ------------------------------------------------------------------
    # EasyRamp
    # ------------------------------------------------------------------

    def _apply_ramp(self):
        ctrl = self._get_ctrl()
        if not ctrl or not ctrl.is_connected:
            messagebox.showwarning("Not Connected", "Please connect first.")
            return
        try:
            dur = float(self._ramp_dur.get())
        except ValueError:
            messagebox.showerror("Invalid Value", "Enter a numeric duration.")
            return
        ctrl.set_easyramp(self.channel, dur, self._ramp_en.get())

    # ------------------------------------------------------------------
    # Live update (called by the main app polling loop)
    # ------------------------------------------------------------------

    def update_measurements(self, v: Optional[float], i: Optional[float],
                             p: Optional[float]):
        self._meas_v_var.set(f"{v:.4f}" if v is not None else "—")
        self._meas_i_var.set(f"{i:.4f}" if i is not None else "—")
        self._meas_p_var.set(f"{p:.4f}" if p is not None else "—")

    def update_trip_indicators(self, ovp: Optional[bool], opp: Optional[bool],
                                fuse: Optional[bool]):
        self._ovp_trip_lbl.config(text="TRIPPED" if ovp else "")
        self._opp_trip_lbl.config(text="TRIPPED" if opp else "")
        self._fuse_trip_lbl.config(text="TRIPPED" if fuse else "")

    def refresh_from_instrument(self):
        """Read current setpoints and protection values from the instrument."""
        ctrl = self._get_ctrl()
        if not ctrl or not ctrl.is_connected:
            return

        v = ctrl.get_voltage_setpoint(self.channel)
        i = ctrl.get_current_setpoint(self.channel)
        if v is not None:
            self._volt_var.set(f"{v:.3f}")
        if i is not None:
            self._curr_var.set(f"{i:.3f}")

        out = ctrl.channel.get_output_state(self.channel)
        if out is not None:
            self._out_var.set(out)
            self._draw_indicator(out)

        prot = ctrl.protection
        ovp_en = prot.get_ovp_state(self.channel)
        ovp_lv = prot.get_ovp_level(self.channel)
        ovp_mo = prot.get_ovp_mode(self.channel)
        opp_en = prot.get_opp_state(self.channel)
        opp_lv = prot.get_opp_level(self.channel)
        fuse_en = prot.get_fuse_state(self.channel)
        fuse_dl = prot.get_fuse_delay(self.channel)

        if ovp_en is not None:
            self._ovp_en.set(ovp_en)
        if ovp_lv is not None:
            self._ovp_level.set(f"{ovp_lv:.1f}")
        if ovp_mo is not None:
            self._ovp_mode.set(ovp_mo)
        if opp_en is not None:
            self._opp_en.set(opp_en)
        if opp_lv is not None:
            self._opp_level.set(f"{opp_lv:.1f}")
        if fuse_en is not None:
            self._fuse_en.set(fuse_en)
        if fuse_dl is not None:
            self._fuse_delay.set(f"{int(fuse_dl)}")


# =============================================================================
# Status Bar
# =============================================================================

class StatusBar(ttk.Frame):
    def __init__(self, parent):
        super().__init__(parent)
        self._msg = ttk.Label(self, text="Ready", anchor="w")
        self._msg.pack(side="left", fill="x", expand=True, padx=5)
        self._idn = ttk.Label(self, text="", anchor="e", foreground="gray")
        self._idn.pack(side="right", padx=10)

    def set_status(self, text: str):
        self._msg.config(text=text)

    def set_idn(self, text: str):
        self._idn.config(text=text)


# =============================================================================
# Main GUI
# =============================================================================

class NGE100GUI(tk.Tk):
    """Main application window for the R&S NGE100 controller."""

    POLL_INTERVAL_MS = 500   # live measurement refresh rate

    def __init__(self):
        super().__init__()
        self.title("R&S NGE100 Power Supply Controller")
        self.geometry("860x700")
        self.minsize(720, 580)

        self._controller: Optional[NGE100Controller] = None
        self._polling = False
        self._poll_thread: Optional[threading.Thread] = None

        self._create_widgets()
        self._setup_bindings()

    # ------------------------------------------------------------------
    # Layout
    # ------------------------------------------------------------------

    def _create_widgets(self):
        root = ttk.Frame(self, padding=10)
        root.pack(fill="both", expand=True)

        self._conn_frame = ConnectionFrame(
            root, self._on_connect, self._on_disconnect
        )
        self._conn_frame.pack(fill="x", pady=(0, 8))

        # Channel notebook — tabs created dynamically after connection
        self._notebook = ttk.Notebook(root)
        self._notebook.pack(fill="both", expand=True, pady=(0, 8))

        # Placeholder message shown before connection
        self._placeholder = ttk.Label(
            self._notebook,
            text="Connect to an instrument to see channel controls.",
            anchor="center", foreground="gray"
        )
        self._notebook.add(self._placeholder, text="Channels")

        # Master output row
        master_frame = ttk.Frame(root)
        master_frame.pack(fill="x", pady=(0, 6))
        self._master_on_btn = ttk.Button(
            master_frame, text="All Outputs ON",
            command=self._master_on, state="disabled"
        )
        self._master_on_btn.pack(side="left", padx=5)
        self._master_off_btn = ttk.Button(
            master_frame, text="All Outputs OFF",
            command=self._master_off, state="disabled"
        )
        self._master_off_btn.pack(side="left", padx=5)
        self._reset_btn = ttk.Button(
            master_frame, text="Reset Instrument",
            command=self._reset_instrument, state="disabled"
        )
        self._reset_btn.pack(side="right", padx=5)

        self._status_bar = StatusBar(root)
        self._status_bar.pack(fill="x", side="bottom")

        self._channel_frames: List[ChannelFrame] = []

    def _setup_bindings(self):
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.bind("<Control-q>", lambda e: self._on_close())

    # ------------------------------------------------------------------
    # Connection callbacks
    # ------------------------------------------------------------------

    def _on_connect(self, resource: str, use_visa: bool) -> bool:
        self._status_bar.set_status("Connecting...")
        self.update()

        if use_visa:
            conn = NGE100VisaConnection(resource)
            if not conn.connect():
                self._status_bar.set_status("Connection failed")
                return False
            ctrl = NGE100Controller(connection=conn)
            ctrl.connect()   # wires up channel/protection helpers (already connected)
        else:
            ctrl = NGE100Controller()
            if not ctrl.connect(resource):
                self._status_bar.set_status("Connection failed")
                return False

        self._controller = ctrl
        self._status_bar.set_status("Connected")
        self._status_bar.set_idn(ctrl.idn or "")

        self._build_channel_tabs(ctrl.num_channels)

        for frame in self._channel_frames:
            frame.set_enabled(True)
            frame.refresh_from_instrument()

        self._master_on_btn.config(state="normal")
        self._master_off_btn.config(state="normal")
        self._reset_btn.config(state="normal")

        self._start_polling()
        return True

    def _on_disconnect(self):
        self._stop_polling()
        if self._controller:
            self._controller.disconnect()
            self._controller = None

        for frame in self._channel_frames:
            frame.set_enabled(False)
            frame.update_measurements(None, None, None)
            frame.update_trip_indicators(None, None, None)

        self._master_on_btn.config(state="disabled")
        self._master_off_btn.config(state="disabled")
        self._reset_btn.config(state="disabled")
        self._status_bar.set_status("Disconnected")
        self._status_bar.set_idn("")

    def _build_channel_tabs(self, num_channels: int):
        """Replace the placeholder with one tab per channel."""
        for tab in self._notebook.tabs():
            self._notebook.forget(tab)
        self._channel_frames.clear()

        for ch in range(1, num_channels + 1):
            frame = ChannelFrame(self._notebook, ch,
                                 lambda: self._controller)
            self._notebook.add(frame, text=f"  Channel {ch}  ")
            self._channel_frames.append(frame)

    # ------------------------------------------------------------------
    # Live polling  (background thread → main thread via after(0, ...))
    # ------------------------------------------------------------------

    def _start_polling(self):
        self._stop_polling()
        self._polling = True
        self._poll_thread = threading.Thread(
            target=self._poll_worker, daemon=True, name="nge100-poll"
        )
        self._poll_thread.start()

    def _stop_polling(self):
        self._polling = False
        # The daemon thread will exit on its own; no join needed.

    def _poll_worker(self):
        """Background thread: query the instrument, push results to the GUI."""
        trip_cycle = 0
        interval = self.POLL_INTERVAL_MS / 1000.0

        while self._polling:
            ctrl = self._controller
            if ctrl is None or not ctrl.is_connected:
                time.sleep(0.05)
                continue

            results: dict = {}
            try:
                check_trips = (trip_cycle == 0)
                frames = list(self._channel_frames)   # snapshot to avoid race

                for frame in frames:
                    ch = frame.channel
                    v = ctrl.measure_voltage(ch)
                    i = ctrl.measure_current(ch)
                    p = ctrl.measure_power(ch)
                    ovp = ctrl.is_ovp_tripped(ch) if check_trips else None
                    opp = ctrl.is_opp_tripped(ch) if check_trips else None
                    fuse = ctrl.is_fuse_tripped(ch) if check_trips else None
                    results[ch] = (v, i, p, ovp, opp, fuse)

                trip_cycle = (trip_cycle + 1) % 10   # trips checked every ~5 s
            except Exception:
                pass

            if results:
                self.after(0, lambda r=results: self._apply_poll_results(r))

            time.sleep(interval)

    def _apply_poll_results(self, results: dict):
        """Called on the main thread to update GUI labels with fresh data."""
        for frame in self._channel_frames:
            data = results.get(frame.channel)
            if data is None:
                continue
            v, i, p, ovp, opp, fuse = data
            frame.update_measurements(v, i, p)
            if ovp is not None or opp is not None or fuse is not None:
                frame.update_trip_indicators(ovp, opp, fuse)

    # ------------------------------------------------------------------
    # Master output / reset
    # ------------------------------------------------------------------

    def _master_on(self):
        if self._controller:
            self._controller.all_outputs_on()

    def _master_off(self):
        if self._controller:
            self._controller.all_outputs_off()

    def _reset_instrument(self):
        if not self._controller:
            return
        if messagebox.askyesno("Reset", "Reset instrument to factory defaults?"):
            self._controller.reset()
            for frame in self._channel_frames:
                frame.refresh_from_instrument()

    # ------------------------------------------------------------------
    # Close
    # ------------------------------------------------------------------

    def _on_close(self):
        self._stop_polling()
        if self._controller:
            self._on_disconnect()
        self.destroy()


# =============================================================================
# Entry point
# =============================================================================

def main():
    app = NGE100GUI()
    app.mainloop()


if __name__ == "__main__":
    main()
