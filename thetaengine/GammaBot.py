import time
import threading
from config import CONFIG
from ibkr_connector import IBKRConnector
from strategy_core import StrategyCore
from loguru import logger

logger.add(CONFIG["LOG_FILE"], rotation="1 MB")

def main():
    ibkr = IBKRConnector()
    strategy = StrategyCore()
    logger.info("🚀 GammaBot 시작")

    while True:
        try:
            # 가격 변동률 (테스트용, 나중에 실시간 데이터로 교체 가능)
            price_move = 0.004  
            if strategy.evaluate_hedge(price_move):
                logger.info(f"🔁 Δ 리밸런싱 트리거 감지 ({price_move*100:.2f}%)")

            gain, total = strategy.simulate_cycle()
            logger.info(f"💰 일일 세타 수익률: {gain:.2f}% | 누적 PnL: {total:.2f}%")

            time.sleep(CONFIG["CHECK_INTERVAL"])

        except KeyboardInterrupt:
            logger.warning("⛔ 수동 중지됨.")
            break
        except Exception as e:
            logger.error(f"오류 발생: {e}")
            time.sleep(3)

if __name__ == "__main__":
    print("GammaBot started successfully 🚀")
    
    # main() 함수를 백그라운드 스레드로 실행
    bot_thread = threading.Thread(target=main, daemon=True)
    bot_thread.start()
    
    # 메인 스레드는 무한 대기 (서버가 계속 실행되도록)
    while True:
        time.sleep(60)
