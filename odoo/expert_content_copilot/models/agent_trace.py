# -*- coding: utf-8 -*-
import time
import uuid

from odoo import fields, models

from . import llm_client

SYSTEM_PROMPT = (
    "Ты — ИИ-помощник по контенту для небольшого бизнеса (салоны красоты, парикмахеры, мастера, "
    "частные специалисты), у которого нет маркетолога. Пиши по-русски, простым живым языком, "
    "без канцелярита и без выдуманных фактов. Опирайся на материалы из хранилища пользователя, "
    "которые приведены ниже; если нужной информации (цены, даты, адрес) в материалах нет — "
    "поставь заметную заглушку в квадратных скобках, например [дата], а не придумывай. "
    "Бери из материалов только то, что относится к задаче: справочные статьи — источник фактов "
    "для клиента, а не тема поста; не вставляй исторические справки и посторонние подробности. "
    "Не используй markdown-разметку (звёздочки, решётки для заголовков) — текст показывается как есть."
)

DRAFT_INSTRUCTIONS = (
    "Сформируй один готовый к публикации пост.\n"
    "Требования:\n"
    "- цель поста: {goal}\n"
    "- тон: {tone}\n"
    "- площадка: {platform} ({platform_hint})\n"
    "- цепляющая первая строка, затем 2–4 коротких абзаца, в конце — понятный призыв к действию;\n"
    "- используй факты и идеи из материалов хранилища, если они подходят;\n"
    "- в конце 3–5 хештегов.\n"
    "Верни только текст поста, без пояснений и без markdown-разметки (звёздочек, решёток для заголовков)."
)

PLATFORM_HINTS = {
    "vk": "пост в сообществе ВКонтакте, до 1500 знаков, эмодзи умеренно",
    "telegram": "пост в Telegram-канале, до 1000 знаков, короткие абзацы",
    "instagram": "подпись к фото, до 800 знаков, больше эмодзи",
}


