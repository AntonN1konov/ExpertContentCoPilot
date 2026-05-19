# -*- coding: utf-8 -*-
import json

from odoo import fields, models


class EccContentVersion(models.Model):
    _name = "ecc.content.version"
    _description = "Правка поста (снимок состояния)"
    _order = "create_date desc, id desc"

    material_id = fields.Many2one(
        "ecc.material",
        string="Материал",
        required=True,
        ondelete="cascade",
        index=True,
    )
    release_id = fields.Many2one(
        related="material_id.release_id",
        store=True,
        readonly=True,
    )
    label = fields.Char(string="Метка версии")
    snapshot_json = fields.Text(string="Снимок JSON", required=True)
    create_uid = fields.Many2one("res.users", string="Автор", readonly=True)
    create_date = fields.Datetime(string="Создано", readonly=True)

    def snapshot_dict(self):
        self.ensure_one()
        try:
            return json.loads(self.snapshot_json or "{}")
        except json.JSONDecodeError:
            return {}

    def action_restore(self):
        """Восстановить поля поста из снимка (осторожно: перезапись текущего)."""
        for rec in self:
            data = rec.snapshot_dict()
            mat = rec.material_id
            mat.write(
                {
                    "material_type": data.get("material_type") or mat.material_type,
                    "link_url": data.get("link_url", ""),
                    "note_text": data.get("note_text", ""),
                    "attachment_id": data.get("attachment_id") or False,
                    "status": data.get("status") or mat.status,
                    "channel": data.get("channel", ""),
                    "publish_date": data.get("publish_date") or False,
                    "vk_schedule_wall_publish": bool(data.get("vk_schedule_wall_publish")),
                }
            )
            mat.action_reindex_rag()
        return True
