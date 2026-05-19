# -*- coding: utf-8 -*-

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class EccVkConfig(models.Model):
    _name = "ecc.vk.config"
    _description = "Expert CoPilot / Настройки ВКонтакте"

    active = fields.Boolean(default=True)
    group_id = fields.Integer(
        string="ID сообщества",
        required=True,
        default=0,
        help="Числовой id сообщества без минуса (как в ссылке club123456789).",
    )
    group_access_token = fields.Char(
        string="Токен доступа",
        help="Права: публикация на стену сообщества от его имени (wall) и загрузка фото на стену (photos). Часто токен пользователя-создателя с offline или ключ доступа сообщества с соответствующими разрешениями.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        if self.env["ecc.vk.config"].sudo().search_count([]) >= 1:
            raise UserError(_("Разрешена только одна запись настроек ВКонтакте."))
        return super().create(vals_list)
