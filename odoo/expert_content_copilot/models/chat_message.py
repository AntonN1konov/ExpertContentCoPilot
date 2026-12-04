# -*- coding: utf-8 -*-
from odoo import fields, models


class EccChatMessage(models.Model):
    _name = "ecc.chat.message"
    _description = "Сообщение помощника в кампании"
    _order = "id desc"  # новые сообщения сверху, сразу под полем ввода

    release_id = fields.Many2one(
        "ecc.release",
        string="Кампания",
        required=True,
        ondelete="cascade",
        index=True,
    )
    user_id = fields.Many2one("res.users", string="Автор", default=lambda self: self.env.user)
    role = fields.Selection(
        [("user", "Вы"), ("assistant", "Помощник"), ("system", "Система")],
        string="Роль",
        required=True,
        default="user",
    )
    content = fields.Text(string="Сообщение", required=True)
    trace_id = fields.Many2one("ecc.agent.trace", string="Технический журнал", ondelete="set null")
