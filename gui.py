import json
import time
import threading
import requests
from datetime import datetime
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

def http_request(method, url, data=None, headers=None, timeout=5):
    req_headers = headers.copy() if headers else {}
    if method.upper() == "GET":
        r = requests.get(url, headers=req_headers, timeout=timeout)
    else:
        r = requests.request(method.upper(), url, headers=req_headers, json=data, timeout=timeout)
    r.raise_for_status()
    try:
        return r.json(), r.status_code
    except ValueError:
        return {"raw": r.text}, r.status_code

class MiniLineChart(tk.Canvas):
    def __init__(self, master, width=360, height=120, max_points=120, **kwargs):
        super().__init__(master, width=width, height=height, bg="#111", highlightthickness=0, **kwargs)
        self.width = width
        self.height = height
        self.max_points = max_points
        self.series = []  # list[float]
        self.pad = 8
        self.fg = "#39d353"
        self.grid_color = "#222"
        self.axis_color = "#555"
        self.text_color = "#aaa"

    def push(self, value):
        self.series.append(float(value))
        if len(self.series) > self.max_points:
            self.series = self.series[-self.max_points:]
        self.redraw()

    def clear(self):
        self.series = []
        self.redraw()

    def redraw(self):
        self.delete("all")
        # grid
        for i in range(5):
            y = self.pad + (self.height - 2 * self.pad) * i / 4
            self.create_line(self.pad, y, self.width - self.pad, y, fill=self.grid_color)
        # axis
        self.create_rectangle(self.pad, self.pad, self.width - self.pad, self.height - self.pad, outline=self.axis_color)
        if not self.series:
            self.create_text(self.width/2, self.height/2, text="No Data", fill=self.text_color)
            return
        min_v = min(self.series)
        max_v = max(self.series)
        if max_v - min_v < 1e-9:
            max_v = min_v + 1.0
        # labels
        self.create_text(self.pad+24, self.pad+8, text=f"max {max_v:.2f}", fill=self.text_color, anchor="w")
        self.create_text(self.pad+24, self.height-self.pad-8, text=f"min {min_v:.2f}", fill=self.text_color, anchor="w")
        # polyline
        n = len(self.series)
        plot_w = self.width - 2 * self.pad
        plot_h = self.height - 2 * self.pad
        points = []
        for i, v in enumerate(self.series):
            x = self.pad + plot_w * (i / max(1, self.max_points-1))
            y = self.pad + (max_v - v) / (max_v - min_v) * plot_h
            points.extend([x, y])
        self.create_line(points, fill=self.fg, width=2, smooth=True)

