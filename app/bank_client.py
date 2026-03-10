import asyncio
import logging
import uuid
from decimal import Decimal
from typing import Optional, Dict, Any
import httpx

logger = logging.getLogger(__name__)


class BankAPIError(Exception):
    """Исключение для ошибок взаимодействия с внешним банковским API"""
    pass


class BankClient:
    """Клиент для работы с внешним банковским API эквайринга.

    Поддерживает режим мока для локальной разработки и тестирования.
    """

    def __init__(self, base_url: str, timeout: float = 5.0, mock_mode: bool = False):
        """
        Инициализация клиента банка.

        :param base_url: Базовый URL банковского API (например, "http://bank-api:8000")
        :param timeout: Таймаут запросов в секундах (по умолчанию 5.0)
        :param mock_mode: Если True — использовать заглушку вместо реальных HTTP-запросов
        """
        self.base_url = base_url
        self.timeout = timeout
        self.mock_mode = mock_mode

    async def start_acquiring(self, order_id: int, amount: Decimal) -> Optional[str]:
        """
        Инициирует создание платежа через эквайринг во внешнем банке.

        Отправляет запрос на bank.api/acquiring_start для резервирования суммы платежа.
        В режиме мока возвращает сгенерированный фейковый идентификатор без сетевого запроса.

        :param order_id: Идентификатор заказа в нашей системе
        :param amount: Сумма платежа в виде Decimal
        :return: Уникальный идентификатор платежа в банке (str) или None при ошибке
        :raises BankAPIError: Если не удалось выполнить запрос к банковскому API
        """
        if self.mock_mode:
            logger.info(f"[MOCK] Acquiring start: order={order_id}, amount={amount}")
            await asyncio.sleep(0.1)
            return f"mock_bank_{uuid.uuid4().hex[:12]}"

        url = f"{self.base_url}/acquiring_start"
        payload = {"order_number": order_id, "amount": float(amount)}
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.post(url, json=payload)
                resp.raise_for_status()
                data = resp.json()
                return data.get("payment_id")
        except Exception as e:
            logger.error(f"Bank API start error: {e}")
            raise BankAPIError(f"Failed to start acquiring: {str(e)}")

    async def check_acquiring(self, external_id: str) -> Dict[str, Any]:
        """
        Проверяет текущий статус платежа во внешнем банке.

        Отправляет запрос на bank.api/acquiring_check для получения актуального состояния платежа.
        Используется для синхронизации локального статуса платежа с внешним источником.
        В режиме мока возвращает фиксированный успешный статус.

        :param external_id: Уникальный идентификатор платежа, полученный от банка
        :return: Словарь с данными платежа: {"status": str, "amount": float, "paid_at": str}
        :raises BankAPIError: Если платёж не найден в банке или запрос не удался
        """
        if self.mock_mode:
            logger.info(f"[MOCK] Acquiring check: id={external_id}")
            await asyncio.sleep(0.1)
            return {"status": "SUCCESS", "amount": 100, "paid_at": "2024-01-01T12:00:00Z"}

        url = f"{self.base_url}/acquiring_check"
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.post(url, json={"payment_id": external_id})
                resp.raise_for_status()
                return resp.json()
        except Exception as e:
            raise BankAPIError(f"Bank check error: {e}")