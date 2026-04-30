# -*- coding: utf-8 -*-
import time
import uuid

from odoo import fields, models


class EccAgentTrace(models.Model):
    _name = "ecc.agent.trace"
    _description = "Трасса агента (шаги для отладки и метрик)"
    _order = "create_date desc, id desc"

    name = fields.Char(string="Сессия", default=lambda self: str(uuid.uuid4())[:8], required=True)
    release_id = fields.Many2one("ecc.release", string="Выпуск", required=True, ondelete="cascade")
    user_id = fields.Many2one("res.users", string="Пользователь", default=lambda self: self.env.user)
    query = fields.Text(string="Запрос пользователя")
    final_answer = fields.Text(string="Итоговый ответ")
    state = fields.Selection(
        [("draft", "Черновик"), ("done", "Готово"), ("error", "Ошибка")],
        default="draft",
    )
    step_ids = fields.One2many("ecc.agent.step", "trace_id", string="Шаги")
    duration_ms = fields.Integer(string="Длительность, мс", readonly=True)

    def run_pipeline(self, user_query=None):
        """Упрощённый агент: план → RAG → сборка ответа (без внешнего LLM)."""
        self.ensure_one()
        q = (user_query or self.query or "").strip()
        t0 = time.perf_counter()
        self.write({"query": q, "state": "draft", "step_ids": [(5, 0, 0)]})
        Step = self.env["ecc.agent.step"]

        Step.create(
            {
                "trace_id": self.id,
                "sequence": 10,
                "step_type": "plan",
                "title": "План",
                "detail": "Собрать контекст из RAG по запросу пользователя.",
            }
        )
        ctx = self.release_id.build_agent_context(q)
        Step.create(
            {
                "trace_id": self.id,
                "sequence": 20,
                "step_type": "rag",
                "title": "RAG",
                "detail": ctx[:8000],
            }
        )
        # Заглушка «LLM»: в проде заменить вызовом HTTP к YandexGPT / OpenAI
        answer = (
            "[Демо-агент без внешней модели]\n\n"
            "Контекст собран по выпуску. Ниже фрагмент для будущего промпта:\n\n"
            f"{ctx[:4000]}"
        )
        Step.create(
            {
                "trace_id": self.id,
                "sequence": 30,
                "step_type": "llm",
                "title": "Ответ",
                "detail": answer[:8000],
            }
        )
        dt = int((time.perf_counter() - t0) * 1000)
        self.write({"final_answer": answer, "state": "done", "duration_ms": dt})
        return answer


class EccAgentStep(models.Model):
    _name = "ecc.agent.step"
    _description = "Шаг агента"
    _order = "trace_id, sequence, id"

    trace_id = fields.Many2one(
        "ecc.agent.trace",
        string="Трасса",
        required=True,
        ondelete="cascade",
    )
    sequence = fields.Integer(default=10)
    step_type = fields.Selection(
        [
            ("plan", "План"),
            ("rag", "RAG"),
            ("tool", "Инструмент"),
            ("llm", "LLM"),
        ],
        required=True,
    )
    title = fields.Char(string="Заголовок")
    detail = fields.Text(string="Детали / вывод шага")
