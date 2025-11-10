# config.py
CONFIG = {
    "DELTA_THRESHOLD": 0.12,           # 델타 허용 오차 (0.08~0.15)
    "PRICE_MOVE_TRIGGER": 0.005,       # 리밸런싱 트리거 (%)
    "POSITION_RATIO": 0.25,            # 총 자본 중 포지션 비율
    "RATIO_SPREAD_STRIKES": (-0.04, -0.06),  # ATM -4%, -6%
    "THETA_REUSE": 0.15,               # 감마 리사이클링 가정치
    "CHECK_INTERVAL": 60,              # 60초마다 감시 루프
    "USE_PAPER": True,                 # IBKR 페이퍼 계정 연결
    "LOG_FILE": "logs/gammabot.log",   # 로그 파일 경로
    "IV_CONTRACTION_PROB": 0.35,       # IV 하락 발생 확률 (가정치)
    "GAMMA_LOSS_FACTOR": 0.004,        # 감마 손실 보정치
    "MDD_LIMIT": -0.01,                # 최대 허용 손실 (-1%)
}
