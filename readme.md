# 💳 Payment Service API

Сервис для работы с платежами по заказам. Реализует создание платежей, возвраты и синхронизацию с внешним банковским API.

---

## ✨ Особенности

- 🔄 Поддержка двух типов платежей: **CASH** (наличные) и **ACQUIRING** (эквайринг)
- 🔐 Блокировка строк (`FOR UPDATE`) для защиты от гонок данных
- 🧮 Автоматический пересчёт статуса заказа: `UNPAID` → `PARTIAL` → `PAID`
- ⚡ Асинхронная работа с БД через `asyncpg`
- 📦 Легковесная архитектура с прямыми SQL-запросами

---

## 🛠️ Технологический стек

| Компонент | Технология    |
|-----------|---------------|
| Язык | Python 3.12   |
| Веб-фреймворк | FastAPI       |
| База данных | PostgreSQL 17 |
| Драйвер БД | asyncpg       |
| Валидация | Pydantic v2   |
| Сервер | Uvicorn       |

---

## 🚀 Запуск

### 1. Установка зависимостей

```bash
pip install -r requirements.txt
```

### 4. Настройка окружения

Создайте файл `.env` в корне проекта. Пример структуры файла в `.env_example`

### 5. Запуск сервера

```bash
uvicorn app.main:app --reload
```

## 🐳 Запуск через Docker

### 1. Собрать контейнеры

```bash
docker-compose build
```
### 2. Запустить

```bash
docker-compose up
```


✅ Сервер доступен по адресу: **http://127.0.0.1:8000**

📚 Интерактивная документация API: **http://127.0.0.1:8000/docs**

---

## 📡 API Эндпоинты

| Метод | Путь | Описание |
|-------|------|----------|
| `GET` | `/orders/{order_id}` | Получить информацию о заказе |
| `POST` | `/payments` | Создать новый платёж |
| `POST` | `/payments/refund` | Вернуть успешный платёж |
| `POST` | `/payments/{id}/sync` | Синхронизировать статус эквайринг-платежа с банком |

### Пример: создание платежа

```bash
curl -X POST http://localhost:8000/payments \
  -H "Content-Type: application/json" \
  -d '{
    "order_id": 1,
    "amount": 500.00,
    "type": "CASH"
  }'
```

**Ответ:**
```json
{
  "id": 15,
  "order_id": 1,
  "amount": 500.00,
  "type": "CASH",
  "status": "SUCCESS",
  "external_transaction_id": null
}
```

---

## 💾 Схема базы данных

### Таблица `orders`

| Поле | Тип | Описание |
|------|-----|----------|
| `id` | SERIAL PK | Уникальный идентификатор |
| `total_amount` | DECIMAL(10,2) | Полная сумма заказа |
| `paid_amount` | DECIMAL(10,2) | Оплаченная сумма (кэшируется) |
| `status` | VARCHAR(20) | `UNPAID` / `PARTIAL` / `PAID` |

### Таблица `payments`

| Поле | Тип | Описание |
|------|-----|----------|
| `id` | SERIAL PK | Уникальный идентификатор |
| `order_id` | INTEGER FK | Ссылка на заказ |
| `amount` | DECIMAL(10,2) | Сумма платежа |
| `type` | VARCHAR(20) | `CASH` / `ACQUIRING` |
| `status` | VARCHAR(20) | `PENDING` / `SUCCESS` / `FAILED` / `REFUNDED` |
| `external_transaction_id` | VARCHAR(255) | ID платежа в банке (для эквайринга) |
| `created_at` | TIMESTAMP | Дата создания |

> 📌 Таблицы создаются автоматически при старте приложения (`IF NOT EXISTS`).

---

## 📁 Структура проекта

```
.
├── app/
│   ├── __init__.py
│   ├── main.py              # FastAPI приложение, роуты
│   ├── database.py          # Подключение к БД, пул asyncpg
│   ├── queries.py           # SQL-запросы
│   ├── schemas.py           # Pydantic модели
│   ├── services.py          # Бизнес-логика
│   └── bank_client.py       # Клиент банковского API
├── .env                   # Переменные окружения
├── .gitignore
├── requirements.txt
├── Dockerfile
├── docker-compose.yml
└── readme.md
```

---

## ⚙️ Конфигурация

| Переменная | Значение по умолчанию                          | Описание |
|------------|------------------------------------------------|----------|
| `DATABASE_URL` | `postgresql://postgres:1234@localhost/aiti_guru` | Строка подключения к PostgreSQL |
| `BANK_API_URL` | `http://bank-api:8000`                         | URL внешнего банковского API |
| `MOCK_BANK` | `true`                                         | Использовать заглушку банка для разработки |

---

## 🔐 Режим мока банка

Для локальной разработки включён режим мока (`MOCK_BANK=true`):

- `start_acquiring()` → возвращает фейковый `external_id` без сетевого запроса
- `check_acquiring()` → всегда возвращает `{"status": "SUCCESS"}`

Для тестирования реальной интеграции:
1. Установите `MOCK_BANK=false` в `.env`
2. Укажите реальный `BANK_API_URL`
3. Убедитесь, что банковский API доступен

---
