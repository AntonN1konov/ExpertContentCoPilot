# -*- coding: utf-8 -*-
from odoo import api, fields, models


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
    resource_ids = fields.One2many("ecc.resource", "release_id", string="Ресурсы")
    chat_message_ids = fields.One2many("ecc.chat.message", "release_id", string="Сообщения чата")
    pending_prompt = fields.Text(string="Сообщение помощнику")
    material_count = fields.Integer(compute="_compute_material_count")

    @api.depends("material_ids")
    def _compute_material_count(self):
        for rec in self:
            rec.material_count = len(rec.material_ids)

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
        return {
            "type": "ir.actions.act_window",
            "name": "Кампания",
            "res_model": "ecc.release",
            "res_id": self.id,
            "view_mode": "form",
            "target": "current",
        }

    def rag_search(self, query, limit=8):
        """Внутренний поиск по текстам постов."""
        self.ensure_one()
        if not query or not query.strip():
            return self.env["ecc.rag.chunk"]
        q_tokens = set(query.lower().split())
        chunks = self.env["ecc.rag.chunk"].search([("release_id", "=", self.id)])
        scored = []
        for ch in chunks:
            score = len(q_tokens & set(ch.chunk_text.lower().split()))
            if score:
                scored.append((score, ch.id))
        scored.sort(key=lambda x: (-x[0], x[1]))
        ids = [i for _, i in scored[:limit]]
        return self.env["ecc.rag.chunk"].browse(ids)

    def build_agent_context(self, user_query, rag_limit=6):
        """Сборка контекста для помощника: кампания и релевантные тексты."""
        self.ensure_one()
        chunks = self.rag_search(user_query, limit=rag_limit)
        parts = [f"Кампания: {self.name}\n"]
        for c in chunks:
            parts.append(f"[{c.material_id.display_name}]\n{c.chunk_text}\n")
        return "\n".join(parts)
