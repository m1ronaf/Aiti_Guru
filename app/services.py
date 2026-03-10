import logging
from decimal import Decimal
from typing import Dict

from app.bank_client import BankClient, BankAPIError
from app.database import db
from app.queries import (
    GET_ORDER_LOCK, INSERT_PAYMENT,
    GET_PAYMENT_LOCK, UPDATE_PAYMENT_STATUS,
    CALCULATE_PAID_AMOUNT, UPDATE_ORDER_STATUS
)
from app.schemas import CreatePaymentRequest, PaymentType, PaymentStatus, OrderStatus

logger = logging.getLogger(__name__)


class PaymentService:
    """Сервис для управления платежами и заказами.

    Содержит бизнес-логику создания платежей, возвратов и синхронизации с банком.
    """

    def __init__(self, bank_client: BankClient):
        """
        Инициализация сервиса платежей.

        :param bank_client: Клиент для взаимодействия с банковским API
        """
        self.bank_client = bank_client

    async def _recalculate_order_status(self, conn, order_id: int) -> Dict:
        """
        Пересчитывает статус заказа на основе суммы успешных платежей.

        Вычисляет общую сумму платежей со статусом SUCCESS для указанного заказа,
        сравнивает с общей суммой заказа и устанавливает соответствующий статус
        (UNPAID, PARTIAL или PAID). Обновляет запись заказа в базе данных.

        :param conn: Объект соединения asyncpg в рамках транзакции
        :param order_id: Идентификатор заказа для пересчёта
        :return: Словарь с обновлёнными данными: {"paid_amount": Decimal, "status": str}
        :raises ValueError: Если заказ с указанным ID не найден в базе данных
        """
        row = await conn.fetchrow(CALCULATE_PAID_AMOUNT, order_id)
        total_paid = Decimal(row[0]) if row else Decimal(0)

        order_row = await conn.fetchrow("SELECT total_amount FROM orders WHERE id = $1 FOR UPDATE", order_id)
        if not order_row:
            raise ValueError(f"Order {order_id} not found")

        total_amount = Decimal(order_row['total_amount'])

        if total_paid >= total_amount:
            new_status = OrderStatus.PAID.value
        elif total_paid > 0:
            new_status = OrderStatus.PARTIAL.value
        else:
            new_status = OrderStatus.UNPAID.value

        await conn.execute(UPDATE_ORDER_STATUS, total_paid, new_status, order_id)

        return {'paid_amount': total_paid, 'status': new_status}

    async def create_payment(self, request: CreatePaymentRequest) -> Dict:
        """
        Создаёт новый платёж для указанного заказа.

        Блокирует запись заказа для предотвращения гонок данных, проверяет,
        что сумма платежа не превышает остаток заказа, инициализирует платёж
        в банке (для типа ACQUIRING) или сразу подтверждает (для типа CASH).
        Для наличных платежей сразу пересчитывает статус заказа.

        :param request: Объект запроса с данными: order_id, amount, type
        :return: Словарь с данными созданного платежа
        :raises ValueError: Если заказ не найден или сумма платежа превышает остаток
        :raises BankAPIError: Если не удалось инициировать платёж в банке (ACQUIRING)
        """
        async with db.transaction() as conn:
            order = await conn.fetchrow(GET_ORDER_LOCK, request.order_id)
            if not order:
                raise ValueError("Order not found")

            order = dict(order)

            if Decimal(order['paid_amount']) + request.amount > Decimal(order['total_amount']):
                raise ValueError("Payment amount exceeds remaining order balance")

            external_id = None
            status = PaymentStatus.PENDING.value

            if request.type == PaymentType.CASH:
                status = PaymentStatus.SUCCESS.value
            elif request.type == PaymentType.ACQUIRING:
                try:
                    external_id = await self.bank_client.start_acquiring(request.order_id, request.amount)
                except BankAPIError as e:
                    status = PaymentStatus.FAILED.value
                    logger.error(f"Acquiring start failed: {e}")
                    raise e

            row = await conn.fetchrow(
                INSERT_PAYMENT,
                request.order_id, request.amount, request.type.value, status, external_id
            )
            payment = dict(row)

            if request.type == PaymentType.CASH:
                await self._recalculate_order_status(conn, request.order_id)

            return payment

    async def refund_payment(self, payment_id: int) -> Dict:
        """
        Выполняет возврат успешного платежа.

        Блокирует запись платежа, проверяет, что платёж имеет статус SUCCESS,
        меняет статус на REFUNDED и пересчитывает статус связанного заказа.
        Использует оптимистичную блокировку для защиты от конкурентных изменений.

        :param payment_id: Идентификатор платежа для возврата
        :return: Словарь с данными обновлённого платежа
        :raises ValueError: Если платёж не найден, не имеет статус SUCCESS или был изменён конкурентно
        """
        async with db.transaction() as conn:
            payment = await conn.fetchrow(GET_PAYMENT_LOCK, payment_id)
            if not payment:
                raise ValueError("Payment not found")

            payment = dict(payment)

            if payment['status'] != PaymentStatus.SUCCESS.value:
                raise ValueError("Can only refund SUCCESS payments")

            row = await conn.fetchrow(
                UPDATE_PAYMENT_STATUS,
                PaymentStatus.REFUNDED.value, payment_id, PaymentStatus.SUCCESS.value
            )

            if not row:
                raise ValueError("Payment status changed concurrently")

            await self._recalculate_order_status(conn, payment['order_id'])

            return dict(row)

    async def sync_acquiring_payment(self, payment_id: int) -> Dict:
        """
        Синхронизирует статус эквайринг-платежа с данными из банка.

        Запрашивает актуальный статус платежа во внешнем банке через API,
        обновляет локальный статус при изменении (PENDING → SUCCESS/FAILED)
        и пересчитывает статус связанного заказа при успешном подтверждении.

        :param payment_id: Идентификатор платежа для синхронизации
        :return: Словарь с данными платежа (обновлёнными или текущими)
        :raises ValueError: Если платёж не найден, не является эквайрингом или уже в терминальном статусе
        """
        async with db.transaction() as conn:
            payment = await conn.fetchrow(GET_PAYMENT_LOCK, payment_id)
            if not payment:
                raise ValueError("Payment not found")

            payment = dict(payment)

            if payment['type'] != PaymentType.ACQUIRING.value:
                raise ValueError("Not an acquiring payment")

            if payment['status'] != PaymentStatus.PENDING.value:
                return payment

            bank_data = await self.bank_client.check_acquiring(payment['external_transaction_id'])
            bank_status = bank_data.get("status")

            new_status = None
            if bank_status == "SUCCESS":
                new_status = PaymentStatus.SUCCESS.value
            elif bank_status == "FAILED":
                new_status = PaymentStatus.FAILED.value

            if new_status:
                row = await conn.fetchrow(
                    UPDATE_PAYMENT_STATUS,
                    new_status, payment_id, PaymentStatus.PENDING.value
                )
                if row:
                    await self._recalculate_order_status(conn, payment['order_id'])
                    return dict(row)

            return payment
