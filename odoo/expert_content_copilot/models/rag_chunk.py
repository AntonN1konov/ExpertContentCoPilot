# -*- coding: utf-8 -*-
import re

from odoo import fields, models

_WORD_RE = re.compile(r"\w+", re.UNICODE)
_STOP = {
    "что", "это", "как", "для", "или", "при", "так", "его", "она", "они", "оно", "все", "уже",
    "был", "мне", "нам", "вам", "наш", "ваш", "под", "над", "без", "про", "чем", "где", "кто",
    "the", "and", "for", "with", "http", "https", "www", "com",
}


def stems(text):
    """Грубая «основа» слов для русского языка: первые 5 символов слова длиной от 3 букв.

    Этого хватает, чтобы «акция», «акции», «акциях» совпадали, без внешних библиотек.
    """
    out = set()
    for w in _WORD_RE.findall((text or "").lower()):
        if len(w) < 3 or w in _STOP or w.isdigit():
            continue
        out.add(w[:5])
    return out


def split_text_chunks(text, max_chars=1200, overlap=100):
    """Нарезка длинного текста на перекрывающиеся фрагменты."""
    text = (text or "").strip()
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


class EccRagChunk(models.Model):
    _name = "ecc.rag.chunk"
    _description = "Фрагмент контекста помощника"
    _order = "release_id, sequence, id"

    release_id = fields.Many2one(
        "ecc.release",
        string="Кампания",
        required=True,
        ondelete="cascade",
        index=True,
    )
    material_id = fields.Many2one(
        "ecc.material",
        string="Пост",
        ondelete="cascade",
        index=True,
    )
    resource_id = fields.Many2one(
        "ecc.resource",
        string="Материал хранилища",
        ondelete="cascade",
        index=True,
    )
    source_name = fields.Char(string="Источник", compute="_compute_source_name")
    sequence = fields.Integer(default=10)
    chunk_text = fields.Text(string="Фрагмент текста", required=True)
    # Поле для будущих эмбеддингов (pgvector / внешний сервис)
    embedding_json = fields.Text(string="Эмбеддинг (JSON, опционально)")

    def _compute_source_name(self):
        for ch in self:
            if ch.resource_id:
                ch.source_name = f"Хранилище: {ch.resource_id.name}"
            elif ch.material_id:
                ch.source_name = f"Пост: {ch.material_id.name}"
            else:
                ch.source_name = ""
