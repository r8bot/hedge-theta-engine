import socket
import json
import threading
import tkinter as tk
from tkinter import ttk, messagebox

# ======================
# VPS와 통신 함수
# ======================
def send_command(cmd):
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.connect(("<VPS_IP>", 5555))  # VPS IP로 변경
        s.send(json.dumps(cmd).encode())
        response = s.recv(4096).decode()
        s.close()
        return json.loads(response)
    except Exception as e:
        messagebox.showerror("Connection Error", str(e))
        return {}

# ======================
# GUI 메인 클래스
# ======================
class ThetaManager(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Hedge Theta Manager")
        self.geometry("520x400")

        # 파라미터 입력 필드
        ttk.Label(self, text="Δ 허용폭 (예: 0.12)").pack(pady=5)
        self.delta_entry = ttk.Entry(self)
        self.delta_entry.insert(0, "0.12")
        self.delta_entry.pack()

        ttk.Label(self, text="리밸런싱 민감도 (예: 0.004)").pack(pady=5)
        self.sens_entry = ttk.Entry(self)
        self.sens_entry.insert(0, "0.004")
        self.sens_entry.pack()

        ttk.Label(self, text="Ratio Strike 거리 (예: 0.05)").pack(pady=5)
        self.ratio_entry = ttk.Entry(self)
        self.ratio_entry.insert(0, "0.05")
        self.ratio_entry.pack()

        ttk.Label(self, text="Theta Reuse 가정치 (예: 0.15)").pack(pady=5)
        self.theta_entry = ttk.Entry(self)
        self.theta_entry.insert(0, "0.15")
        self.theta_entry.pack()

        ttk.Button(self, text="⚙️ 파라미터 업데이트", command=self.update_params).pack(pady=10)
        ttk.Button(self, text="📊 상태 조회", command=self.get_status).pack(pady=5)

        # 상태 표시
        self.status_text = tk.Text(self, height=8, width=60)
        self.status_text.pack(pady=10)

    def update_params(self):
        cmd = {
            "type": "update_param",
            "delta": float(self.delta_entry.get()),
            "sensitivity": float(self.sens_entry.get()),
            "ratio": float(self.ratio_entry.get()),
            "theta": float(self.theta_entry.get()),
        }
        res = send_command(cmd)
        self.status_text.insert(tk.END, f"\n[업데이트 완료]\n{res}\n")

    def get_status(self):
        cmd = {"type": "status"}
        res = send_command(cmd)
        if res:
            pnl = res.get("pnl", 0)
            gain = res.get("gain", 0)
            params = res.get("params", {})
            self.status_text.insert(tk.END, f"\n[상태]\nPnL: {pnl:.2f}% | Gain: {gain:.2f}%\nParams: {params}\n")

if __name__ == "__main__":
    app = ThetaManager()
    app.mainloop()
