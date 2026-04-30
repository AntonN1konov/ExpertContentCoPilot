# -*- coding: utf-8 -*-
from odoo import fields, models


class EccRagChunk(models.Model):
    _name = "ecc.rag.chunk"
    _description = "Фрагмент для RAG (лексический поиск)"
    _order = "release_id, material_id, sequence, id"

    release_id = fields.Many2one(
        "ecc.release",
        string="Выпуск",
        required=True,
        ondelete="cascade",
        index=True,
    )
    material_id = fields.Many2one(
        "ecc.material",
        string="Материал",
        required=True,
        ondelete="cascade",
        index=True,
    )
    sequence = fields.Integer(default=10)
    chunk_text = fields.Text(string="Текст чанка", required=True)
    # Поле для будущих эмбеддингов (pgvector / внешний сервис)
    embedding_json = fields.Text(string="Эмбеддинг (JSON, опционально)")
