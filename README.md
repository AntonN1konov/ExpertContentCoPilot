# ExpertContentCoPilot

Тестовый образец: личный кабинет с выпусками (контекстами), материалами (ссылки, заметки, файлы), без вызова внешнего API для ИИ.

## Стек

- **Backend:** Python **3.11**, FastAPI, SQLAlchemy, SQLite, JWT (Bearer), загрузка файлов в каталог `backend/uploads/`.
- **Frontend:** React 18, Vite, TypeScript, Tailwind CSS, React Router.
- **Odoo 17:** модуль `odoo/expert_content_copilot` — выпуски, материалы, версии контента (снимки JSON), лексический RAG (`ecc.rag.chunk`), демо-агент с трассировкой шагов, JSON API `POST /ecc/rag/search`.

### Установка модуля Odoo

1. Скопируйте каталог `expert_content_copilot` в `addons` вашей установки Odoo 17 (или добавьте путь `.../ExpertContentCoPilot/odoo` в `addons_path`).
2. Обновите список приложений, установите **Expert Content CoPilot**.
3. Пользователям выдайте группу **Expert CoPilot / Пользователь** (администратору добавляется при установке через `data/bootstrap_users.xml`).
4. Меню **Expert CoPilot**: выпуски, материалы, версии, трассы агента. На форме выпуска — **Демо агента**; на материале — **Зафиксировать версию** и **Переиндексировать RAG**.

Черновик вопросов для консультации по метрикам: `docs/metrics_consultation_prep.txt`.

## Запуск бэкенда

```text
cd backend
py -3.11 -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Если `py -3.11` не находится, используйте полный путь к `python.exe` из установки 3.11 или команду `python -m venv .venv`, когда в PATH активна именно 3.11.

Документация API: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs).

Переменные окружения (опционально, файл `backend/.env`):

- `SECRET_KEY` — секрет для JWT.
- `CORS_ORIGINS` — через запятую, по умолчанию `http://localhost:5173`.

## Запуск фронтенда

Нужен Node.js 18+ и npm.

```text
cd frontend
npm install
npm run dev
```

Vite проксирует `/api` на `http://127.0.0.1:8000`. Сначала поднимите бэкенд, затем откройте [http://localhost:5173](http://localhost:5173).

## Поведение демо

- Регистрация и вход по email и паролю.
- Восстановление пароля: после запроса в ответе API возвращается `reset_token` (в интерфейсе показан на странице; в продакшене его заменит письмо).
- Выпуски принадлежат пользователю; внутри — материалы и история запросов к «ассистенту».
- Эндпоинт `POST /api/releases/{id}/ai/chat` формирует заглушку ответа и пишет запись в БД; интеграция с ИИ подключается отдельно.
