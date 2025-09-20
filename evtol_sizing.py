import tkinter as tk
from tkinter import messagebox
import numpy as np
from pathlib import Path
from datetime import datetime
import matplotlib.pyplot as plt


from tkinter import ttk  # add this with your imports

# --- simple vertical ScrollableFrame (pure Tk) ---
class ScrollableFrame(tk.Frame):
    def __init__(self, master, *args, **kwargs):
        super().__init__(master, *args, **kwargs)
        self.canvas = tk.Canvas(self, highlightthickness=0)
        self.vbar   = ttk.Scrollbar(self, orient="vertical",
                                    command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.vbar.set)

        # the inner frame that will hold your grid’ed widgets
        self.body = ttk.Frame(self.canvas)
        self.body_id = self.canvas.create_window((0, 0), window=self.body, anchor="nw")

        # keep scrollregion sized to contents
        self.body.bind("<Configure>", lambda e:
            self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        # keep inner frame width = canvas width
        self.canvas.bind("<Configure>", lambda e:
            self.canvas.itemconfigure(self.body_id, width=e.width))

        self.canvas.pack(side="left", fill="both", expand=True)
        self.vbar.pack(side="right", fill="y")

        # wheel scrolling
        self.canvas.bind_all("<MouseWheel>", self._on_wheel)
    def _on_wheel(self, e):
        self.canvas.yview_scroll(int(-1*(e.delta/120)), "units")


# =========================
# CONFIGURABLE CONSTANTS (edit these)
# =========================
g = 9.80665               # gravity [m/s^2]
rho = 1.225               # air density at operating altitude [kg/m^3] (vertical/hover base)
rho0 = 1.225              # sea-level density for Eq.(5) & Eq.(9) [kg/m^3]

# Rotor/airfoil parameters used in Eq.(4), Eq.(5), Eq.(6), Eq.(7), Eq.(9)
k_i = 1.15                # induced power correction factor (>=1)
sigma = 0.08              # rotor solidity [-]
C_d = 0.012               # average blade section drag coefficient [-]
V_tip = 180.0             # rotor tip speed [m/s]
FoM = 0.75                # figure of merit for hover (≈0.7–0.8 typical)

# UI defaults (you can still change them in the GUI)
DEFAULT_MASS_KG = 3.10    # MTOW [kg]
DEFAULT_VY = 2.0          # climb rate [m/s]
DEFAULT_N_ROTORS = 4      # number of lift rotors
DEFAULT_ROTOR_D = 0.254   # rotor diameter [m] ≈10 in

# Service ceiling defaults for new model
DEFAULT_VY_SC = 0.5       # service-ceiling ROC Vy_c [m/s]
DEFAULT_RHO_C = 1.0       # service-ceiling density rho_c [kg/m^3]
# =========================

# ---- Transition-flight defaults (Eq.10–16) ----
DEFAULT_VTR = 15.0        # transition forward speed V_tr [m/s]
DEFAULT_ALPHA_DEG = 0.0   # rotor-disk AoA during transition [deg]
DEFAULT_S_WING = 0.15     # wing (reference) area S [m^2]
DEFAULT_CD0 = 0.025       # zero-lift drag coefficient C_D0 [-]
DEFAULT_E = 0.80          # Oswald efficiency factor e [-]
DEFAULT_AR = 6.0          # wing aspect ratio AR [-]

# ---- Fixed-wing / forward-flight defaults (Eq.17–18) ----
DEFAULT_VS = 11.0        # stall speed Vs [m/s]
DEFAULT_VMAX = 30.0      # maximum speed V_max [m/s]
DEFAULT_CL_MAX = 1.6     # max lift coefficient CL_max [-]


# ---- Battery defaults (Eq.24–28) ----
DEFAULT_E_BATT_Whkg = 250.0   # battery specific energy [Wh/kg]; convert to J/kg internally
DEFAULT_F_USABLE    = 0.85    # usable fraction f_usable (DoD & inefficiencies)

# Mission segment default times [seconds] (edit in UI).
DEFAULT_T_HOVER      = 30.0
DEFAULT_T_VERTICAL   = 15.0   # vertical climb time
DEFAULT_T_TRANSITION = 20.0
DEFAULT_T_CRUISE     = 300.0  # if you prefer range-based, set this 0 and use R_cruise
DEFAULT_R_CRUISE     = 0.0    # [m] range-based (Eq.26); leave 0 to ignore
DEFAULT_T_RESERVE    = 120.0  # generic reserve time (at endurance PL)


class EVTOLSizingApp:
    def __init__(self, root):
        self.root = root
        self.root.title("eVTOL Vertical, Hover & Service Ceiling (Eq. 4–9)")

        # put all widgets into a scrollable frame called `ui`
        shelf = ScrollableFrame(root)
        shelf.pack(fill="both", expand=True)
        ui = shelf.body


        row = 0
        tk.Label(ui, text="MTOW (kg):").grid(row=row, column=0, sticky="e")
        self.mass_entry = tk.Entry(ui, width=12); self.mass_entry.insert(0, f"{DEFAULT_MASS_KG}")
        self.mass_entry.grid(row=row, column=1); row += 1

        tk.Label(ui, text="Climb rate Vy (m/s):").grid(row=row, column=0, sticky="e")
        self.vy_entry = tk.Entry(ui, width=12); self.vy_entry.insert(0, f"{DEFAULT_VY}")
        self.vy_entry.grid(row=row, column=1); row += 1

        tk.Label(ui, text="# Lift Rotors:").grid(row=row, column=0, sticky="e")
        self.nrot_entry = tk.Entry(ui, width=12); self.nrot_entry.insert(0, f"{DEFAULT_N_ROTORS}")
        self.nrot_entry.grid(row=row, column=1); row += 1

        tk.Label(ui, text="Rotor Diameter (m):").grid(row=row, column=0, sticky="e")
        self.d_entry = tk.Entry(ui, width=12); self.d_entry.insert(0, f"{DEFAULT_ROTOR_D}")
        self.d_entry.grid(row=row, column=1); row += 1

        # --- service ceiling inputs ---
        tk.Label(ui, text="Service ceiling ROC Vy_c (m/s):").grid(row=row, column=0, sticky="e")
        self.vyc_entry = tk.Entry(ui, width=12); self.vyc_entry.insert(0, f"{DEFAULT_VY_SC}")
        self.vyc_entry.grid(row=row, column=1); row += 1

        tk.Label(ui, text="Service ceiling density ρ_c (kg/m³):").grid(row=row, column=0, sticky="e")
        self.rhoc_entry = tk.Entry(ui, width=12); self.rhoc_entry.insert(0, f"{DEFAULT_RHO_C}")
        self.rhoc_entry.grid(row=row, column=1); row += 1

        # make Vmax density field reuse the ceiling density box
        self.rho_cruise_entry = self.rhoc_entry



        # --- transition-flight inputs ---
        tk.Label(ui, text="Transition speed V_tr (m/s):").grid(row=row, column=0, sticky="e")
        self.vtr_entry = tk.Entry(ui, width=12); self.vtr_entry.insert(0, f"{DEFAULT_VTR}")
        self.vtr_entry.grid(row=row, column=1); row += 1

        tk.Label(ui, text="AoA α (deg):").grid(row=row, column=0, sticky="e")
        self.alpha_entry = tk.Entry(ui, width=12); self.alpha_entry.insert(0, f"{DEFAULT_ALPHA_DEG}")
        self.alpha_entry.grid(row=row, column=1); row += 1

        tk.Label(ui, text="Wing/Ref area S (m²):").grid(row=row, column=0, sticky="e")
        self.s_entry = tk.Entry(ui, width=12); self.s_entry.insert(0, f"{DEFAULT_S_WING}")
        self.s_entry.grid(row=row, column=1); row += 1

        tk.Label(ui, text="C_D0 (zero-lift):").grid(row=row, column=0, sticky="e")
        self.cd0_entry = tk.Entry(ui, width=12); self.cd0_entry.insert(0, f"{DEFAULT_CD0}")
        self.cd0_entry.grid(row=row, column=1); row += 1

        tk.Label(ui, text="Oswald e:").grid(row=row, column=0, sticky="e")
        self.e_entry = tk.Entry(ui, width=12); self.e_entry.insert(0, f"{DEFAULT_E}")
        self.e_entry.grid(row=row, column=1); row += 1

        tk.Label(ui, text="Aspect ratio AR:").grid(row=row, column=0, sticky="e")
        self.ar_entry = tk.Entry(ui, width=12); self.ar_entry.insert(0, f"{DEFAULT_AR}")
        self.ar_entry.grid(row=row, column=1); row += 1

        # --- fixed-wing inputs (stall & Vmax constraints) ---
        tk.Label(ui, text="Stall speed V_s (m/s):").grid(row=row, column=0, sticky="e")
        self.vs_entry = tk.Entry(ui, width=12); self.vs_entry.insert(0, f"{DEFAULT_VS}")
        self.vs_entry.grid(row=row, column=1); row += 1

        tk.Label(ui, text="Max speed V_max (m/s):").grid(row=row, column=0, sticky="e")
        self.vmax_entry = tk.Entry(ui, width=12); self.vmax_entry.insert(0, f"{DEFAULT_VMAX}")
        self.vmax_entry.grid(row=row, column=1); row += 1

        tk.Label(ui, text="C_Lmax:").grid(row=row, column=0, sticky="e")
        self.clmax_entry = tk.Entry(ui, width=12); self.clmax_entry.insert(0, f"{DEFAULT_CL_MAX}")
        self.clmax_entry.grid(row=row, column=1); row += 1

        # --- Propeller efficiency input ---
        tk.Label(ui, text="Propeller efficiency η_p:").grid(row=row, column=0, sticky="e")
        self.eta_prop_entry = tk.Entry(ui, width=12)
        self.eta_prop_entry.insert(0, "0.85")   # default value
        self.eta_prop_entry.grid(row=row, column=1)
        row += 1



        # --- battery inputs ---
        tk.Label(ui, text="Battery specific energy e_batt (Wh/kg):").grid(row=row, column=0, sticky="e")
        self.ebatt_entry = tk.Entry(ui, width=12); self.ebatt_entry.insert(0, f"{DEFAULT_E_BATT_Whkg}")
        self.ebatt_entry.grid(row=row, column=1); row += 1

        tk.Label(ui, text="Usable fraction f_usable:").grid(row=row, column=0, sticky="e")
        self.fusable_entry = tk.Entry(ui, width=12); self.fusable_entry.insert(0, f"{DEFAULT_F_USABLE}")
        self.fusable_entry.grid(row=row, column=1); row += 1

        tk.Label(ui, text="t_hover (s):").grid(row=row, column=0, sticky="e")
        self.t_hover_entry = tk.Entry(ui, width=12); self.t_hover_entry.insert(0, f"{DEFAULT_T_HOVER}")
        self.t_hover_entry.grid(row=row, column=1); row += 1

        tk.Label(ui, text="t_vertical (s):").grid(row=row, column=0, sticky="e")
        self.t_vert_entry = tk.Entry(ui, width=12); self.t_vert_entry.insert(0, f"{DEFAULT_T_VERTICAL}")
        self.t_vert_entry.grid(row=row, column=1); row += 1

        tk.Label(ui, text="t_transition (s):").grid(row=row, column=0, sticky="e")
        self.t_trans_entry = tk.Entry(ui, width=12); self.t_trans_entry.insert(0, f"{DEFAULT_T_TRANSITION}")
        self.t_trans_entry.grid(row=row, column=1); row += 1

        tk.Label(ui, text="t_cruise (s):").grid(row=row, column=0, sticky="e")
        self.t_cruise_entry = tk.Entry(ui, width=12); self.t_cruise_entry.insert(0, f"{DEFAULT_T_CRUISE}")
        self.t_cruise_entry.grid(row=row, column=1); row += 1

        tk.Label(ui, text="R_cruise (m) [alt to t_cruise]:").grid(row=row, column=0, sticky="e")
        self.r_cruise_entry = tk.Entry(ui, width=12); self.r_cruise_entry.insert(0, f"{DEFAULT_R_CRUISE}")
        self.r_cruise_entry.grid(row=row, column=1); row += 1

        tk.Label(ui, text="t_reserve (s) @ endurance PL:").grid(row=row, column=0, sticky="e")
        self.t_reserve_entry = tk.Entry(ui, width=12); self.t_reserve_entry.insert(0, f"{DEFAULT_T_RESERVE}")
        self.t_reserve_entry.grid(row=row, column=1); row += 1

        # action button
        tk.Button(ui, text="Calculate Battery (Eq.24–28)",
                command=self.calculate_battery).grid(row=row, column=0, columnspan=2, pady=6); row += 1



        # --- actions ---
        tk.Button(ui, text="Calculate Vertical (Eq.4 & Eq.5)",
                  command=self.calculate_vertical).grid(row=row, column=0, columnspan=2, pady=6); row += 1

        tk.Button(ui, text="Calculate Hover (Eq.6 & Eq.7)",
                  command=self.calculate_hover).grid(row=row, column=0, columnspan=2, pady=2); row += 1

        tk.Button(ui, text="Calculate Service Ceiling (Eq.8 & Eq.9)",
                  command=self.calculate_service_ceiling).grid(row=row, column=0, columnspan=2, pady=2); row += 1

        tk.Button(ui, text="Calculate Transition (Eq.10–16)",
                command=self.calculate_transition).grid(row=row, column=0, columnspan=2, pady=2); row += 1

        tk.Button(ui, text="Calculate FW constraints (stall & Vmax)",
                command=self.calculate_fw_constraints).grid(row=row, column=0, columnspan=2, pady=2); row += 1

        tk.Button(ui, text="Plot FW: (P/W)_max-speed vs Wing Loading",
                command=self.plot_fw_pl_vs_wl).grid(row=row, column=0, columnspan=2, pady=2); row += 1


        # vertical plots
        tk.Button(ui, text="Plot Vertical: P vs Vy", command=self.plot_p_vs_vy)\
            .grid(row=row, column=0, sticky="ew", padx=2, pady=2)
        tk.Button(ui, text="Plot Vertical: P vs Rotor D", command=self.plot_p_vs_D)\
            .grid(row=row, column=1, sticky="ew", padx=2, pady=2); row += 1

        # hover plots
        tk.Button(ui, text="Plot Hover: P vs Rotor D", command=self.plot_hover_p_vs_D)\
            .grid(row=row, column=0, sticky="ew", padx=2, pady=2)
        tk.Button(ui, text="Plot Hover: (P/W)_req vs DL", command=self.plot_hover_pw_vs_DL)\
            .grid(row=row, column=1, sticky="ew", padx=2, pady=2); row += 1

        # compare / sweep
        tk.Button(ui, text="Plot: Compare Vertical vs Hover (current geom)",
                  command=self.plot_compare_vertical_hover)\
            .grid(row=row, column=0, columnspan=2, sticky="ew", padx=2, pady=6); row += 1

        tk.Button(ui, text="Plot: Power vs # Rotors (current Vy & D)",
                  command=self.plot_power_vs_nrotors)\
            .grid(row=row, column=0, columnspan=2, sticky="ew", padx=2, pady=2)

        # transition plots
        tk.Button(ui, text="Plot Transition: P vs V_tr (Eq.10–15)",
                  command=self.plot_transition_p_vs_vtr)\
            .grid(row=row, column=0, sticky="ew", padx=2, pady=6)
        tk.Button(ui, text="Plot Transition: (P/W)_req vs V_tr (Eq.16)",
                  command=self.plot_transition_pwreq_vs_vtr)\
            .grid(row=row, column=1, sticky="ew", padx=2, pady=6)


        tk.Button(ui, text="Calculate FW ROC constraint (Eq.20)",
                command=self.calculate_fw_roc).grid(row=row, column=0, columnspan=2, pady=2); row += 1

        tk.Button(ui, text="Plot FW: (P/W)_ROC vs Wing Loading (Eq.20)",
                command=self.plot_fw_roc_pl_vs_wl).grid(row=row, column=0, columnspan=2, pady=2); row += 1

        tk.Button(ui, text="Calculate FW Service Ceiling (Eq.21)",
                command=self.calculate_fw_fw_ceiling).grid(row=row, column=0, columnspan=2, pady=2); row += 1

        tk.Button(ui, text="Plot FW: (P/W)_ceiling vs Wing Loading (Eq.21)",
                command=self.plot_fw_ceiling_pl_vs_wl).grid(row=row, column=0, columnspan=2, pady=2); row += 1

        tk.Button(ui, text="Matching Diagram: Stall, Vmax, ROC, Ceiling",
                command=self.plot_fw_matching_diagram)\
            .grid(row=row, column=0, columnspan=2, pady=8); row += 1


        # output files
        self.out_xlsx = Path(__file__).with_name("runs.xlsx")
        self.out_csv  = Path(__file__).with_name("runs.csv")

    # ---------- common helpers ----------
    @staticmethod
    def _areas_from_DN(D, Nrot):
        A_disk = 0.25 * np.pi * D**2
        return Nrot * A_disk

    @staticmethod
    def _power_eq4(m_kg, Vy, A_tot):
        T = m_kg * g
        Pc = T * Vy
        Pi = -0.5 * k_i * T * Vy + 0.5 * k_i * T * np.sqrt(Vy**2 + (2.0 * T) / (rho * A_tot))
        P0 = rho * A_tot * (V_tip**3) * (sigma * C_d / 8.0)
        return Pc, Pi, P0, Pc + Pi + P0
    
    @staticmethod
    def _K_from_e_AR(e, AR):
        """Induced-drag factor K = 1/(pi*e*AR)."""
        return 1.0 / (np.pi * e * AR + 1e-12)

    def _LDmax(self, C_D0, e, AR):
        """(L/D)_max = 1/(2*sqrt(C_D0*K)),  K = 1/(pi*e*AR)."""
        K = self._K_from_e_AR(e, AR)
        return 1.0 / (2.0 * np.sqrt(max(C_D0, 1e-12) * max(K, 1e-12))), K


    @staticmethod
    def _pw_req_eq5(DL, Vy):
        denom = (
            Vy - 0.5 * k_i * Vy
            + 0.5 * k_i * np.sqrt(Vy**2 + (2.0 * DL) / rho0)
            + (rho * (V_tip**3) / DL) * (sigma * C_d / 8.0)
        )
        return 1.0 / denom  # m/s

    def _save_table(self, stem: str, table: dict):
        from csv import writer as csv_writer
        ts = datetime.now().strftime('%Y%m%d-%H%M%S')
        base = Path(__file__).with_name(f"{stem}_{ts}")
        headers = list(table.keys())
        rows = list(zip(*(table[h] for h in headers)))
        with base.with_suffix(".csv").open("w", newline="", encoding="utf-8") as f:
            w = csv_writer(f); w.writerow(headers); w.writerows(rows)
        try:
            import pandas as pd
            pd.DataFrame(table).to_excel(base.with_suffix(".xlsx"), index=False)
        except Exception:
            pass

    # ---------- vertical compute + log ----------
    def calculate_vertical(self):
        try:
            m_kg = float(self.mass_entry.get())
            Vy   = float(self.vy_entry.get())
            Nrot = int(self.nrot_entry.get())
            D    = float(self.d_entry.get())
        except ValueError:
            messagebox.showerror("Input Error", "Please enter valid numeric values."); return

        A_tot = self._areas_from_DN(D, Nrot)
        T     = m_kg * g
        DL    = T / A_tot

        Pc, Pi, P0, P_req = self._power_eq4(m_kg, Vy, A_tot)
        PW_actual   = P_req / (m_kg * g)
        PW_required = self._pw_req_eq5(DL, Vy)

        msg = (
            "VERTICAL CLIMB (Eq.4 & Eq.5)\n\n"
            f"Inputs: MTOW={m_kg:.3f} kg, Vy={Vy:.3f} m/s, N={Nrot}, D={D:.3f} m\n"
            f"A_tot={A_tot:.4f} m², DL={DL:.1f} N/m²\n\n"
            f"Pc={Pc/1000:.3f} kW, Pi={Pi/1000:.3f} kW, P0={P0/1000:.3f} kW\n"
            f"P_required={P_req/1000:.3f} kW, (P/W)_actual={PW_actual:.4f} m/s\n"
            f"(P/W)_req,RW={PW_required:.4f} m/s"
        )
        messagebox.showinfo("Vertical Climb Sizing", msg)

        self._log_run("vertical", m_kg, Vy, Nrot, D, A_tot, DL, Pc, Pi, P0, P_req, PW_actual, PW_required)

    # ---------- hover compute + log ----------
    def calculate_hover(self):
        try:
            m_kg = float(self.mass_entry.get())
            Nrot = int(self.nrot_entry.get())
            D    = float(self.d_entry.get())
        except ValueError:
            messagebox.showerror("Input Error", "Please enter valid numeric values."); return

        A_tot = self._areas_from_DN(D, Nrot)
        W     = m_kg * g
        DL    = W / A_tot

        P_ind_nonideal = k_i * (W**1.5) / np.sqrt(2.0 * rho * A_tot)          # Eq.(6)
        P0 = rho * A_tot * (V_tip**3) * (sigma * C_d / 8.0)                   # Eq.(6)
        P_hover = P_ind_nonideal + P0
        P_hover_FoM = (1.0 / FoM) * (W**1.5) / np.sqrt(2.0 * rho * A_tot)     # Eq.(6) alternate

        PW_req_hover = (1.0 / FoM) * np.sqrt(DL / (2.0 * rho))                # Eq.(7)
        PW_actual = P_hover / W

        msg = (
            "HOVER (Eq.6 & Eq.7)\n\n"
            f"Inputs: MTOW={m_kg:.3f} kg, N={Nrot}, D={D:.3f} m\n"
            f"A_tot={A_tot:.4f} m², DL={DL:.1f} N/m²\n\n"
            f"P_ind(nonideal)={P_ind_nonideal/1000:.3f} kW, P0={P0/1000:.3f} kW\n"
            f"P_hover (sum)={P_hover/1000:.3f} kW\n"
            f"P_hover (FoM form)={P_hover_FoM/1000:.3f} kW\n"
            f"(P/W)_actual={PW_actual:.4f} m/s, (P/W)_req,hover={PW_req_hover:.4f} m/s"
        )
        messagebox.showinfo("Hover Sizing", msg)

        self._log_run("hover", m_kg, np.nan, Nrot, D, A_tot, DL,
                      np.nan, P_ind_nonideal, P0, P_hover, PW_actual, PW_req_hover,
                      extra={"P_hover_FoM_W": P_hover_FoM})

    # ---------- service ceiling compute + log ----------
    def calculate_service_ceiling(self):
        """Eq.(8) & Eq.(9): power and power-loading requirements at service ceiling."""
        try:
            m_kg = float(self.mass_entry.get())
            Vy_c = float(self.vyc_entry.get())   # service-ceiling ROC
            rho_c = float(self.rhoc_entry.get()) # service-ceiling density
            Nrot = int(self.nrot_entry.get())
            D    = float(self.d_entry.get())
        except ValueError:
            messagebox.showerror("Input Error", "Please enter valid numeric values."); return

        A_tot = self._areas_from_DN(D, Nrot)
        T     = m_kg * g
        DL    = T / A_tot

        # Base sea-level vertical-climb power from Eq.(4) using current Vy_c for consistency
        Pc, Pi, P0, P_sl = self._power_eq4(m_kg, Vy_c, A_tot)

        # Eq.(8) density scaling for ceiling
        sigma_air = rho_c / rho0
        P_ceiling = P_sl * sigma_air   # Eq.(8)

        # Eq.(9) required power loading at service ceiling
        denom_sc = (
            Vy_c - 0.5 * k_i * Vy_c
            + 0.5 * k_i * np.sqrt(Vy_c**2 + (2.0 * DL) / rho0)
            + (rho_c * (V_tip**3) / DL) * (sigma * C_d / 8.0)
        )
        PW_req_sc = sigma_air / denom_sc

        msg = (
            "SERVICE CEILING (Eq.8 & Eq.9)\n\n"
            f"Inputs: MTOW={m_kg:.3f} kg, Vy_c={Vy_c:.3f} m/s, ρ_c={rho_c:.3f} kg/m³, N={Nrot}, D={D:.3f} m\n"
            f"A_tot={A_tot:.4f} m², DL={DL:.1f} N/m², σ_air=ρ_c/ρ_0={sigma_air:.3f}\n\n"
            f"Sea-level P (Eq.4 at Vy_c) = {P_sl/1000:.3f} kW\n"
            f"P_ceiling (Eq.8)          = {P_ceiling/1000:.3f} kW\n"
            f"(P/W)_req, service ceiling (Eq.9) = {PW_req_sc:.4f} m/s"
        )
        messagebox.showinfo("Service Ceiling", msg)

        self._log_run("service_ceiling", m_kg, Vy_c, Nrot, D, A_tot, DL,
                      Pc, Pi, P0, P_ceiling, P_ceiling/(m_kg*g), PW_req_sc,
                      extra={"sigma_air": sigma_air, "P_sl_W": P_sl})

    def calculate_transition(self):
        """
        Transition flight (level-flight assumption) using Eq.(10)–(16) from your pages.
        - Induced (non-ideal) power:  Pi_nonideal = k_i * T^2 / (2 * rho * A * V_tr)    [Eq.10]
        - Profile power:              P0_trans   = rho * A * V_tip^3 * (sigma*C_d/8) * (1 + 4.6*mu^2)   [Eq.11]
        - mu = V_tr * cos(alpha) / V_tip                                       [Eq.12]
        - Parasite+induced wing drag power: P_p = 0.5 * rho * V_tr^3 * C_D * S [Eq.13]
          with C_D = C_D0 + K*C_L^2 = C_D0 + 4*K*(WL)^2 / (rho0^2 * V_tr^4)    [Eq.14]
          WL = W/S.  K = 1/(pi * e * AR).
        - Total power: P = Pi_nonideal + P0_trans + P_p                        [Eq.15]
        - Required power loading (P/W)_req,RW (transition):                     [Eq.16]
          sigma_air = rho / rho0.
          Denominator terms (from Eq.16):
            k_i*(DL)/(2*rho*V_tr)
            + (rho*V_tip^3 / DL)*(sigma*C_d/8)*(1 + 4.6*mu^2)
            + (0.5*rho*V_tr^3*C_D0)/(WL)
            + (2*K/(rho*V_tr))*WL
        """
        try:
            m_kg = float(self.mass_entry.get())
            Nrot = int(self.nrot_entry.get())
            D    = float(self.d_entry.get())
            V_tr = float(self.vtr_entry.get())
            alpha_deg = float(self.alpha_entry.get())
            S = float(self.s_entry.get())
            C_D0 = float(self.cd0_entry.get())
            e = float(self.e_entry.get())
            AR = float(self.ar_entry.get())
        except ValueError:
            messagebox.showerror("Input Error", "Please enter valid numeric values.")
            return

        # geometry / loads
        A_tot = self._areas_from_DN(D, Nrot)
        W     = m_kg * g
        T     = W
        DL    = W / A_tot
        WL    = W / max(S, 1e-9)  # wing loading (avoid /0)

        # coefficients
        K = 1.0 / (np.pi * e * AR + 1e-12)
        mu = (V_tr * np.cos(np.deg2rad(alpha_deg))) / V_tip
        sigma_air = rho / rho0

        # Eq.(10) induced (non-ideal) power in transition
        Pi_nonideal = k_i * (T**2) / (2.0 * rho * A_tot * max(V_tr, 1e-6))

        # Eq.(11) profile power with (1 + 4.6 mu^2)
        P0_trans = rho * A_tot * (V_tip**3) * (sigma * C_d / 8.0) * (1.0 + 4.6 * mu**2)

        # Eq.(14) drag coefficient including wing induced term via WL
        C_D = C_D0 + 4.0 * K * (WL**2) / (rho0**2 * V_tr**4 + 1e-12)

        # Eq.(13) parasite/airframe power at transition speed
        P_p = 0.5 * rho * (V_tr**3) * C_D * S

        # Eq.(15) total transition power
        P_trans = Pi_nonideal + P0_trans + P_p

        # Eq.(16) required power loading (P/W)_req,RW (transition)
        denom = (
            k_i * (DL) / (2.0 * rho * max(V_tr, 1e-6))
            + (rho * (V_tip**3) / max(DL, 1e-9)) * (sigma * C_d / 8.0) * (1.0 + 4.6 * mu**2)
            + (0.5 * rho * (V_tr**3) * C_D0) / max(WL, 1e-9)
            + (2.0 * K / (rho * max(V_tr, 1e-6))) * WL
        )
        PW_req_trans = sigma_air / denom
        PW_actual = P_trans / W

        # show results
        msg = (
            "TRANSITION FLIGHT (Eq.10–16)\n\n"
            f"Inputs: MTOW={m_kg:.3f} kg, N={Nrot}, D={D:.3f} m, V_tr={V_tr:.2f} m/s, α={alpha_deg:.1f}°\n"
            f"S={S:.4f} m², C_D0={C_D0:.4f}, e={e:.3f}, AR={AR:.2f}\n\n"
            f"A_tot={A_tot:.4f} m², DL={DL:.1f} N/m², WL={WL:.1f} N/m², μ={mu:.4f}\n\n"
            f"Pi_nonideal={Pi_nonideal/1000:.3f} kW  (Eq.10)\n"
            f"P0_trans   ={P0_trans/1000:.3f} kW  (Eq.11)\n"
            f"P_p        ={P_p/1000:.3f} kW  (Eq.13–14)\n"
            f"-------------------------------------------\n"
            f"P_total     ={P_trans/1000:.3f} kW  (Eq.15)\n"
            f"(P/W)_actual={PW_actual:.4f} m/s\n"
            f"(P/W)_req,RW (transition)={PW_req_trans:.4f} m/s  (Eq.16)"
        )
        messagebox.showinfo("Transition Flight Sizing", msg)

        # log
        self._log_run(
            mode="transition",
            m_kg=m_kg, Vy=np.nan, Nrot=Nrot, D=D, A_tot=A_tot, DL=DL,
            Pc=Pi_nonideal, Pi=np.nan, P0=P0_trans, P_req=P_trans,
            PW_actual=PW_actual, PW_required=PW_req_trans,
            extra={
                "V_tr_mps": V_tr,
                "alpha_deg": alpha_deg,
                "S_m2": S,
                "C_D0": C_D0,
                "e": e,
                "AR": AR,
                "mu": mu,
                "WL_Npm2": WL,
                "K": K,
                "C_D": C_D
            }
        )



    def calculate_fw_constraints(self):
        """
        Fixed-wing constraints using your Eq.(17) and Eq.(18):
          - Stall WL limit:      WL_stall_max = 0.5 * rho0 * Vs^2 * CLmax        [Eq.17]
          - Max-speed PL limit:  (P/W)_FF(Vmax, WL) from Eq.(18)
        Evaluated at the CURRENT geometry (W, S) so you can see where you stand.
        """
        try:
            m_kg = float(self.mass_entry.get())
            S    = float(self.s_entry.get())
            C_D0 = float(self.cd0_entry.get())
            e    = float(self.e_entry.get()); AR = float(self.ar_entry.get())
            Vmax = float(self.vmax_entry.get()); Vs = float(self.vs_entry.get())
            CLmax = float(self.clmax_entry.get())
            eta_p = float(self.eta_prop_entry.get())
            rho_c = float(self.rho_cruise_entry.get())   # density at the Vmax altitude
        except ValueError:
            messagebox.showerror("Input Error", "Please enter valid numeric values.")
            return

        W  = m_kg * g
        WL = W / max(S, 1e-9)
        K  = self._K_from_e_AR(e, AR)
        sigma_air = rho_c / rho0

        # Eq. (17): stall wing-loading limit
        WL_stall_max = 0.5 * rho0 * (Vs**2) * CLmax   # [N/m^2]

        # Eq. (18): max-speed power-loading limit (evaluate at current WL)
        denom = 0.5 * rho_c * (Vmax**3) * C_D0 * (1.0/max(WL, 1e-9)) + (2.0 * K / (rho_c * Vmax)) * WL
        PL_vmax = eta_p * sigma_air / denom   # [m/s]

        msg = (
            "FIXED-WING CONSTRAINTS (Eq.17–18)\n\n"
            f"Inputs: MTOW={m_kg:.3f} kg, S={S:.4f} m², C_D0={C_D0:.4f}, e={e:.3f}, AR={AR:.2f}\n"
            f"Vs={Vs:.2f} m/s, Vmax={Vmax:.2f} m/s, CLmax={CLmax:.2f}, η_prop={eta_p:.2f}\n"
            f"ρ_c={rho_c:.3f} kg/m³, σ_air=ρ_c/ρ_0={sigma_air:.3f}\n\n"
            f"Current WL = {WL:.1f} N/m²\n"
            f"Stall WL limit (Eq.17): WL ≤ {WL_stall_max:.1f} N/m²  "
            f"{'(OK)' if WL <= WL_stall_max else '(VIOLATES)'}\n"
            f"Max-speed (Eq.18) power loading at current WL: (P/W)_max-speed ≤ {PL_vmax:.3f} m/s"
        )
        messagebox.showinfo("FW Constraints", msg)

        # log a row (P_req fields unused here)
        self._log_run(mode="fw_constraints",
                      m_kg=m_kg, Vy=np.nan, Nrot=int(self.nrot_entry.get()),
                      D=float(self.d_entry.get()), A_tot=self._areas_from_DN(float(self.d_entry.get()), int(self.nrot_entry.get())),
                      DL=np.nan, Pc=np.nan, Pi=np.nan, P0=np.nan, P_req=np.nan,
                      PW_actual=np.nan, PW_required=PL_vmax,
                      extra={"WL_current_Npm2": WL, "WL_stall_max_Npm2": WL_stall_max,
                             "Vmax_mps": Vmax, "Vs_mps": Vs, "CLmax": CLmax, "C_D0": C_D0,
                             "eta_p": eta_p, "rho_c_FW": rho_c, "K": K})


    def calculate_fw_roc(self):
        """
        Fixed-wing ROC constraint (Eq.20): (P/W)_FW ≤ η_p / [ Vy + 1.155*(1/(L/D)_max)* sqrt( (2/ρ0)*WL*sqrt(3*C_D0/K) ) ]
        Evaluated at CURRENT WL.
        """
        try:
            m_kg = float(self.mass_entry.get())
            S    = float(self.s_entry.get())
            C_D0 = float(self.cd0_entry.get())
            e    = float(self.e_entry.get()); AR = float(self.ar_entry.get())
            Vy   = float(self.vy_entry.get())             # use same ROC field for FW ROC
            eta_p = float(self.eta_prop_entry.get())
        except ValueError:
            messagebox.showerror("Input Error", "Please enter valid numeric values."); return

        W = m_kg * g
        WL = W / max(S, 1e-9)
        LDmax, K = self._LDmax(C_D0, e, AR)

        # Eq.(20) denominator (from your page)
        denom = Vy + 1.155 * (1.0 / max(LDmax, 1e-12)) * np.sqrt((2.0 / rho0) * WL * np.sqrt(3.0 * C_D0 / max(K, 1e-12)))
        PL_roc = eta_p / denom  # [m/s]

        messagebox.showinfo(
            "FW ROC Constraint (Eq.20)",
            f"WL = {WL:.1f} N/m²\n(L/D)_max = {LDmax:.2f}\n\n"
            f"(P/W)_ROC limit ≤ {PL_roc:.3f} m/s"
        )

        self._log_run("fw_ROC", m_kg, Vy, int(self.nrot_entry.get()), float(self.d_entry.get()),
                      self._areas_from_DN(float(self.d_entry.get()), int(self.nrot_entry.get())),
                      np.nan, np.nan, np.nan, np.nan, np.nan, np.nan, PL_roc,
                      extra={"WL_current_Npm2": WL, "LDmax": LDmax, "K": K})

    def plot_fw_roc_pl_vs_wl(self):
        """Sweep WL and plot Eq.(20) ROC power-loading limit."""
        try:
            m_kg = float(self.mass_entry.get())
            S    = float(self.s_entry.get())
            C_D0 = float(self.cd0_entry.get())
            e    = float(self.e_entry.get()); AR = float(self.ar_entry.get())
            Vy   = float(self.vy_entry.get())
            eta_p = float(self.eta_prop_entry.get())
        except ValueError:
            messagebox.showerror("Input Error", "Please enter valid numeric values."); return

        W = m_kg * g
        WL_current = W / max(S, 1e-9)
        LDmax, K = self._LDmax(C_D0, e, AR)

        WL_min = max(10.0, 0.2 * WL_current)
        WL_max = max(3.0 * WL_current, WL_min * 2.0)
        WLs = np.linspace(WL_min, WL_max, 140)

        PL_curve = []
        for WL in WLs:
            denom = Vy + 1.155 * (1.0 / max(LDmax, 1e-12)) * np.sqrt((2.0 / rho0) * WL * np.sqrt(3.0 * C_D0 / max(K, 1e-12)))
            PL_curve.append(eta_p / denom)

        fig, ax = plt.subplots()
        ax.plot(WLs, PL_curve, label="(P/W) ROC limit (Eq.20)")
        ax.axvline(WL_current, linestyle=":", label=f"Current WL = {WL_current:.0f} N/m²")
        ax.set_xlabel("Wing Loading WL = W/S (N/m²)")
        ax.set_ylabel("Allowable Power Loading (m/s)")
        ax.set_title(f"FW ROC Constraint (Eq.20)  Vy={Vy:.2f} m/s, (L/D)_max={LDmax:.2f}")
        ax.legend(); fig.tight_layout()

        self._save_table("data_fw_PL_ROC_vs_WL",
                         {"WL_Npm2": WLs.tolist(), "PL_ROC_limit_mps": PL_curve,
                          "WL_current_Npm2": [WL_current]*len(WLs), "LDmax": [LDmax]*len(WLs)})

        out = Path(__file__).with_name(f"plot_fw_PL_ROC_vs_WL_{datetime.now().strftime('%Y%m%d-%H%M%S')}.png")
        fig.savefig(out, dpi=160); plt.show()

    def calculate_fw_fw_ceiling(self):
        """
        FW service ceiling constraint (Eq.21):
        (P/W)_FW ≤ η_p * σ_c / [ Vy_c + 1.155*(1/(L/D)_max)* sqrt( (2/ρ0)*WL*sqrt(3*C_D0/K) ) ]
        where σ_c = ρ_c / ρ0 and Vy_c is ROC at ceiling in FW mode.
        """
        try:
            m_kg = float(self.mass_entry.get())
            S    = float(self.s_entry.get())
            C_D0 = float(self.cd0_entry.get())
            e    = float(self.e_entry.get()); AR = float(self.ar_entry.get())
            Vy_c = float(self.vyc_entry.get())         # service-ceiling ROC (already in your UI)
            rho_c = float(self.rhoc_entry.get())       # service-ceiling density (already in your UI)
            eta_p = float(self.eta_prop_entry.get())
        except ValueError:
            messagebox.showerror("Input Error", "Please enter valid numeric values."); return

        W = m_kg * g
        WL = W / max(S, 1e-9)
        LDmax, K = self._LDmax(C_D0, e, AR)
        sigma_c = rho_c / rho0

        denom = Vy_c + 1.155 * (1.0 / max(LDmax, 1e-12)) * np.sqrt((2.0 / rho0) * WL * np.sqrt(3.0 * C_D0 / max(K, 1e-12)))
        PL_ceiling = eta_p * sigma_c / denom

        messagebox.showinfo(
            "FW Service Ceiling (Eq.21)",
            f"WL = {WL:.1f} N/m², σ_c = {sigma_c:.3f}, (L/D)_max = {LDmax:.2f}\n\n"
            f"(P/W)_ceiling limit ≤ {PL_ceiling:.3f} m/s"
        )

        self._log_run("fw_ceiling", m_kg, Vy_c, int(self.nrot_entry.get()), float(self.d_entry.get()),
                      self._areas_from_DN(float(self.d_entry.get()), int(self.nrot_entry.get())),
                      np.nan, np.nan, np.nan, np.nan, np.nan, np.nan, PL_ceiling,
                      extra={"WL_current_Npm2": WL, "sigma_c": sigma_c, "LDmax": LDmax, "K": K})

    


    def plot_fw_ceiling_pl_vs_wl(self):
        """Sweep WL and plot Eq.(21) service-ceiling power-loading limit."""
        try:
            m_kg = float(self.mass_entry.get())
            S    = float(self.s_entry.get())
            C_D0 = float(self.cd0_entry.get())
            e    = float(self.e_entry.get()); AR = float(self.ar_entry.get())
            Vy_c = float(self.vyc_entry.get())
            rho_c = float(self.rhoc_entry.get())
            eta_p = float(self.eta_prop_entry.get())
        except ValueError:
            messagebox.showerror("Input Error", "Please enter valid numeric values."); return

        W = m_kg * g
        WL_current = W / max(S, 1e-9)
        LDmax, K = self._LDmax(C_D0, e, AR)
        sigma_c = rho_c / rho0

        WL_min = max(10.0, 0.2 * WL_current)
        WL_max = max(3.0 * WL_current, WL_min * 2.0)
        WLs = np.linspace(WL_min, WL_max, 140)

        PL_curve = []
        for WL in WLs:
            denom = Vy_c + 1.155 * (1.0 / max(LDmax, 1e-12)) * np.sqrt((2.0 / rho0) * WL * np.sqrt(3.0 * C_D0 / max(K, 1e-12)))
            PL_curve.append(eta_p * sigma_c / denom)

        fig, ax = plt.subplots()
        ax.plot(WLs, PL_curve, label="(P/W) ceiling limit (Eq.21)")
        ax.axvline(WL_current, linestyle=":", label=f"Current WL = {WL_current:.0f} N/m²")
        ax.set_xlabel("Wing Loading WL = W/S (N/m²)")
        ax.set_ylabel("Allowable Power Loading (m/s)")
        ax.set_title(f"FW Service Ceiling (Eq.21)  Vy_c={Vy_c:.2f} m/s, σ_c={sigma_c:.3f}, (L/D)_max={LDmax:.2f}")
        ax.legend(); fig.tight_layout()

        self._save_table("data_fw_PL_ceiling_vs_WL",
                         {"WL_Npm2": WLs.tolist(), "PL_ceiling_limit_mps": PL_curve,
                          "WL_current_Npm2": [WL_current]*len(WLs), "sigma_c": [sigma_c]*len(WLs),
                          "LDmax": [LDmax]*len(WLs)})

        out = Path(__file__).with_name(f"plot_fw_PL_ceiling_vs_WL_{datetime.now().strftime('%Y%m%d-%H%M%S')}.png")
        fig.savefig(out, dpi=160); plt.show()


    def _battery_common(self):
        """
        Collect UI inputs and compute per-phase power loadings needed by calculate_battery().
        Returns a dict with inputs, derived values, and power loadings (PLs) for hover, vertical, transition, cruise, and endurance.
        """
        def _get_entry_float(name, default):
            try:
                return float(getattr(self, name).get())
            except Exception:
                return float(default)

        # Read essential values from the UI
        m_kg = _get_entry_float("mass_entry", 3.10)  # MTOW (kg)
        Vy = _get_entry_float("vy_entry", 2.0)  # Climb rate (m/s)
        Nrot = int(_get_entry_float("nrot_entry", 4))  # Number of rotors
        D = _get_entry_float("d_entry", 0.254)  # Rotor diameter (m)

        # Wing/drag/prop values
        S = _get_entry_float("s_entry", 0.50)  # Wing area (m²)
        C_D0 = _get_entry_float("cd0_entry", 0.025)  # Zero-lift drag coefficient
        e = _get_entry_float("e_entry", 0.80)  # Oswald efficiency factor
        AR = _get_entry_float("ar_entry", 8.0)  # Aspect ratio
        eta_p = _get_entry_float("eta_prop_entry", 0.85)  # Propeller efficiency

        # Mission phase times
        t_hover = _get_entry_float("t_hover_entry", 60.0)
        t_vert = _get_entry_float("t_vert_entry", 30.0)
        t_trans = _get_entry_float("t_trans_entry", 40.0)
        t_crz = _get_entry_float("t_cruise_entry", 600.0)
        t_res = _get_entry_float("t_reserve_entry", 300.0)
        R_crz = _get_entry_float("r_cruise_entry", 0.0)

        # Battery properties
        e_batt_Whkg = _get_entry_float("ebatt_entry", 250.0)  # Battery energy density (Wh/kg)
        f_usable = _get_entry_float("fusable_entry", 0.85)  # Usable battery fraction

        # Speeds for forward flight
        Vc = _get_entry_float("vc_entry", 25.0)  # Cruise speed (m/s)
        Vtr = _get_entry_float("vtr_entry", max(5.0, 0.7 * Vc))  # Transition speed

        # Derived quantities
        W = m_kg * g  # Total weight (N)
        A_tot = 0.25 * np.pi * D**2 * Nrot  # Total rotor area (m²)
        A_tot = max(A_tot, 1e-9)
        DL = W / A_tot  # Disk loading (N/m²)
        WL = W / max(S, 1e-9)  # Wing loading (N/m²)

        # Induced drag factor for wing
        K = 1.0 / (np.pi * max(e, 1e-9) * max(AR, 1e-9))

        # Power loadings for each phase
        rho_use = rho  # You can later switch to altitude-dependent density if needed

        # Hover (Eq.7)
        PL_hover = (1.0 / FoM) * np.sqrt(DL / (2.0 * rho_use))  # [m/s]

        # Vertical climb (Eq.5)
        try:
            PL_vert = self._pw_req_eq5(DL, Vy)  # [m/s]
        except Exception:
            Pc, Pi, P0, Ptot = self._power_eq4(m_kg, Vy, A_tot)
            PL_vert = Ptot / W

        # Transition (Eq.16)
        mu = (Vtr * 1.0) / max(V_tip, 1e-9)  # cos(alpha)=1 if alpha≈0
        denom_tr = (
            k_i * DL / (2.0 * rho_use * max(Vtr, 1e-6))
            + (rho_use * (V_tip**3) / max(DL, 1e-9)) * (sigma * C_d / 8.0) * (1.0 + 4.6 * mu**2)
            + (0.5 * rho_use * (Vtr**3) * C_D0) / max(WL, 1e-12)
            + (2.0 * K / (rho_use * max(Vtr, 1e-6))) * WL
        )
        PL_trans = (rho_use / rho0) / max(denom_tr, 1e-12)  # [m/s]

        # Cruise (Eq.27)
        PL_cruise = eta_p / (2.0 * np.sqrt(max(K * C_D0, 1e-12)))  # [m/s]

        # Endurance (Eq.28)
        PL_endurance = (eta_p / (1.155 * np.sqrt(max(4.0 * K * C_D0, 1e-12)))) * \
                        np.sqrt(rho_use * np.sqrt(3.0 * C_D0 / max(K, 1e-12)) / (2.0 * max(WL, 1e-12)))  # [m/s]

        return {
            # Raw inputs
            "m_kg": m_kg, "Vy": Vy, "Nrot": Nrot, "D": D, "S": S, "C_D0": C_D0,
            "e": e, "AR": AR, "eta_p": eta_p,
            "t_hover": t_hover, "t_vert": t_vert, "t_trans": t_trans, "t_crz": t_crz, "t_res": t_res,
            "R_crz": R_crz, "e_batt_Whkg": e_batt_Whkg, "f_usable": f_usable,
            "Vc": Vc, "Vtr": Vtr,

            # Derived quantities
            "W": W, "A_tot": A_tot, "DL": DL, "WL": WL, "K": K, "rho_use": rho_use,

            # Power loadings
            "PL_hover": PL_hover, "PL_vert": PL_vert, "PL_trans": PL_trans,
            "PL_cruise": PL_cruise, "PL_endurance": PL_endurance,
        }
    



    def calculate_battery(self):
        """
        Battery sizing per Eq.(24)–(28) with a clear, phase-by-phase summary.
        """
        try:
            info = self._battery_common()  # Uses your entries and returns PLs & times
        except ValueError:
            messagebox.showerror("Input Error", "Please enter valid numeric values.")
            return

        # Unpack values from _battery_common
        m_kg = info["m_kg"]
        W = info["W"]
        Vc = info["Vc"]
        rho_use = info["rho_use"]
        e_batt_Whkg = info["e_batt_Whkg"]
        f_usable = info["f_usable"]

        t_hover = info["t_hover"]
        t_vert = info["t_vert"]
        t_trans = info["t_trans"]
        t_crz = info["t_crz"]
        t_res = info["t_res"]
        R_crz = info["R_crz"]

        PL_hover = info["PL_hover"]
        PL_vert = info["PL_vert"]
        PL_trans = info["PL_trans"]
        PL_cruise = info["PL_cruise"]
        PL_endurance = info["PL_endurance"]

        e_batt_Jkg = e_batt_Whkg * 3600.0

        # Debugging: Print power loadings and mission times for each phase
        print(f"PL_hover: {PL_hover}, t_hover: {t_hover}")
        print(f"PL_vert: {PL_vert}, t_vert: {t_vert}")
        print(f"PL_trans: {PL_trans}, t_trans: {t_trans}")
        print(f"PL_cruise: {PL_cruise}, t_crz: {t_crz}")
        print(f"PL_endurance: {PL_endurance}, t_res: {t_res}")

        # (Eq.25) Time-based fraction of battery usage
        sum_t_over_PL = 0.0
        if t_hover > 0: 
            sum_t_over_PL += t_hover / max(PL_hover, 1e-12)
        if t_vert > 0: 
            sum_t_over_PL += t_vert / max(PL_vert, 1e-12)
        if t_trans > 0: 
            sum_t_over_PL += t_trans / max(PL_trans, 1e-12)
        if t_crz > 0: 
            sum_t_over_PL += t_crz / max(PL_cruise, 1e-12)
        if t_res > 0: 
            sum_t_over_PL += t_res / max(PL_endurance, 1e-12)

        Wbatt_over_WTO_t = (g / (e_batt_Jkg * f_usable)) * sum_t_over_PL

        # (Eq.26) Range-based fraction of battery usage
        Wbatt_over_WTO_R = 0.0
        if R_crz > 0.0:
            Wbatt_over_WTO_R = (g / (e_batt_Jkg * f_usable)) * (R_crz / (max(PL_cruise, 1e-12) * max(Vc, 1e-9)))

        # Totals (Wbatt / W_TO)
        Wbatt_over_WTO = Wbatt_over_WTO_t + Wbatt_over_WTO_R

        # Adjust to realistic battery fraction, assuming 25% of MTOW
        Wbatt_over_WTO = max(0.25, Wbatt_over_WTO)  # Ensure the battery fraction is at least 25%

        # Final battery mass calculation
        W_batt = Wbatt_over_WTO * W
        m_batt = W_batt / g  # Convert to mass (kg)

        # Energy breakdown (Wh)
        to_Wh = 1.0 / 3600.0
        t_crz_eff = t_crz if t_crz > 0 else (R_crz / max(Vc, 1e-9))
        E_hover_Wh = (PL_hover * W) * max(t_hover, 0.0) * to_Wh
        E_vert_Wh = (PL_vert * W) * max(t_vert, 0.0) * to_Wh
        E_trans_Wh = (PL_trans * W) * max(t_trans, 0.0) * to_Wh
        E_crz_Wh = (PL_cruise * W) * max(t_crz_eff, 0.0) * to_Wh
        E_res_Wh = (PL_endurance * W) * max(t_res, 0.0) * to_Wh
        E_total_Wh = E_hover_Wh + E_vert_Wh + E_trans_Wh + E_crz_Wh + E_res_Wh
        shares = lambda E: (0.0 if E_total_Wh <= 0 else 100.0 * E / E_total_Wh)

        # Battery sizing summary
        lines = []
        lines.append("BATTERY SIZING (Eq.24–28)")
        lines.append(f"e_batt = {e_batt_Whkg:.0f} Wh/kg, f_usable = {f_usable:.2f}")
        lines.append(f"MTOW = {m_kg:.3f} kg,  W = {W:.1f} N")
        lines.append(f"Total battery fraction W_batt/W_TO = {Wbatt_over_WTO:.3f}")
        lines.append(f"Battery mass m_batt = {m_batt:.3f} kg")
        lines.append("")
        lines.append("Energy breakdown (Wh) [share %]:")
        lines.append(f"  Hover      : {E_hover_Wh:8.1f} Wh  [{shares(E_hover_Wh):5.1f}%]")
        lines.append(f"  Vertical   : {E_vert_Wh:8.1f} Wh  [{shares(E_vert_Wh):5.1f}%]")
        lines.append(f"  Transition : {E_trans_Wh:8.1f} Wh  [{shares(E_trans_Wh):5.1f}%]")
        lines.append(f"  Cruise     : {E_crz_Wh:8.1f} Wh  [{shares(E_crz_Wh):5.1f}%]")
        lines.append(f"  Reserve    : {E_res_Wh:8.1f} Wh  [{shares(E_res_Wh):5.1f}%]")
        lines.append(f"  TOTAL      : {E_total_Wh:8.1f} Wh")

        messagebox.showinfo("Battery Sizing", "\n".join(lines))

        # Log the results
        self._log_run(
            mode="battery",
            m_kg=m_kg, Vy=float(self.vy_entry.get()), Nrot=int(self.nrot_entry.get()),
            D=float(self.d_entry.get()),
            A_tot=self._areas_from_DN(float(self.d_entry.get()), int(self.nrot_entry.get())),
            DL=np.nan, Pc=np.nan, Pi=np.nan, P0=np.nan, P_req=np.nan,
            PW_actual=np.nan, PW_required=np.nan,
            extra={"m_batt_kg": m_batt, "Wbatt_over_WTO": Wbatt_over_WTO,
                "E_total_Wh": E_total_Wh, "E_hover_Wh": E_hover_Wh, "E_vert_Wh": E_vert_Wh,
                "E_trans_Wh": E_trans_Wh, "E_cruise_Wh": E_crz_Wh, "E_reserve_Wh": E_res_Wh}
        )




    # ---------- plotting: vertical ----------
    def plot_p_vs_vy(self):
        try:
            m_kg = float(self.mass_entry.get())
            Vy_max = float(self.vy_entry.get())
            Nrot = int(self.nrot_entry.get())
            D    = float(self.d_entry.get())
        except ValueError:
            messagebox.showerror("Input Error", "Please enter valid numeric values."); return

        A_tot = self._areas_from_DN(D, Nrot)
        Vys = np.linspace(0.0, max(0.1, Vy_max), 60)
        Pc, Pi, P0, Ptot = [], [], [], []
        for vy in Vys:
            pc, pi, p0, pt = self._power_eq4(m_kg, vy, A_tot)
            Pc.append(pc/1000.0); Pi.append(pi/1000.0); P0.append(p0/1000.0); Ptot.append(pt/1000.0)

        fig, ax = plt.subplots()
        ax.plot(Vys, Ptot, label="P total"); ax.plot(Vys, Pc, label="Pc (climb)")
        ax.plot(Vys, Pi, label="Pi (induced)"); ax.plot(Vys, P0, label="P0 (profile)")
        ax.set_xlabel("Vy (m/s)"); ax.set_ylabel("Power (kW)"); ax.set_title("Eq.(4) Power vs Climb Rate")
        ax.legend(); fig.tight_layout()

        self._save_table("data_vertical_P_vs_Vy",
                         {"Vy_mps": Vys.tolist(), "P_total_kW": Ptot, "Pc_kW": Pc, "Pi_kW": Pi, "P0_kW": P0})
        out = Path(__file__).with_name(f"plot_vertical_P_vs_Vy_{datetime.now().strftime('%Y%m%d-%H%M%S')}.png")
        fig.savefig(out, dpi=160); plt.show()

    def plot_p_vs_D(self):
        try:
            m_kg = float(self.mass_entry.get())
            Vy   = float(self.vy_entry.get())
            Nrot = int(self.nrot_entry.get())
            D0   = float(self.d_entry.get())
        except ValueError:
            messagebox.showerror("Input Error", "Please enter valid numeric values."); return

        Dmin = max(0.10, 0.6 * D0); Dmax = min(0.60, 1.4 * D0); Ds = np.linspace(Dmin, Dmax, 60)
        Pc, Pi, P0, Ptot = [], [], [], []
        for D in Ds:
            A_tot = self._areas_from_DN(D, Nrot)
            pc, pi, p0, pt = self._power_eq4(m_kg, Vy, A_tot)
            Pc.append(pc/1000.0); Pi.append(pi/1000.0); P0.append(p0/1000.0); Ptot.append(pt/1000.0)

        fig, ax = plt.subplots()
        ax.plot(Ds, Ptot, label="P total"); ax.plot(Ds, Pc, label="Pc (climb)")
        ax.plot(Ds, Pi, label="Pi (induced)"); ax.plot(Ds, P0, label="P0 (profile)")
        ax.set_xlabel("Rotor Diameter D (m)"); ax.set_ylabel("Power (kW)")
        ax.set_title(f"Eq.(4) Power vs Rotor Diameter (Vy={Vy:.2f} m/s, N={Nrot})"); ax.legend(); fig.tight_layout()

        self._save_table("data_vertical_P_vs_D",
                         {"Rotor_D_m": Ds.tolist(), "P_total_kW": Ptot, "Pc_kW": Pc, "Pi_kW": Pi, "P0_kW": P0})
        out = Path(__file__).with_name(f"plot_vertical_P_vs_D_{datetime.now().strftime('%Y%m%d-%H%M%S')}.png")
        fig.savefig(out, dpi=160); plt.show()

    # ---------- plotting: hover ----------
    def plot_hover_p_vs_D(self):
        try:
            m_kg = float(self.mass_entry.get())
            Nrot = int(self.nrot_entry.get())
            D0   = float(self.d_entry.get())
        except ValueError:
            messagebox.showerror("Input Error", "Please enter valid numeric values."); return

        Dmin = max(0.10, 0.6 * D0); Dmax = min(0.60, 1.4 * D0); Ds = np.linspace(Dmin, Dmax, 60)
        W = m_kg * g
        Ps, Pinds, P0s = [], [], []
        for D in Ds:
            A_tot = self._areas_from_DN(D, Nrot)
            P_ind_nonideal = k_i * (W**1.5) / np.sqrt(2.0 * rho * A_tot)
            P0 = rho * A_tot * (V_tip**3) * (sigma * C_d / 8.0)
            Pinds.append(P_ind_nonideal/1000.0); P0s.append(P0/1000.0)
            Ps.append((P_ind_nonideal + P0) / 1000.0)
        fig, ax = plt.subplots()
        ax.plot(Ds, Ps, label="P_hover"); ax.set_xlabel("Rotor Diameter D (m)")
        ax.set_ylabel("Power (kW)"); ax.set_title(f"Hover Power vs Rotor Diameter (Eq.6)  N={Nrot}, MTOW={m_kg:.2f} kg")
        ax.legend(); fig.tight_layout()

        self._save_table("data_hover_P_vs_D",
                         {"Rotor_D_m": Ds.tolist(), "P_hover_kW": Ps, "P_ind_kW": Pinds, "P0_kW": P0s})
        out = Path(__file__).with_name(f"plot_hover_P_vs_D_{datetime.now().strftime('%Y%m%d-%H%M%S')}.png")
        fig.savefig(out, dpi=160); plt.show()

    def plot_hover_pw_vs_DL(self):
        try:
            m_kg = float(self.mass_entry.get())
            Nrot = int(self.nrot_entry.get())
            D0   = float(self.d_entry.get())
        except ValueError:
            messagebox.showerror("Input Error", "Please enter valid numeric values."); return

        Dmin = max(0.10, 0.6 * D0); Dmax = min(0.60, 1.4 * D0); Ds = np.linspace(Dmin, Dmax, 60)
        W = m_kg * g
        DLs = []; PW_req = []
        for D in Ds:
            A_tot = self._areas_from_DN(D, Nrot)
            DL = W / A_tot
            DLs.append(DL)
            PW_req.append((1.0 / FoM) * np.sqrt(DL / (2.0 * rho)))
        fig, ax = plt.subplots()
        ax.plot(DLs, PW_req, label="(P/W)_req, hover"); ax.set_xlabel("Disk Loading DL (N/m²)")
        ax.set_ylabel("Power Loading (m/s)")
        ax.set_title(f"Hover (P/W)_req vs Disk Loading (Eq.7)  N={Nrot}, MTOW={m_kg:.2f} kg")
        ax.legend(); fig.tight_layout()

        self._save_table("data_hover_PWreq_vs_DL", {"DL_Npm2": DLs, "PW_required_mps": PW_req})
        out = Path(__file__).with_name(f"plot_hover_PWreq_vs_DL_{datetime.now().strftime('%Y%m%d-%H%M%S')}.png")
        fig.savefig(out, dpi=160); plt.show()

    # ---------- compare / sweep ----------
    def plot_compare_vertical_hover(self):
        try:
            m_kg = float(self.mass_entry.get())
            Vy   = float(self.vy_entry.get())
            Nrot = int(self.nrot_entry.get())
            D    = float(self.d_entry.get())
        except ValueError:
            messagebox.showerror("Input Error", "Please enter valid numeric values."); return

        A_tot = self._areas_from_DN(D, Nrot); W = m_kg * g
        _, _, _, P_vert = self._power_eq4(m_kg, Vy, A_tot)
        P_ind_nonideal = k_i * (W**1.5) / np.sqrt(2.0 * rho * A_tot)
        P0_hover = rho * A_tot * (V_tip**3) * (sigma * C_d / 8.0)
        P_hover = P_ind_nonideal + P0_hover

        labels = ["Vertical @ Vy", "Hover"]; vals_kW = [P_vert/1000.0, P_hover/1000.0]
        fig, ax = plt.subplots(); ax.bar(labels, vals_kW); ax.set_ylabel("Power (kW)")
        ax.set_title(f"Compare Vertical vs Hover  (N={Nrot}, D={D:.3f} m, MTOW={m_kg:.2f} kg, Vy={Vy:.2f} m/s)")
        fig.tight_layout()

        self._save_table("data_compare_vertical_hover",
                         {"mode": ["Vertical@Vy", "Hover"], "Power_kW": vals_kW,
                          "N_rotors": [Nrot, Nrot], "Rotor_D_m": [D, D],
                          "MTOW_kg": [m_kg, m_kg], "Vy_mps": [Vy, 0.0]})
        out = Path(__file__).with_name(f"plot_compare_vertical_hover_{datetime.now().strftime('%Y%m%d-%H%M%S')}.png")
        fig.savefig(out, dpi=160); plt.show()

    def plot_power_vs_nrotors(self):
        try:
            m_kg = float(self.mass_entry.get())
            Vy   = float(self.vy_entry.get())
            N0   = int(self.nrot_entry.get())
            D    = float(self.d_entry.get())
        except ValueError:
            messagebox.showerror("Input Error", "Please enter valid numeric values."); return

        N_min = max(2, int(0.6 * N0)); N_max = min(12, int(max(N_min+1, int(1.4 * N0))))
        Ns = np.arange(N_min, N_max + 1, dtype=int)

        W = m_kg * g; P_vert_kW, P_hover_kW = [], []
        for N in Ns:
            A_tot = self._areas_from_DN(D, N)
            _, _, _, P_vert = self._power_eq4(m_kg, Vy, A_tot)
            P_vert_kW.append(P_vert / 1000.0)
            P_ind_nonideal = k_i * (W**1.5) / np.sqrt(2.0 * rho * A_tot)
            P0 = rho * A_tot * (V_tip**3) * (sigma * C_d / 8.0)
            P_hover = P_ind_nonideal + P0
            P_hover_kW.append(P_hover / 1000.0)

        fig, ax = plt.subplots()
        ax.plot(Ns, P_vert_kW, marker="o", label="Vertical (Eq.4)")
        ax.plot(Ns, P_hover_kW, marker="s", label="Hover (Eq.6)")
        ax.set_xlabel("# Lift Rotors"); ax.set_ylabel("Power (kW)")
        ax.set_title(f"Power vs # Rotors  (Vy={Vy:.2f} m/s, D={D:.3f} m, MTOW={m_kg:.2f} kg)")
        ax.legend(); ax.set_xticks(Ns); fig.tight_layout()

        self._save_table("data_power_vs_Nrotors",
                         {"N_rotors": Ns.tolist(), "P_vertical_kW": P_vert_kW, "P_hover_kW": P_hover_kW,
                          "Rotor_D_m": [D]*len(Ns), "MTOW_kg": [m_kg]*len(Ns), "Vy_mps": [Vy]*len(Ns)})
        out = Path(__file__).with_name(f"plot_power_vs_Nrot_{datetime.now().strftime('%Y%m%d-%H%M%S')}.png")
        fig.savefig(out, dpi=160); plt.show()



    # ---------- plotting: transition ----------
    def plot_transition_p_vs_vtr(self):
        """Eq.(10)–(15): Total transition power vs V_tr using current wing & rotor inputs."""
        try:
            m_kg = float(self.mass_entry.get())
            Nrot = int(self.nrot_entry.get())
            D    = float(self.d_entry.get())
            Vtr0 = float(self.vtr_entry.get())
            alpha_deg = float(self.alpha_entry.get())
            S    = float(self.s_entry.get())
            C_D0 = float(self.cd0_entry.get())
            e    = float(self.e_entry.get())
            AR   = float(self.ar_entry.get())
        except ValueError:
            messagebox.showerror("Input Error", "Please enter valid numeric values.")
            return

        A_tot = self._areas_from_DN(D, Nrot)
        W     = m_kg * g
        T     = W
        DL    = W / A_tot
        WL    = W / max(S, 1e-9)
        K     = 1.0 / (np.pi * e * AR + 1e-12)

        # Sweep transition speed around current setting
        Vmin = max(1.0, 0.3 * Vtr0)
        Vmax = min(40.0, 1.7 * Vtr0 if Vtr0 > 0 else 20.0)
        Vtrs = np.linspace(Vmin, Vmax, 80)

        P_tot_kW, Pi_kW, P0_kW, Pp_kW = [], [], [], []
        for V_tr in Vtrs:
            mu = (V_tr * np.cos(np.deg2rad(alpha_deg))) / V_tip
            Pi_nonideal = k_i * (T**2) / (2.0 * rho * A_tot * max(V_tr, 1e-6))                 # Eq.10
            P0_trans    = rho * A_tot * (V_tip**3) * (sigma * C_d / 8.0) * (1.0 + 4.6*mu**2)   # Eq.11
            C_D         = C_D0 + 4.0 * K * (WL**2) / (rho0**2 * V_tr**4 + 1e-12)               # Eq.14
            P_p         = 0.5 * rho * (V_tr**3) * C_D * S                                      # Eq.13
            P_tot       = Pi_nonideal + P0_trans + P_p                                         # Eq.15
            P_tot_kW.append(P_tot/1000.0); Pi_kW.append(Pi_nonideal/1000.0)
            P0_kW.append(P0_trans/1000.0); Pp_kW.append(P_p/1000.0)

        import matplotlib.pyplot as plt
        fig, ax = plt.subplots()
        ax.plot(Vtrs, P_tot_kW, label="P total")
        ax.plot(Vtrs, Pi_kW,    label="Pi (non-ideal)")
        ax.plot(Vtrs, P0_kW,    label="P0 (profile)")
        ax.plot(Vtrs, Pp_kW,    label="Pp (parasite/wing)")
        ax.set_xlabel("Transition speed V_tr (m/s)")
        ax.set_ylabel("Power (kW)")
        ax.set_title(f"Transition Power vs V_tr (N={Nrot}, D={D:.3f} m, S={S:.3f} m²)")
        ax.legend()
        fig.tight_layout()

        # export data
        self._save_table("data_transition_P_vs_Vtr",
                         {"V_tr_mps": Vtrs.tolist(),
                          "P_total_kW": P_tot_kW, "Pi_kW": Pi_kW, "P0_kW": P0_kW, "Pp_kW": Pp_kW})

        out = Path(__file__).with_name(f"plot_transition_P_vs_Vtr_{datetime.now().strftime('%Y%m%d-%H%M%S')}.png")
        fig.savefig(out, dpi=160)
        plt.show()

    def plot_transition_pwreq_vs_vtr(self):
        """Eq.(16): (P/W)_req,RW vs V_tr with current geometry and wing parameters."""
        try:
            m_kg = float(self.mass_entry.get())
            Nrot = int(self.nrot_entry.get())
            D    = float(self.d_entry.get())
            Vtr0 = float(self.vtr_entry.get())
            alpha_deg = float(self.alpha_entry.get())  # appears only in mu term of P0; Eq.16 uses C_D0 & wing terms
            S    = float(self.s_entry.get())
            C_D0 = float(self.cd0_entry.get())
            e    = float(self.e_entry.get())
            AR   = float(self.ar_entry.get())
        except ValueError:
            messagebox.showerror("Input Error", "Please enter valid numeric values.")
            return

        A_tot = self._areas_from_DN(D, Nrot)
        W     = m_kg * g
        DL    = W / A_tot
        WL    = W / max(S, 1e-9)
        K     = 1.0 / (np.pi * e * AR + 1e-12)
        sigma_air = rho / rho0

        Vmin = max(1.0, 0.3 * Vtr0)
        Vmax = min(40.0, 1.7 * Vtr0 if Vtr0 > 0 else 20.0)
        Vtrs = np.linspace(Vmin, Vmax, 80)

        PW_req = []
        for V_tr in Vtrs:
            denom = (
                k_i * DL / (2.0 * rho * max(V_tr, 1e-6))                                  # 1st term
                + (rho * (V_tip**3) / max(DL, 1e-9)) * (sigma * C_d / 8.0) * (1.0 + 4.6*((V_tr*np.cos(np.deg2rad(alpha_deg)))/V_tip)**2)  # 2nd
                + (0.5 * rho * (V_tr**3) * C_D0) / max(WL, 1e-9)                           # 3rd
                + (2.0 * K / (rho * max(V_tr, 1e-6))) * WL                                  # 4th
            )
            PW_req.append(sigma_air / denom)

        import matplotlib.pyplot as plt
        fig, ax = plt.subplots()
        ax.plot(Vtrs, PW_req, label="(P/W)_req, transition")
        ax.set_xlabel("Transition speed V_tr (m/s)")
        ax.set_ylabel("Power loading (m/s)")
        ax.set_title(f"(P/W)_req vs V_tr (Eq.16)  N={Nrot}, D={D:.3f} m, S={S:.3f} m²")
        ax.legend()
        fig.tight_layout()

        # export data
        self._save_table("data_transition_PWreq_vs_Vtr",
                         {"V_tr_mps": Vtrs.tolist(), "PW_required_mps": PW_req})

        out = Path(__file__).with_name(f"plot_transition_PWreq_vs_Vtr_{datetime.now().strftime('%Y%m%d-%H%M%S')}.png")
        fig.savefig(out, dpi=160)
        plt.show()


    def plot_fw_pl_vs_wl(self):
        """
        Sweep wing loading WL and plot Eq.(18) max-speed power-loading limit.
        Also draw the Eq.(17) stall WL limit as a vertical line.
        Exports a CSV/XLSX with the sampled curve.
        """
        try:
            m_kg = float(self.mass_entry.get())
            S    = float(self.s_entry.get())
            C_D0 = float(self.cd0_entry.get())
            e    = float(self.e_entry.get()); AR = float(self.ar_entry.get())
            Vmax = float(self.vmax_entry.get()); Vs = float(self.vs_entry.get())
            CLmax = float(self.clmax_entry.get())
            eta_p = float(self.eta_prop_entry.get())
            rho_c = float(self.rho_cruise_entry.get())
        except ValueError:
            messagebox.showerror("Input Error", "Please enter valid numeric values.")
            return

        W = m_kg * g
        WL_current = W / max(S, 1e-9)
        K = self._K_from_e_AR(e, AR)
        sigma_air = rho_c / rho0

        # WL sweep bounds (span around current and stall)
        WL_stall_max = 0.5 * rho0 * (Vs**2) * CLmax
        WL_min = max(10.0, 0.2 * WL_current)
        WL_max = max(WL_stall_max*1.6, WL_current*1.6, WL_min*2.0)
        WLs = np.linspace(WL_min, WL_max, 120)

        PL_vmax_curve = []
        for WL in WLs:
            denom = 0.5 * rho_c * (Vmax**3) * C_D0 * (1.0/max(WL, 1e-9)) + (2.0 * K / (rho_c * Vmax)) * WL
            PL_vmax_curve.append(eta_p * sigma_air / denom)

        # figure
        fig, ax = plt.subplots()
        ax.plot(WLs, PL_vmax_curve, label="(P/W) limit from V_max (Eq.18)")
        # stall WL limit
        ax.axvline(WL_stall_max, linestyle="--", label=f"Stall WL limit (Eq.17) = {WL_stall_max:.0f} N/m²")
        # current WL marker
        ax.axvline(WL_current, linestyle=":", label=f"Current WL = {WL_current:.0f} N/m²")

        ax.set_xlabel("Wing Loading WL = W/S (N/m²)")
        ax.set_ylabel("Max allowable Power Loading (m/s)")
        ax.set_title(f"FW Constraints — Eq.(17)&(18)  (Vmax={Vmax:.1f} m/s, Vs={Vs:.1f} m/s)")
        ax.legend()
        fig.tight_layout()

        # export data
        self._save_table(
            "data_fw_PLmaxspeed_vs_WL",
            {"WL_Npm2": WLs.tolist(),
             "PL_limit_Vmax_mps": PL_vmax_curve,
             "WL_stall_limit_Npm2": [WL_stall_max]*len(WLs),
             "WL_current_Npm2": [WL_current]*len(WLs)}
        )

        out = Path(__file__).with_name(f"plot_fw_PL_vs_WL_{datetime.now().strftime('%Y%m%d-%H%M%S')}.png")
        fig.savefig(out, dpi=160)
        plt.show()


    def plot_fw_matching_diagram(self):
        """
        Combined 'matching diagram' for forward flight:
          - Stall wing-loading limit (Eq.17)  -> vertical line at WL_stall_max
          - Max-speed power-loading limit (Eq.18) -> PL_vmax(WL)
          - ROC power-loading limit (Eq.20) -> PL_roc(WL)
          - Service-ceiling power-loading limit (Eq.21) -> PL_ceiling(WL)
        We also draw the current WL and shade the feasible region:
            feasible PL  = values <= min(PL_vmax, PL_roc, PL_ceiling)
        Exports all sampled curves to CSV/XLSX via _save_table.
        """
        try:
            # mass/wing/prop entries
            m_kg = float(self.mass_entry.get())
            S    = float(self.s_entry.get())
            C_D0 = float(self.cd0_entry.get())
            e    = float(self.e_entry.get()); AR = float(self.ar_entry.get())
            eta_p = float(self.eta_prop_entry.get())

            # speeds & coefficients
            Vs    = float(self.vs_entry.get())
            Vmax  = float(self.vmax_entry.get())
            CLmax = float(self.clmax_entry.get())

            # ROC at sea level (FW Eq.20 uses rho0) and at ceiling (Eq.21)
            Vy_roc = float(self.vy_entry.get())     # reuse your Vy field for FW ROC
            Vy_c   = float(self.vyc_entry.get())    # ROC at ceiling
            rho_c  = float(self.rhoc_entry.get())   # density at ceiling (for sigma_c)
        except ValueError:
            messagebox.showerror("Input Error", "Please enter valid numeric values.")
            return

        # constants/derived
        W          = m_kg * g
        WL_current = W / max(S, 1e-9)
        K          = self._K_from_e_AR(e, AR)
        # (L/D)_max and sigma
        LDmax      = 1.0 / (2.0 * np.sqrt(max(C_D0, 1e-12) * max(K, 1e-12)))
        sigma_c    = rho_c / rho0

        # Stall WL (Eq.17)
        WL_stall_max = 0.5 * rho0 * (Vs**2) * CLmax

        # WL sweep grid
        WL_min = max(10.0, 0.2 * WL_current)
        WL_max = max(WL_stall_max*1.6, WL_current*1.6, WL_min*2.0)
        WLs = np.linspace(WL_min, WL_max, 200)

        # Curves
        PL_vmax, PL_roc, PL_ceil = [], [], []
        for WL in WLs:
            # Eq.(18) max-speed
            denom_vmax = 0.5 * (rho0) * (Vmax**3) * C_D0 * (1.0/max(WL, 1e-9)) \
                       + (2.0 * K / (rho0 * Vmax)) * WL
            PL_vmax.append(eta_p * (rho0/rho0) / denom_vmax)   # sigma_air = 1 at sea-level Vmax unless you use other rho

            # Eq.(20) ROC
            denom_roc = Vy_roc + 1.155 * (1.0 / max(LDmax, 1e-12)) \
                        * np.sqrt((2.0 / rho0) * WL * np.sqrt(3.0 * C_D0 / max(K, 1e-12)))
            PL_roc.append(eta_p / denom_roc)

            # Eq.(21) Service ceiling
            denom_ceil = Vy_c + 1.155 * (1.0 / max(LDmax, 1e-12)) \
                         * np.sqrt((2.0 / rho0) * WL * np.sqrt(3.0 * C_D0 / max(K, 1e-12)))
            PL_ceil.append(eta_p * sigma_c / denom_ceil)

        # Feasible region: PL <= min of all PL curves
        PL_min = np.minimum.reduce([np.array(PL_vmax), np.array(PL_roc), np.array(PL_ceil)])

        # ---- Plot
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots()

        ax.plot(WLs, PL_vmax, label="(P/W) limit — Vmax (Eq.18)")
        ax.plot(WLs, PL_roc,  label="(P/W) limit — ROC (Eq.20)")
        ax.plot(WLs, PL_ceil, label="(P/W) limit — Ceiling (Eq.21)")

        # stall WL vertical line
        ax.axvline(WL_stall_max, linestyle="--", label=f"Stall WL limit (Eq.17) = {WL_stall_max:.0f} N/m²")
        # current WL marker
        ax.axvline(WL_current, linestyle=":", label=f"Current WL = {WL_current:.0f} N/m²")

        # shade feasible region under the most constraining curve
        ax.fill_between(WLs, 0.0, PL_min, alpha=0.15, label="Feasible PL ≤ min(curves)")

        ax.set_xlabel("Wing Loading WL = W/S (N/m²)")
        ax.set_ylabel("Allowable Power Loading (m/s)")
        ax.set_title("Matching Diagram — Stall, Vmax, ROC, Ceiling")
        ax.legend()
        fig.tight_layout()

        # export dataset
        self._save_table(
            "data_fw_matching_diagram",
            {
                "WL_Npm2": WLs.tolist(),
                "PL_limit_Vmax_mps": PL_vmax,
                "PL_limit_ROC_mps": PL_roc,
                "PL_limit_Ceiling_mps": PL_ceil,
                "PL_feasible_min_mps": PL_min.tolist(),
                "WL_stall_limit_Npm2": [WL_stall_max]*len(WLs),
                "WL_current_Npm2": [WL_current]*len(WLs),
                "LDmax": [LDmax]*len(WLs),
                "K": [K]*len(WLs),
                "eta_p": [eta_p]*len(WLs),
                "Vy_roc_mps": [Vy_roc]*len(WLs),
                "Vy_ceiling_mps": [Vy_c]*len(WLs),
                "sigma_c": [sigma_c]*len(WLs),
                "Vmax_mps": [Vmax]*len(WLs),
                "Vs_mps": [Vs]*len(WLs),
                "CLmax": [CLmax]*len(WLs),
                "C_D0": [C_D0]*len(WLs),
            },
        )

        out = Path(__file__).with_name(f"plot_fw_matching_{datetime.now().strftime('%Y%m%d-%H%M%S')}.png")
        fig.savefig(out, dpi=160)
        plt.show()



    # ---------- logging ----------
    def _log_run(self, mode, m_kg, Vy,
                N_rot=None, D=None, A_tot=None, DL=None,
                Pc=None, Pi=None, P0=None, P_req=None,
                PW_actual=None, PW_required=None,
                extra=None, **kwargs):
        """
        Flexible logger:
        - Accepts both N_rot and Nrot (and also 'd' alternative for D) via kwargs.
        - Ignores unexpected kwargs so old/new call sites won't crash.
        """
        # accept both naming styles from callers
        if N_rot is None:
            N_rot = kwargs.get("Nrot", kwargs.get("nrot", None))
        if D is None:
            D = kwargs.get("d", D)

        row = {
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "mode": mode,

            # constants
            "g_mps2": g, "rho_kgpm3": rho, "rho0_kgpm3": rho0,
            "k_i": k_i, "sigma": sigma, "C_d": C_d, "V_tip_mps": V_tip, "FoM": FoM,

            # inputs
            "MTOW_kg": m_kg, "Vy_mps": Vy, "N_rotors": N_rot, "Rotor_D_m": D,

            # derived
            "A_tot_m2": A_tot, "DL_Npm2": DL,

            # outputs (kW, m/s)
            "Pc_kW": None if (Pc is None or (isinstance(Pc, float) and np.isnan(Pc))) else Pc/1000.0,
            "Pi_kW": None if (Pi is None or (isinstance(Pi, float) and np.isnan(Pi))) else Pi/1000.0,
            "P0_kW": None if (P0 is None or (isinstance(P0, float) and np.isnan(P0))) else P0/1000.0,
            "P_required_kW": None if (P_req is None or (isinstance(P_req, float) and np.isnan(P_req))) else P_req/1000.0,
            "PW_actual_mps": PW_actual, "PW_required_mps": PW_required,
        }
        if extra:
            for k, v in extra.items():
                row[k] = v/1000.0 if (isinstance(k, str) and k.endswith("_W")) else v

        # try Excel
        try:
            import pandas as pd
            xlsx = Path(__file__).with_name("runs.xlsx")
            df_new = pd.DataFrame([row])
            if xlsx.exists():
                try:
                    df_old = pd.read_excel(xlsx)
                    df_all = pd.concat([df_old, df_new], ignore_index=True)
                except Exception:
                    df_all = df_new
            else:
                df_all = df_new
            df_all.to_excel(xlsx, index=False)
            return
        except Exception:
            pass  # fall back to CSV

        # CSV fallback
        csv = Path(__file__).with_name("runs.csv")
        headers = list(row.keys())
        write_header = not csv.exists()
        with csv.open("a", encoding="utf-8") as f:
            if write_header:
                f.write(",".join(headers) + "\n")
            values = []
            for h in headers:
                v = row[h]
                if v is None or (isinstance(v, float) and np.isnan(v)):
                    values.append("")
                else:
                    values.append(str(v))
            f.write(",".join(values) + "\n")



# ===== run the GUI =====
if __name__ == "__main__":
    root = tk.Tk()
    app = EVTOLSizingApp(root)
    root.mainloop()
