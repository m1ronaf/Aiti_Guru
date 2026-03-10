import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException

from app.bank_client import BankClient
from app.database import db
from app.queries import GET_ORDER
from app.schemas import CreatePaymentRequest, RefundPaymentRequest, PaymentResponse, OrderResponse
from app.services import PaymentService


DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://postgres:5586@localhost/aiti_guru")
BANK_API_URL = os.getenv("BANK_API_URL", "http://bank-api:8000")
bank_client = BankClient(base_url=BANK_API_URL, mock_mode=True)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Управляет жизненным циклом приложения FastAPI.

    Инициализирует подключение к базе данных, создаёт таблицы при запуске
    и корректно закрывает соединение при завершении работы.

    :param app: Экземпляр FastAPI приложения
    """
    await db.connect(DATABASE_URL)
    await db.init_tables()

    yield

    await db.disconnect()


app = FastAPI(lifespan=lifespan)
payment_service = PaymentService(bank_client)


@app.get("/orders/{order_id}", response_model=OrderResponse)
async def get_order(order_id: int):
    """
    Получает информацию о заказе по его идентификатору.

    Возвращает данные заказа включая общую сумму, оплаченную сумму и статус.
    Используется для проверки текущего состояния заказа.

    :param order_id: Идентификатор заказа для поиска
    :return: Данные заказа в формате OrderResponse
    :raises HTTPException: 404 если заказ не найден в базе данных
    """
    order = await db.fetch_one(GET_ORDER, order_id)
    if not order:
        raise HTTPException(404, "Order not found")
    return order


@app.post("/payments", response_model=PaymentResponse)
async def create_payment(req: CreatePaymentRequest):
    """
    Создаёт новый платёж для указанного заказа.

    Принимает данные платежа (сумма, тип оплаты) и инициирует процесс оплаты.
    Для наличных платежей статус устанавливается сразу как SUCCESS,
    для эквайринга — создаётся платёж в банке со статусом PENDING.

    :param req: Объект запроса с данными: order_id, amount, type
    :return: Данные созданного платежа в формате PaymentResponse
    :raises HTTPException: 400 при ошибке валидации, 500 при внутренней ошибке
    """
    try:
        payment = await payment_service.create_payment(req)
        return payment
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        raise HTTPException(500, str(e))


@app.post("/payments/refund", response_model=PaymentResponse)
async def refund_payment(req: RefundPaymentRequest):
    """
    Выполняет возврат успешного платежа.

    Меняет статус платежа на REFUNDED и пересчитывает статус связанного заказа.
    Возврат возможен только для платежей со статусом SUCCESS.

    :param req: Объект запроса с идентификатором платежа (payment_id)
    :return: Данные обновлённого платежа в формате PaymentResponse
    :raises HTTPException: 400 если платёж не найден или не может быть возвращён
    """
    try:
        payment = await payment_service.refund_payment(req.payment_id)
        return payment
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/payments/{payment_id}/sync", response_model=PaymentResponse)
async def sync_payment(payment_id: int):
    """
    Синхронизирует статус эквайринг-платежа с данными из банка.

    Запрашивает актуальное состояние платежа во внешнем банке и обновляет
    локальный статус. Используется для обработки асинхронных изменений
    (например, когда банк подтверждает платёж с задержкой).

    :param payment_id: Идентификатор платежа для синхронизации
    :return: Данные платежа (обновлённые или текущие) в формате PaymentResponse
    :raises HTTPException: 400 если платёж не найден или не является эквайрингом
    """
    try:
        payment = await payment_service.sync_acquiring_payment(payment_id)
        return payment
    except ValueError as e:
        raise HTTPException(400, str(e))
