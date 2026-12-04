# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import UserError

from . import llm_client
from .rag_chunk import stems

TONES = [
    ("friendly", "Дружелюбный"),
    ("expert", "Экспертный"),
    ("selling", "Продающий"),
    ("playful", "Игривый, с юмором"),
    ("calm", "Спокойный, заботливый"),
]
PLATFORMS = [
    ("vk", "ВКонтакте"),
    ("telegram", "Telegram"),
    ("instagram", "Instagram"),
]


class EccRelease(models.Model):
    _name = "ecc.release"
    _description = "Кампания публикаций"
    _inherit = ["mail.thread", "mail.activity.mixin"]

    name = fields.Char(string="Название", required=True, tracking=True)
    active = fields.Boolean(default=True)
    user_id = fields.Many2one(
        "res.users",
        string="Владелец",
        default=lambda self: self.env.user,
        required=True,
        tracking=True,
    )
    company_id = fields.Many2one(
        "res.company",
        string="Компания",
        default=lambda self: self.env.company,
        required=True,
    )
    material_ids = fields.One2many("ecc.material", "release_id", string="Посты")
    resource_ids = fields.One2many("ecc.resource", "release_id", string="Материалы хранилища")
    chat_message_ids = fields.One2many("ecc.chat.message", "release_id", string="Сообщения чата")
    pending_prompt = fields.Text(string="Сообщение помощнику")
    material_count = fields.Integer(compute="_compute_material_count")
    resource_count = fields.Integer(compute="_compute_material_count")

    # Параметры генерации черновика поста
    post_goal = fields.Char(
        string="Цель поста",
        help="О чём пост и чего вы хотите добиться, например: «Анонс мастер-класса по укладке 15 марта, набрать 8 человек».",
    )
    post_tone = fields.Selection(TONES, string="Тон", default="friendly")
    post_platform = fields.Selection(PLATFORMS, string="Площадка", default="vk")
    llm_status = fields.Char(string="ИИ", compute="_compute_llm_status")
    llm_configured = fields.Boolean(compute="_compute_llm_status")

    def _compute_llm_status(self):
        cfg = llm_client.get_settings(self.env)
        text = llm_client.status_text(self.env)
        for rec in self:
            rec.llm_status = text
            rec.llm_configured = cfg["configured"]

    @api.depends("material_ids", "resource_ids")
    def _compute_material_count(self):
        for rec in self:
            rec.material_count = len(rec.material_ids)
            rec.resource_count = len(rec.resource_ids)

    def _reopen(self):
        return {
            "type": "ir.actions.act_window",
            "name": _("Кампания"),
            "res_model": "ecc.release",
            "res_id": self.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_generate_draft(self):
        """Сгенерировать черновик поста по материалам хранилища под цель, тон и площадку."""
        self.ensure_one()
        goal = (self.post_goal or "").strip()
        if not goal:
            raise UserError(_("Напишите цель поста — о чём он и чего вы хотите добиться."))
        tone_label = dict(TONES).get(self.post_tone, "дружелюбный")
        trace = self.env["ecc.agent.trace"].create({"release_id": self.id, "query": goal, "mode": "draft"})
        text = trace.run_pipeline(goal, mode="draft", goal=goal, tone=tone_label, platform=self.post_platform)
        Chat = self.env["ecc.chat.message"]
        Chat.create({"release_id": self.id, "role": "user", "content": _("Черновик поста: %s (тон: %s, площадка: %s)") % (
            goal, tone_label, dict(PLATFORMS).get(self.post_platform))})
        if trace.state == "error":
            Chat.create({"release_id": self.id, "role": "assistant", "content": text, "trace_id": trace.id})
            return self._reopen()
        post = self.env["ecc.material"].create(
            {
                "release_id": self.id,
                "name": goal[:120],
                "material_type": "note",
                "note_text": text,
                "status": "draft",
                "channel": dict(PLATFORMS).get(self.post_platform),
            }
        )
        post.action_create_version(label=_("Черновик от ИИ"))
        Chat.create(
            {
                "release_id": self.id,
                "role": "assistant",
                "content": _("Готов черновик «%s» — он в ленте постов со статусом «Черновик».\n\n%s") % (post.name, text),
                "trace_id": trace.id,
            }
        )
        return {
            "type": "ir.actions.act_window",
            "name": _("Черновик поста"),
            "res_model": "ecc.material",
            "res_id": post.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_open_materials(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": "Посты",
            "res_model": "ecc.material",
            "view_mode": "tree,form",
            "domain": [("release_id", "=", self.id)],
            "context": {"default_release_id": self.id},
        }

    def action_agent_demo(self):
        """Техническая проверка помощника для администратора."""
        self.ensure_one()
        Trace = self.env["ecc.agent.trace"]
        trace = Trace.create(
            {
                "release_id": self.id,
                "query": "Кратко собери смысл постов кампании.",
            }
        )
        trace.run_pipeline(trace.query)
        return {
            "type": "ir.actions.act_window",
            "name": "Технический журнал помощника",
            "res_model": "ecc.agent.trace",
            "res_id": trace.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_send_chat_message(self):
        """Сообщение пользователя и ответ помощника."""
        self.ensure_one()
        prompt = (self.pending_prompt or "").strip()
        if not prompt:
            return True
        Chat = self.env["ecc.chat.message"]
        Trace = self.env["ecc.agent.trace"]
        Chat.create(
            {
                "release_id": self.id,
                "role": "user",
                "content": prompt,
            }
        )
        trace = Trace.create({"release_id": self.id, "query": prompt})
        answer = trace.run_pipeline(prompt)
        Chat.create(
            {
                "release_id": self.id,
                "role": "assistant",
                "content": answer or "Нет ответа.",
                "trace_id": trace.id,
            }
        )
        self.pending_prompt = False
        return self._reopen()

    def rag_search(self, query, limit=8):
        """Поиск по хранилищу и постам кампании.

        Лексический RAG: совпадение «основ» слов запроса и фрагмента (без эмбеддингов).
        Если совпадений нет, возвращаются первые фрагменты хранилища, чтобы помощник всё равно
        видел материалы кампании.
        """
        self.ensure_one()
        Chunk = self.env["ecc.rag.chunk"]
        chunks = Chunk.search([("release_id", "=", self.id)])
        if not chunks:
            return Chunk
        q = stems(query)
        scored = []
        for ch in chunks:
            score = len(q & stems(ch.chunk_text)) if q else 0
            if ch.resource_id:
                score += 0.5  # материалы хранилища важнее уже написанных постов
            scored.append((score, ch.id))
        scored.sort(key=lambda x: (-x[0], x[1]))
        ids = [i for s, i in scored[:limit]]
        return Chunk.browse(ids)

    @staticmethod
    def format_rag_context(chunks, max_chars=7000):
        parts = []
        total = 0
        for i, c in enumerate(chunks, 1):
            piece = f"[{i}] {c.source_name}\n{c.chunk_text}\n"
            if total + len(piece) > max_chars:
                break
            parts.append(piece)
            total += len(piece)
        return "\n".join(parts) or "(в хранилище кампании пока нет материалов)"

    def build_agent_context(self, user_query, rag_limit=6):
        """Сборка контекста для помощника: кампания и релевантные тексты."""
        self.ensure_one()
        return f"Кампания: {self.name}\n\n" + self.format_rag_context(self.rag_search(user_query, limit=rag_limit))

    def action_reindex_all(self):
        for rec in self:
            rec.resource_ids.action_reindex_rag()
            rec.material_ids.action_reindex_rag()
        return True