class ThetaGUI(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Hedge Theta Manager")
        self.geometry("980x720")
        self.minsize(940, 680)
        self.style = ttk.Style(self)
        try:
            self.style.theme_use("clam")
        except Exception:
            pass

        # 상태
        self.connected = False
        self.polling = True
        self.last_status = {}
        self.settings_path = "gui_settings.json"

        # 서버 설정 기본값
        self.server_url = tk.StringVar(value="http://127.0.0.1:5000")
        self.api_key = tk.StringVar(value="")
        self.auto_reconnect = tk.BooleanVar(value=True)
        self.poll_interval_sec = tk.IntVar(value=5)

        # 전략 설정 기본값
        self.var_delta_tol = tk.DoubleVar(value=0.10)
        self.var_rebalance_trigger = tk.DoubleVar(value=0.004)
        self.var_position_ratio = tk.DoubleVar(value=0.30)
        self.var_spread_distance = tk.DoubleVar(value=0.04)
        self.var_theta_reuse = tk.DoubleVar(value=0.15)
        self.var_check_interval = tk.IntVar(value=60)
        self.var_max_drawdown = tk.DoubleVar(value=-0.10)

        self._build_layout()
        self._load_settings_silent()
        self._start_polling_thread()

    # ---------------- UI ----------------
    def _build_layout(self):
        root = ttk.Frame(self)
        root.pack(fill="both", expand=True, padx=10, pady=10)

        # E: 연결 관리
        frm_conn = ttk.LabelFrame(root, text="E. 연결 관리")
        frm_conn.pack(fill="x", pady=(0,10))
        ttk.Label(frm_conn, text="서버 URL").grid(row=0, column=0, padx=6, pady=6, sticky="w")
        ttk.Entry(frm_conn, textvariable=self.server_url, width=36).grid(row=0, column=1, padx=6, pady=6, sticky="w")
        ttk.Label(frm_conn, text="API Key").grid(row=0, column=2, padx=6, pady=6, sticky="w")
        ttk.Entry(frm_conn, textvariable=self.api_key, width=24, show="•").grid(row=0, column=3, padx=6, pady=6, sticky="w")
        self.lbl_conn = ttk.Label(frm_conn, text="🔴 끊김")
        self.lbl_conn.grid(row=0, column=4, padx=6, pady=6, sticky="w")
        ttk.Checkbutton(frm_conn, text="자동 재연결", variable=self.auto_reconnect).grid(row=0, column=5, padx=6, pady=6)
        ttk.Label(frm_conn, text="폴링(초)").grid(row=0, column=6, padx=6, pady=6)
        ttk.Spinbox(frm_conn, from_=2, to=60, textvariable=self.poll_interval_sec, width=6).grid(row=0, column=7, padx=6, pady=6)
        ttk.Button(frm_conn, text="Connect", command=self._try_connect_once).grid(row=0, column=8, padx=6, pady=6)

        # A: 상태 모니터링
        frm_status = ttk.LabelFrame(root, text="A. 감마봇 상태 모니터링")
        frm_status.pack(fill="x", pady=(0,10))
        self.lbl_bot_state = ttk.Label(frm_status, text="상태: -")
        self.lbl_bot_state.grid(row=0, column=0, padx=6, pady=4, sticky="w")
        self.lbl_total_equity = ttk.Label(frm_status, text="총 자산: -")
        self.lbl_total_equity.grid(row=0, column=1, padx=6, pady=4, sticky="w")
        self.lbl_pnl_total = ttk.Label(frm_status, text="누적 PnL: -")
        self.lbl_pnl_total.grid(row=0, column=2, padx=6, pady=4, sticky="w")
        self.lbl_daily_gain = ttk.Label(frm_status, text="일일 수익률: -")
        self.lbl_daily_gain.grid(row=0, column=3, padx=6, pady=4, sticky="w")
        self.lbl_delta = ttk.Label(frm_status, text="델타: -")
        self.lbl_delta.grid(row=1, column=0, padx=6, pady=4, sticky="w")
        self.lbl_rebalance = ttk.Label(frm_status, text="리밸런싱: -")
        self.lbl_rebalance.grid(row=1, column=1, padx=6, pady=4, sticky="w")
        self.lbl_server_time = ttk.Label(frm_status, text="서버시간/업데이트: -")
        self.lbl_server_time.grid(row=1, column=2, padx=6, pady=4, sticky="w")

        # C: 그래프 및 로그
        frm_vis = ttk.LabelFrame(root, text="C. 실시간 그래프 및 로그")
        frm_vis.pack(fill="both", expand=True, pady=(0,10))
        self.chart_pnl = MiniLineChart(frm_vis, width=420, height=140, max_points=180)
        self.chart_pnl.grid(row=0, column=0, padx=6, pady=6, sticky="w")
        self.chart_delta = MiniLineChart(frm_vis, width=420, height=140, max_points=180)
        self.chart_delta.grid(row=0, column=1, padx=6, pady=6, sticky="w")
        self.txt_log = tk.Text(frm_vis, height=12, width=110)
        self.txt_log.grid(row=1, column=0, columnspan=2, padx=6, pady=6, sticky="nsew")
        frm_vis.grid_columnconfigure(0, weight=1)
        frm_vis.grid_columnconfigure(1, weight=1)
        frm_vis.grid_rowconfigure(1, weight=1)

        # B: 설정값 조정
        frm_cfg = ttk.LabelFrame(root, text="B. 설정값 조정")
        frm_cfg.pack(fill="x", pady=(0,10))
        self._add_cfg_row(frm_cfg, 0, "DELTA_TOLERANCE", self.var_delta_tol, 0.10)
        self._add_cfg_row(frm_cfg, 1, "REBALANCE_TRIGGER", self.var_rebalance_trigger, 0.004)
        self._add_cfg_row(frm_cfg, 2, "POSITION_RATIO", self.var_position_ratio, 0.30)
        self._add_cfg_row(frm_cfg, 3, "SPREAD_DISTANCE", self.var_spread_distance, 0.04)
        self._add_cfg_row(frm_cfg, 4, "THETA_REUSE", self.var_theta_reuse, 0.15)
        self._add_cfg_row(frm_cfg, 5, "CHECK_INTERVAL", self.var_check_interval, 60)
        self._add_cfg_row(frm_cfg, 6, "MAX_DRAWDOWN", self.var_max_drawdown, -0.10)
        ttk.Button(frm_cfg, text="Apply", command=self.apply_settings).grid(row=0, column=4, rowspan=3, padx=10)
        ttk.Button(frm_cfg, text="Fetch Config", command=self.fetch_config).grid(row=3, column=4, rowspan=2, padx=10)
        ttk.Button(frm_cfg, text="Save Settings", command=self.save_settings_dialog).grid(row=5, column=4, rowspan=2, padx=10)

        # D: 제어 버튼
        frm_ctrl = ttk.LabelFrame(root, text="D. 제어")
        frm_ctrl.pack(fill="x")
        ttk.Button(frm_ctrl, text="▶️ Start Bot", command=lambda: self.control_bot("start")).pack(side="left", padx=6, pady=6)
        ttk.Button(frm_ctrl, text="⏸️ Pause Bot", command=lambda: self.control_bot("pause")).pack(side="left", padx=6, pady=6)
        ttk.Button(frm_ctrl, text="⏹️ Stop Bot", command=lambda: self.control_bot("stop")).pack(side="left", padx=6, pady=6)
        ttk.Button(frm_ctrl, text="🔄 Restart Bot", command=lambda: self.control_bot("restart")).pack(side="left", padx=6, pady=6)

    def _add_cfg_row(self, parent, row, label, var, default):
        ttk.Label(parent, text=label).grid(row=row, column=0, padx=6, pady=4, sticky="w")
        ttk.Entry(parent, textvariable=var, width=10).grid(row=row, column=1, padx=6, pady=4, sticky="w")
        ttk.Label(parent, text=f"기본 {default}").grid(row=row, column=2, padx=6, pady=4, sticky="w")

    # ---------------- API ----------------
    def _headers(self):
        hdr = {}
        key = self.api_key.get().strip()
        if key:
            hdr["X-API-KEY"] = key
        return hdr

    def _api(self, path):
        base = self.server_url.get().rstrip("/")
        return f"{base}{path}"

    def _try_connect_once(self):
        try:
            data, status = http_request("GET", self._api("/status"), headers=self._headers(), timeout=4)
            self.connected = (200 <= status < 300)
            self.lbl_conn.configure(text="🟢 연결" if self.connected else "🔴 끊김")
            if self.connected:
                self._append_log("연결 성공.")
                self._update_status_ui(data)
            else:
                self._append_log("연결 실패.")
        except Exception as e:
            self.connected = False
            self.lbl_conn.configure(text="🔴 끊김")
            self._append_log(f"연결 오류: {e}")

    def fetch_config(self):
        try:
            data, _ = http_request("GET", self._api("/config"), headers=self._headers(), timeout=4)
            cfg = data.get("config", {})
            self.var_delta_tol.set(float(cfg.get("DELTA_TOLERANCE", self.var_delta_tol.get())))
            self.var_rebalance_trigger.set(float(cfg.get("REBALANCE_TRIGGER", self.var_rebalance_trigger.get())))
            self.var_position_ratio.set(float(cfg.get("POSITION_RATIO", self.var_position_ratio.get())))
            self.var_spread_distance.set(float(cfg.get("SPREAD_DISTANCE", self.var_spread_distance.get())))
            self.var_theta_reuse.set(float(cfg.get("THETA_REUSE", self.var_theta_reuse.get())))
            self.var_check_interval.set(int(cfg.get("CHECK_INTERVAL", self.var_check_interval.get())))
            self.var_max_drawdown.set(float(cfg.get("MAX_DRAWDOWN", self.var_max_drawdown.get())))
            self._append_log("서버 설정 불러오기 성공.")
        except Exception as e:
            messagebox.showerror("Fetch Config 실패", str(e))

    def apply_settings(self):
        payload = {
            "DELTA_TOLERANCE": self.var_delta_tol.get(),
            "REBALANCE_TRIGGER": self.var_rebalance_trigger.get(),
            "POSITION_RATIO": self.var_position_ratio.get(),
            "SPREAD_DISTANCE": self.var_spread_distance.get(),
            "THETA_REUSE": self.var_theta_reuse.get(),
            "CHECK_INTERVAL": self.var_check_interval.get(),
            "MAX_DRAWDOWN": self.var_max_drawdown.get(),
        }
        try:
            data, _ = http_request("POST", self._api("/apply"), data=payload, headers=self._headers(), timeout=5)
            self._append_log(f"설정 적용: {data}")
        except Exception as e:
            messagebox.showerror("Apply 실패", str(e))

    def control_bot(self, action):
        try:
            data, _ = http_request("POST", self._api(f"/control/{action}"), headers=self._headers(), timeout=5)
            self._append_log(f"{action} 요청: {data}")
        except Exception as e:
            messagebox.showerror(f"{action} 실패", str(e))

    # ---------------- Polling ----------------
    def _start_polling_thread(self):
        t = threading.Thread(target=self._poll_loop, daemon=True)
        t.start()

    def _poll_loop(self):
        while True:
            try:
                if self.auto_reconnect.get() or self.connected:
                    data, status = http_request("GET", self._api("/status"), headers=self._headers(), timeout=4)
                    self.connected = (200 <= status < 300)
                    self._safe_on_main(lambda: self.lbl_conn.configure(text="🟢 연결" if self.connected else "🔴 끊김"))
                    if self.connected:
                        self._safe_on_main(lambda d=data: self._update_status_ui(d))
                time.sleep(max(2, int(self.poll_interval_sec.get())))
            except Exception as e:
                self.connected = False
                self._safe_on_main(lambda: self.lbl_conn.configure(text="🔴 끊김"))
                self._append_log(f"폴링 오류: {e}")
                time.sleep(max(2, int(self.poll_interval_sec.get())))

    # ---------------- Helpers ----------------
    def _update_status_ui(self, data):
        self.last_status = data
        # 예상되는 서버 응답 키 (예시)
        # {
        #   "state": "running|stopped|error",
        #   "equity": 12580000.0,
        #   "pnl_total_pct": 8.35,
        #   "daily_gain_pct": 0.47,
        #   "delta": 0.03,
        #   "last_rebalance_ago": "10분",
        #   "server_time": "2025-11-10 14:32:00",
        #   "timestamp": 1731232323.12
        # }
        state = data.get("state", "-")
        equity = data.get("equity")
        pnl_total = data.get("pnl_total_pct")
        daily = data.get("daily_gain_pct")
        delta = data.get("delta")
        last_rb = data.get("last_rebalance_ago", "-")
        server_time = data.get("server_time") or datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        self.lbl_bot_state.configure(text=f"상태: {state}")
        self.lbl_total_equity.configure(text=f"총 자산: {equity:,.0f} KRW" if isinstance(equity, (int, float)) else "총 자산: -")
        self.lbl_pnl_total.configure(text=f"누적 PnL: {pnl_total:+.2f}%" if isinstance(pnl_total, (int, float)) else "누적 PnL: -")
        self.lbl_daily_gain.configure(text=f"일일 수익률: {daily:+.2f}%" if isinstance(daily, (int, float)) else "일일 수익률: -")
        self.lbl_delta.configure(text=f"델타: {delta:+.2f}" if isinstance(delta, (int, float)) else "델타: -")
        self.lbl_rebalance.configure(text=f"리밸런싱: 마지막 트리거 {last_rb} 전")
        self.lbl_server_time.configure(text=f"서버시간/업데이트: {server_time}")

        # 간단 그래프 업데이트
        if isinstance(pnl_total, (int, float)):
            self.chart_pnl.push(pnl_total)
        if isinstance(delta, (int, float)):
            self.chart_delta.push(delta)

        # 이벤트 로그가 내려오면 표시
        events = data.get("events")
        if isinstance(events, list):
            for e in events[-5:]:
                self._append_log(str(e))

    def _append_log(self, msg):
        now = datetime.now().strftime("%H:%M:%S")
        self.txt_log.insert(tk.END, f"[{now}] {msg}\n")
        self.txt_log.see(tk.END)

    def save_settings_dialog(self):
        path = filedialog.asksaveasfilename(defaultextension=".json", filetypes=[("JSON", "*.json")])
        if not path:
            return
        self._save_settings(path)
        self._append_log(f"설정 저장: {path}")

    def _save_settings(self, path=None):
        data = {
            "server_url": self.server_url.get(),
            "api_key": self.api_key.get(),
            "poll_interval": int(self.poll_interval_sec.get()),
            "auto_reconnect": bool(self.auto_reconnect.get()),
            "config": {
                "DELTA_TOLERANCE": self.var_delta_tol.get(),
                "REBALANCE_TRIGGER": self.var_rebalance_trigger.get(),
                "POSITION_RATIO": self.var_position_ratio.get(),
                "SPREAD_DISTANCE": self.var_spread_distance.get(),
                "THETA_REUSE": self.var_theta_reuse.get(),
                "CHECK_INTERVAL": self.var_check_interval.get(),
                "MAX_DRAWDOWN": self.var_max_drawdown.get(),
            },
        }
        with open(path or self.settings_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def _load_settings_silent(self):
        try:
            with open(self.settings_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            self.server_url.set(data.get("server_url", self.server_url.get()))
            self.api_key.set(data.get("api_key", self.api_key.get()))
            self.poll_interval_sec.set(int(data.get("poll_interval", self.poll_interval_sec.get())))
            self.auto_reconnect.set(bool(data.get("auto_reconnect", self.auto_reconnect.get())))
            cfg = data.get("config", {})
            self.var_delta_tol.set(float(cfg.get("DELTA_TOLERANCE", self.var_delta_tol.get())))
            self.var_rebalance_trigger.set(float(cfg.get("REBALANCE_TRIGGER", self.var_rebalance_trigger.get())))
            self.var_position_ratio.set(float(cfg.get("POSITION_RATIO", self.var_position_ratio.get())))
            self.var_spread_distance.set(float(cfg.get("SPREAD_DISTANCE", self.var_spread_distance.get())))
            self.var_theta_reuse.set(float(cfg.get("THETA_REUSE", self.var_theta_reuse.get())))
            self.var_check_interval.set(int(cfg.get("CHECK_INTERVAL", self.var_check_interval.get())))
            self.var_max_drawdown.set(float(cfg.get("MAX_DRAWDOWN", self.var_max_drawdown.get())))
        except FileNotFoundError:
            pass
        except Exception as e:
            self._append_log(f"설정 로드 오류: {e}")

    def _safe_on_main(self, fn):
        try:
            self.after(0, fn)
        except Exception:
            # 종료 중일 수 있음
            pass

if __name__ == "__main__":
    app = ThetaGUI()
    app.mainloop()


