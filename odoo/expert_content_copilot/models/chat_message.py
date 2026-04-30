# -*- coding: utf-8 -*-
from odoo import fields, models


class EccChatMessage(models.Model):
    _name = "ecc.chat.message"
    _description = "Сообщение чата выпуска"
    _order = "create_date asc, id asc"

    release_id = fields.Many2one(
        "ecc.release",
        string="Выпуск",
        required=True,
        ondelete="cascade",
        index=True,
    )
    user_id = fields.Many2one("res.users", string="Автор", default=lambda self: self.env.user)
    role = fields.Selection(
        [("user", "Вы"), ("assistant", "Ассистент"), ("system", "Система")],
        string="Роль",
        required=True,
        default="user",
    )
    content = fields.Text(string="Сообщение", required=True)
    trace_id = fields.Many2one("ecc.agent.trace", string="Трасса", ondelete="set null")
