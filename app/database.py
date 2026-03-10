from contextlib import asynccontextmanager
from typing import Optional, Dict, List

import asyncpg


class Database:
    """Управление пулом соединений PostgreSQL через asyncpg.

    Предоставляет методы для выполнения запросов и управления транзакциями.
    """

    def __init__(self):
        """
        Инициализация объекта базы данных.

        Создаёт экземпляр Database с пустым пулом соединений.
        Пул инициализируется при вызове метода connect().
        """
        self.pool: Optional[asyncpg.Pool] = None

    async def connect(self, dsn: str):
        """
        Устанавливает соединение с базой данных и создаёт пул подключений.

        :param dsn: Строка подключения PostgreSQL
        """
        self.pool = await asyncpg.create_pool(dsn=dsn, min_size=2, max_size=10)

    async def disconnect(self):
        """
        Закрывает все соединения в пуле и освобождает ресурсы.

        Должен вызываться при завершении работы приложения.
        """
        if self.pool:
            await self.pool.close()

    async def init_tables(self):
        """
        Создаёт таблицы базы данных если они не существуют.

        Вызывается при старте приложения для инициализации схемы БД.
        Использует IF NOT EXISTS для безопасного повторного запуска.
        """
        from app.queries import (
            CREATE_ORDERS_TABLE,
            CREATE_PAYMENTS_TABLE,
            CREATE_INDEX_PAYMENTS_ORDER
        )

        async with self.pool.acquire() as conn:
            await conn.execute(CREATE_ORDERS_TABLE)
            await conn.execute(CREATE_PAYMENTS_TABLE)
            await conn.execute(CREATE_INDEX_PAYMENTS_ORDER)

    @asynccontextmanager
    async def transaction(self):
        """
        Контекстный менеджер для выполнения операций в рамках транзакции.

        Автоматически фиксирует транзакцию при успешном завершении блока
        или выполняет откат при возникновении исключения.

        :yield: Объект соединения asyncpg для выполнения запросов
        """
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                yield conn

    async def fetch_one(self, query: str, *args) -> Optional[Dict]:
        """
        Выполняет SQL-запрос и возвращает одну строку результата.

        :param query: SQL-запрос с параметрами (например, "SELECT * FROM orders WHERE id = $1")
        :param args: Параметры для подстановки в запрос
        :return: Словарь с данными строки или None, если ничего не найдено
        """
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(query, *args)
            return dict(row) if row else None

    async def fetch_all(self, query: str, *args) -> List[Dict]:
        """
        Выполняет SQL-запрос и возвращает все строки результата.

        :param query: SQL-запрос с параметрами
        :param args: Параметры для подстановки в запрос
        :return: Список словарей, где каждый словарь представляет строку результата
        """
        async with self.pool.acquire() as conn:
            rows = await conn.fetch(query, *args)
            return [dict(row) for row in rows]

    async def execute(self, query: str, *args) -> str:
        """
        Выполняет SQL-запрос без возврата данных (INSERT, UPDATE, DELETE).

        :param query: SQL-запрос с параметрами
        :param args: Параметры для подстановки в запрос
        :return: Строка статуса выполнения (например, "UPDATE 1")
        """
        async with self.pool.acquire() as conn:
            return await conn.execute(query, *args)


db = Database()
