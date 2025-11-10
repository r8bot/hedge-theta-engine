import socket
import json
import threading
import time
from loguru import logger
from flask import Flask, request, jsonify

# === 예시 전략 클래스 (기존 StrategyCore 역할) ===
class StrategyCore:
    def __init__(self):
        self.delta_threshold = 0.12
        self.price_move_pct = 0.004
        self.ratio_distance = 0.05
        self.theta_reuse = 0.15
        self.total = 0.0
        self.gain = 0.0

    def simulate_cycle(self):
        # 수익률 시뮬레이션 (임시용)
        self.gain = 0.5  # 하루 +0.5% 가정
        self.total += self.gain
        return self.gain, self.total

# === 소켓 서버 ===
def socket_server(strategy):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("0.0.0.0", 5555))  # VPS 외부 접근 허용
    s.listen(5)
    logger.info("📡 Socket server started on port 5555")

    while True:
        conn, addr = s.accept()
        try:
            data = conn.recv(4096).decode()
            cmd = json.loads(data)

            if cmd.get("type") == "update_param":
                strategy.delta_threshold = float(cmd["delta"])
                strategy.price_move_pct = float(cmd["sensitivity"])
                strategy.ratio_distance = float(cmd["ratio"])
                strategy.theta_reuse = float(cmd["theta"])
                logger.info(f"⚙️ Updated params: {cmd}")
                conn.send(b"{\"status\": \"ok\"}")

            elif cmd.get("type") == "status":
                res = {
                    "pnl": strategy.total,
                    "gain": strategy.gain,
                    "params": {
                        "delta": strategy.delta_threshold,
                        "move": strategy.price_move_pct,
                        "ratio": strategy.ratio_distance,
                        "theta": strategy.theta_reuse,
                    },
                }
                conn.send(json.dumps(res).encode())

            else:
                conn.send(b"{\"error\": \"unknown command\"}")

        except Exception as e:
            logger.error(f"Error: {e}")
        finally:
            conn.close()

# === 메인 루프 ===
def main_loop(strategy, stop_event, pause_event):
    while not stop_event.is_set():
        if pause_event.is_set():
            time.sleep(0.5)
            continue
        gain, total = strategy.simulate_cycle()
        logger.info(f"💰 세타 누적수익: {total:.2f}% (이번 +{gain:.2f}%)")
        time.sleep(10)

# === Flask API (HTTP 게이트웨이) ===
# 랜덤 생성된 API 키 (GUI의 서버 설정에도 동일 값 입력 필요)
API_KEY = "k6s7S2nQ9yH3wZ0pVf1Lr8TuC4aN5mXb"
app = Flask(__name__)
_strategy = None
_loop_thread = None
_stop_event = threading.Event()
_pause_event = threading.Event()
_lock = threading.Lock()
_last_rebalance_info = {"ago": "-"}

def _auth_ok(req):
    key = req.headers.get("X-API-KEY", "")
    return key == API_KEY

def update_config(payload):
    with _lock:
        if "DELTA_TOLERANCE" in payload:
            _strategy.delta_threshold = float(payload["DELTA_TOLERANCE"])
        if "REBALANCE_TRIGGER" in payload:
            _strategy.price_move_pct = float(payload["REBALANCE_TRIGGER"])
        if "POSITION_RATIO" in payload:
            # 자리 유지: 포지션 비율은 별도 관리 대상일 수 있음
            pass
        if "SPREAD_DISTANCE" in payload:
            _strategy.ratio_distance = float(payload["SPREAD_DISTANCE"])
        if "THETA_REUSE" in payload:
            _strategy.theta_reuse = float(payload["THETA_REUSE"])
        if "CHECK_INTERVAL" in payload:
            # 메인 루프 슬립 변경이 필요하다면 구현부 확장 가능
            pass
        if "MAX_DRAWDOWN" in payload:
            # 리스크 관리 로직과 연동 필요 시 확장
            pass
    logger.info(f"⚙️ Flask 적용된 설정: {payload}")

def get_status():
    with _lock:
        res = {
            "state": ("paused" if _pause_event.is_set() else "running") if _loop_thread and _loop_thread.is_alive() else "stopped",
            "equity": None,  # IBKR 연동 시 채움
            "pnl_total_pct": _strategy.total,
            "daily_gain_pct": _strategy.gain,
            "delta": None,  # 전략에 실제 델타 값 연동 시 채움
            "last_rebalance_ago": _last_rebalance_info.get("ago", "-"),
            "server_time": time.strftime("%Y-%m-%d %H:%M:%S"),
            "events": [],
        }
    return res

@app.route("/status", methods=["GET"])
def http_status():
    if not _auth_ok(request):
        return jsonify({"error": "unauthorized"}), 401
    return jsonify(get_status())

@app.route("/config", methods=["GET"])
def http_config():
    if not _auth_ok(request):
        return jsonify({"error": "unauthorized"}), 401
    with _lock:
        cfg = {
            "DELTA_TOLERANCE": _strategy.delta_threshold,
            "REBALANCE_TRIGGER": _strategy.price_move_pct,
            "POSITION_RATIO": None,
            "SPREAD_DISTANCE": _strategy.ratio_distance,
            "THETA_REUSE": _strategy.theta_reuse,
            "CHECK_INTERVAL": 10,
            "MAX_DRAWDOWN": None,
        }
    return jsonify({"config": cfg})

@app.route("/apply", methods=["POST"])
def http_apply():
    if not _auth_ok(request):
        return jsonify({"error": "unauthorized"}), 401
    try:
        payload = request.get_json(force=True) or {}
        update_config(payload)
        return jsonify({"status": "ok"})
    except Exception as e:
        logger.error(f"/apply error: {e}")
        return jsonify({"error": str(e)}), 400

@app.route("/control/<action>", methods=["POST"])
def http_control(action):
    if not _auth_ok(request):
        return jsonify({"error": "unauthorized"}), 401
    global _loop_thread
    action = (action or "").lower()
    if action == "start":
        if not (_loop_thread and _loop_thread.is_alive()):
            _stop_event.clear()
            _pause_event.clear()
            _loop_thread = threading.Thread(target=main_loop, args=(_strategy, _stop_event, _pause_event), daemon=True)
            _loop_thread.start()
        else:
            _pause_event.clear()
        return jsonify({"status": "started"})
    elif action == "pause":
        _pause_event.set()
        return jsonify({"status": "paused"})
    elif action == "stop":
        _pause_event.clear()
        _stop_event.set()
        return jsonify({"status": "stopped"})
    elif action == "restart":
        _pause_event.clear()
        _stop_event.set()
        time.sleep(0.2)
        _stop_event.clear()
        _loop_thread = threading.Thread(target=main_loop, args=(_strategy, _stop_event, _pause_event), daemon=True)
        _loop_thread.start()
        return jsonify({"status": "restarted"})
    else:
        return jsonify({"error": "unknown action"}), 400

if __name__ == "__main__":
    logger.add("theta_server.log", rotation="1 MB")
    strategy = StrategyCore()
    _strategy = strategy
    # 백그라운드로 소켓 서버 실행
    threading.Thread(target=socket_server, args=(strategy,), daemon=True).start()
    logger.info("🚀 Hedge Theta Engine Started")
    # 기본은 스레드 미가동(HTTP 제어로 start), 필요 시 아래 라인 활성화
    # _loop_thread = threading.Thread(target=main_loop, args=(strategy, _stop_event, _pause_event), daemon=True)
    # _loop_thread.start()
    # Flask 실행
    app.run(host="0.0.0.0", port=5000)


