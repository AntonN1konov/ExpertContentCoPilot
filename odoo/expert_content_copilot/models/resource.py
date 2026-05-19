# -*- coding: utf-8 -*-
from odoo import fields, models

_TYPE_ICONS = {
    "idea": "fa-lightbulb-o",
    "text": "fa-file-text-o",
    "image": "fa-image",
    "document": "fa-file-o",
}


class EccResource(models.Model):
    _name = "ecc.resource"
    _description = "Ресурс кампании (файлы, идеи, тексты, изображения)"
    _order = "resource_type, name"

    name = fields.Char(string="Название", required=True)
    resource_type = fields.Selection(
        [
            ("idea", "Идея"),
            ("text", "Текст"),
            ("image", "Изображение"),
            ("document", "Документ"),
        ],
        string="Тип",
        default="idea",
        required=True,
    )
    content = fields.Text(string="Содержимое")
    attachment_id = fields.Many2one(
        "ir.attachment",
        string="Файл",
        ondelete="set null",
    )
    release_id = fields.Many2one(
        "ecc.release",
        string="Кампания",
        required=True,
        ondelete="cascade",
        index=True,
    )