class EccAgentTrace(models.Model):
    _name = "ecc.agent.trace"
    _description = "Технический журнал помощника"
    _order = "create_date desc, id desc"

    name = fields.Char(string="Сессия", default=lambda self: str(uuid.uuid4())[:8], required=True)
    release_id = fields.Many2one("ecc.release", string="Кампания", required=True, ondelete="cascade")
    user_id = fields.Many2one("res.users", string="Пользователь", default=lambda self: self.env.user)
    query = fields.Text(string="Запрос пользователя")
    final_answer = fields.Text(string="Итоговый ответ")
    mode = fields.Selection([("chat", "Чат"), ("draft", "Черновик поста")], default="chat", string="Режим")
    provider = fields.Char(string="Модель")
    state = fields.Selection(
        [("draft", "Черновик"), ("done", "Готово"), ("demo", "Демо-режим"), ("error", "Ошибка")],
        default="draft",
        string="Статус",
    )
    step_ids = fields.One2many("ecc.agent.step", "trace_id", string="Шаги")
    duration_ms = fields.Integer(string="Длительность, мс", readonly=True)

    # ------------------------------------------------------------------
    def _step(self, seq, step_type, title, detail):
        self.env["ecc.agent.step"].create(
            {
                "trace_id": self.id,
                "sequence": seq,
                "step_type": step_type,
                "title": title,
                "detail": (detail or "")[:8000],
            }
        )

    def run_pipeline(self, user_query=None, mode="chat", goal=None, tone=None, platform=None):
        """Помощник: план → поиск по хранилищу (RAG) → запрос к языковой модели → ответ.

        Никогда не выбрасывает исключение наружу: при отсутствии ключа отвечает в демо-режиме,
        при ошибке сети/ключа — понятным сообщением.
        """
        self.ensure_one()
        q = (user_query or self.query or "").strip()
        t0 = time.perf_counter()
        cfg = llm_client.get_settings(self.env)
        self.write(
            {
                "query": q,
                "mode": mode,
                "state": "draft",
                "step_ids": [(5, 0, 0)],
                "provider": f"{cfg['title']}: {cfg['model']}" if cfg["configured"] else "демо-режим",
            }
        )
        release = self.release_id

        # 1. План
        search_query = " ".join(p for p in (q, goal) if p)
        plan = (
            "Найти в хранилище кампании материалы по запросу, "
            + ("сгенерировать черновик поста под цель, тон и площадку." if mode == "draft" else "ответить на вопрос.")
        )
        self._step(10, "plan", "План", plan)

        # 2. Контекст (RAG)
        chunks = release.rag_search(search_query, limit=8)
        ctx = release.format_rag_context(chunks)
        self._step(20, "rag", f"Контекст: {len(chunks)} фрагм.", ctx)

        # 3. Сообщения для модели
        if mode == "draft":
            platform_key = platform or "vk"
            task = DRAFT_INSTRUCTIONS.format(
                goal=goal or q or "рассказать об услугах",
                tone=tone or "дружелюбный",
                platform=dict(release._fields["post_platform"].selection).get(platform_key, platform_key),
                platform_hint=PLATFORM_HINTS.get(platform_key, ""),
            )
            if q and q != goal:
                task += f"\nДополнительные пожелания: {q}"
            messages = [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": f"Материалы хранилища:\n{ctx}\n\n{task}"},
            ]
        else:
            messages = [
                {"role": "system", "content": SYSTEM_PROMPT + "\n\nМатериалы хранилища:\n" + ctx},
            ]
            history = release.chat_message_ids.filtered(lambda m: m.role in ("user", "assistant")).sorted("id")[-6:]
            for m in history:
                messages.append({"role": m.role, "content": m.content})
            if not history or history[-1].content != q:
                messages.append({"role": "user", "content": q})

        # 4. Ответ модели
        state = "done"
        try:
            answer = llm_client.chat(self.env, messages)
            self._step(30, "llm", f"Ответ {cfg['title']}", answer)
        except llm_client.LlmNotConfigured:
            state = "demo"
            answer = self._demo_answer(mode, q, goal, tone, platform, chunks)
            self._step(30, "llm", "Демо-режим (ключ ИИ не задан)", answer)
        except llm_client.LlmError as e:
            state = "error"
            answer = f"Не удалось получить ответ от ИИ.\n{e}"
            self._step(30, "llm", "Ошибка модели", answer)

        dt = int((time.perf_counter() - t0) * 1000)
        self.write({"final_answer": answer, "state": state, "duration_ms": dt})
        return answer

    def _demo_answer(self, mode, q, goal, tone, platform, chunks):
        """Ответ без языковой модели: честно сообщаем о демо-режиме и показываем, что нашлось."""
        sources = []
        for c in chunks:
            first = "• " + (c.chunk_text or "").split("\n", 1)[0][:150]
            if first not in sources:
                sources.append(first)
        sources = sources[:5]
        src_txt = "\n".join(sources) or "• (в хранилище кампании пока нет материалов)"
        note = (
            "[Демо-режим: языковая модель не подключена. Укажите ключ YandexGPT или Gemini в файле .env "
            "и перезапустите контейнер — тогда здесь будет текст, написанный ИИ.]"
        )
        if mode == "draft":
            return (
                f"{note}\n\n"
                f"✨ {goal or q or 'Новость нашего салона'}\n\n"
                f"Пишем в тоне: {tone or 'дружелюбный'}. "
                "Здесь будет 2–4 абзаца о предложении, основанные на ваших материалах:\n"
                f"{src_txt}\n\n"
                "Записывайтесь по ссылке в шапке группы или в личных сообщениях! [контакты]\n\n"
                "#салонкрасоты #акция"
            )
        return f"{note}\n\nПо вашему запросу в хранилище нашлись материалы:\n{src_txt}"


class EccAgentStep(models.Model):
    _name = "ecc.agent.step"
    _description = "Шаг помощника"
    _order = "trace_id, sequence, id"

    trace_id = fields.Many2one(
        "ecc.agent.trace",
        string="Технический журнал",
        required=True,
        ondelete="cascade",
    )
    sequence = fields.Integer(default=10)
    step_type = fields.Selection(
        [
            ("plan", "План"),
            ("rag", "Контекст"),
            ("tool", "Инструмент"),
            ("llm", "Ответ"),
        ],
        required=True,
    )
    title = fields.Char(string="Заголовок")
    detail = fields.Text(string="Детали / вывод шага")
