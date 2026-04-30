# -*- coding: utf-8 -*-
import json

from odoo import api, fields, models


def _split_text_chunks(text, max_chars=1200, overlap=100):
    if not text:
        return []
    text = text.strip()
    if not text:
        return []
    chunks = []
    start = 0
    n = len(text)
    while start < n:
        end = min(start + max_chars, n)
        piece = text[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= n:
            break
        start = max(end - overlap, start + 1)
    return chunks


class EccMaterial(models.Model):
    _name = "ecc.material"
    _description = "Материал выпуска"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "sequence, id"

    name = fields.Char(string="Название", required=True, default="Материал")
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    release_id = fields.Many2one(
        "ecc.release",
        string="Выпуск",
        required=True,
        ondelete="cascade",
        index=True,
    )
    material_type = fields.Selection(
        [
            ("link", "Ссылка"),
            ("note", "Заметка"),
            ("file", "Файл"),
        ],
        string="Тип",
        required=True,
        default="note",
        tracking=True,
    )
    link_url = fields.Char(string="URL", tracking=True)
    note_text = fields.Text(string="Текст заметки", tracking=True)
    attachment_id = fields.Many2one("ir.attachment", string="Файл", ondelete="set null")
    status = fields.Selection(
        [
            ("idea", "Идея"),
            ("draft", "Черновик"),
            ("ready", "Готово"),
            ("published", "Опубликовано"),
        ],
        string="Статус",
        default="idea",
        tracking=True,
    )
    channel = fields.Char(string="Канал публикации")
    publish_date = fields.Date(string="Дата публикации")
    version_ids = fields.One2many("ecc.content.version", "material_id", string="Версии")
    version_count = fields.Integer(compute="_compute_version_count")
    chunk_ids = fields.One2many("ecc.rag.chunk", "material_id", string="RAG-чанки")

    @api.onchange("material_type", "link_url", "note_text", "attachment_id")
    def _onchange_autoname(self):
        for rec in self:
            if rec.material_type == "link" and rec.link_url:
                rec.name = rec.link_url[:120]
            elif rec.material_type == "note" and rec.note_text:
                rec.name = (rec.note_text[:80] + ("…" if len(rec.note_text) > 80 else "")) or "Заметка"
            elif rec.material_type == "file" and rec.attachment_id:
                rec.name = rec.attachment_id.name or "Файл"
            elif not rec.name or rec.name == "Материал":
                rec.name = "Материал"

    @api.depends("version_ids")
    def _compute_version_count(self):
        for rec in self:
            rec.version_count = len(rec.version_ids)

    def _snapshot_dict(self):
        self.ensure_one()
        return {
            "material_type": self.material_type,
            "link_url": self.link_url or "",
            "note_text": self.note_text or "",
            "attachment_id": self.attachment_id.id if self.attachment_id else False,
            "status": self.status or "idea",
            "channel": self.channel or "",
            "publish_date": fields.Date.to_string(self.publish_date) if self.publish_date else False,
        }

    def action_create_version(self, label=None):
        Version = self.env["ecc.content.version"]
        for rec in self:
            Version.create(
                {
                    "material_id": rec.id,
                    "label": label,
                    "snapshot_json": json.dumps(rec._snapshot_dict(), ensure_ascii=False),
                }
            )

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for rec in records:
            if (not rec.name or rec.name == "Материал") and rec.material_type == "note" and rec.note_text:
                rec.name = (rec.note_text[:80] + ("…" if len(rec.note_text) > 80 else "")) or "Заметка"
            elif (not rec.name or rec.name == "Материал") and rec.material_type == "link" and rec.link_url:
                rec.name = rec.link_url[:120]
        records.action_reindex_rag()
        return records

    def write(self, vals):
        result = super().write(vals)
        if {"note_text", "link_url", "attachment_id", "material_type"} & set(vals):
            self.action_reindex_rag()
        return result

    def action_reindex_rag(self):
        Chunk = self.env["ecc.rag.chunk"]
        for rec in self:
            Chunk.search([("material_id", "=", rec.id)]).unlink()
            texts = []
            if rec.material_type == "note" and rec.note_text:
                texts.extend(_split_text_chunks(rec.note_text))
            if rec.material_type == "link" and rec.link_url:
                texts.append(f"Ссылка: {rec.link_url}")
            if rec.material_type == "file" and rec.attachment_id:
                texts.append(f"Файл: {rec.attachment_id.name}")
            seq = 10
            for t in texts:
                Chunk.create(
                    {
                        "release_id": rec.release_id.id,
                        "material_id": rec.id,
                        "sequence": seq,
                        "chunk_text": t,
                    }
                )
                seq += 10
        return True
