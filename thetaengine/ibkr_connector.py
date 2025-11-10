from ib_insync import *
from config import CONFIG
from loguru import logger

class IBKRConnector:
    def __init__(self):
        self.ib = IB()
        self.connect()

    def connect(self):
        try:
            if CONFIG["USE_PAPER"]:
                self.ib.connect('127.0.0.1', 7497, clientId=1)
            else:
                self.ib.connect('127.0.0.1', 7496, clientId=1)
            logger.info("✅ IBKR 연결 성공")
        except Exception as e:
            logger.error(f"❌ IBKR 연결 실패: {e}")

    def get_price(self, symbol="SPX"):
        try:
            ticker = self.ib.reqMktData(Index(symbol))
            self.ib.sleep(1)
            return ticker.last
        except Exception as e:
            logger.error(f"시세 조회 실패: {e}")
            return None

    def place_order(self, contract, order):
        try:
            trade = self.ib.placeOrder(contract, order)
            self.ib.sleep(1)
            logger.info(f"주문 체결 요청: {order}")
            return trade
        except Exception as e:
            logger.error(f"주문 실패: {e}")
            return None
