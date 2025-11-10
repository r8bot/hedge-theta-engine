import random
from config import CONFIG

class StrategyCore:
    def __init__(self):
        self.delta = 0.0
        self.theta = 0.0
        self.gamma = 0.0
        self.pnl = 0.0

    def evaluate_hedge(self, price_move_pct):
        delta_shift = price_move_pct * 10
        return abs(delta_shift) > CONFIG["DELTA_THRESHOLD"]

    def compute_theta_yield(self):
        base = 0.35
        skew = 0.4
        ratio = 0.3
        iv = CONFIG["IV_CONTRACTION_PROB"] * 0.25
        reuse = CONFIG["THETA_REUSE"]
        expected = base + skew + ratio + iv + reuse
        loss_adj = CONFIG["GAMMA_LOSS_FACTOR"] * 100
        return round(expected - loss_adj, 2)
    
    def simulate_cycle(self):
        """하루 단위 수익 시뮬레이션 (페이퍼용)"""
        rnd = random.random()
        if rnd < 0.99:
            gain = self.compute_theta_yield()
        else:
            gain = CONFIG["MDD_LIMIT"] * 100
        self.pnl += gain
        return gain, self.pnl
