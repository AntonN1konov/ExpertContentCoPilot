# -*- coding: utf-8 -*-
import base64
import json
import logging
import os

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from . import vk_wall
from .rag_chunk import split_text_chunks

_logger = logging.getLogger(__name__)

_MAX_VK_PHOTO_BYTES = 50 * 1024 * 1024


class EccMaterial(models.Model):
    _name = "ecc.material"
    _description = "Пост для публикации"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "sequence, id"

    name = fields.Char(string="Название", required=True, default="Материал")
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    release_id = fields.Many2one(
        "ecc.release",
        string="Кампания",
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
    channel = fields.Char(string="Площадка")
    publish_date = fields.Date(string="Дата публикации")
    vk_schedule_wall_publish = fields.Boolean(
        string="Отложить пост ВК до даты публикации",
        default=False,
        help="При включении и заполненной «Дата публикации» запись отправится на стену сообщества не раньше этой "
        "(по времени выполнения службы Cron в Odoo). Статус: «Готово» или «Опубликовано».",
    )
    repeat_weekly = fields.Boolean(
        string="Повторять каждую неделю",
        default=False,
        help="После публикации в ВК автоматически создаётся такой же пост на ту же дату через неделю "
        "(например, «каждую среду — пост со скидками»).",
    )
    vk_wall_post_id = fields.Char(string="ID поста ВК", readonly=True, copy=False)
    vk_wall_url = fields.Char(string="Ссылка на пост ВК", compute="_compute_vk_wall_url", store=False)
    vk_published_at = fields.Datetime(string="Опубликовано в ВК", readonly=True, copy=False)
    vk_publish_error = fields.Text(string="Ошибка публикации ВК", readonly=True, copy=False)
    version_ids = fields.One2many("ecc.content.version", "material_id", string="История правок")
    version_count = fields.Integer(compute="_compute_version_count")
    chunk_ids = fields.One2many("ecc.rag.chunk", "material_id", string="Технический контекст помощника")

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

    @api.depends("vk_wall_post_id", "release_id")
    def _compute_vk_wall_url(self):
        cfg = self.env["ecc.vk.config"].sudo().search([], limit=1)
        gid = cfg.group_id if cfg else 0
        for rec in self:
            if rec.vk_wall_post_id and gid:
                oid = -abs(int(gid))
                rec.vk_wall_url = f"https://vk.com/wall{oid}_{rec.vk_wall_post_id}"
            else:
                rec.vk_wall_url = False

    def _vk_plain_text_for_wall(self):
        """Текст для wall.post; может быть пустым, если есть картинка."""
        self.ensure_one()
        parts = []
        if self.note_text and self.note_text.strip():
            parts.append(self.note_text.strip())
        if self.link_url and self.link_url.strip():
            parts.append(self.link_url.strip())
        message = "\n\n".join(parts) if parts else ""
        limit = 3900
        if len(message) > limit:
            message = message[: limit - 1] + "…"
        return message

    def _vk_wall_image_blob(self):
        """Возвращает (bytes, filename) для ir.attachment-изображения или (None, None)."""
        self.ensure_one()
        att = self.attachment_id
        if not att:
            return None, None
        name = att.name or "photo.jpg"
        ext = os.path.splitext(name)[1].lower()
        mime = (att.mimetype or "").lower()
        if not mime.startswith("image/") and ext not in (".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp"):
            return None, None
        raw = False
        if att.datas:
            try:
                raw = base64.b64decode(att.datas)
            except (ValueError, TypeError):
                raw = False
        if raw is False or raw is None:
            return None, None
        size = len(raw)
        if size > _MAX_VK_PHOTO_BYTES:
            raise UserError(_("Файл слишком крупный для ВК (>50 МБ)."))
        base = "".join(c if (c.isalnum() or c in "._-") else "_" for c in os.path.basename(name or "photo"))
        ascii_name = (base[-80:] if len(base) > 80 else (base or "photo"))
        lower = ascii_name.lower()
        if not lower.endswith((".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp")):
            ascii_name = ascii_name.rstrip("._") + ".jpg"
        return raw, ascii_name


    def action_publish_vk_community(self):
        """Стена сообщества: wall.post (текст, ссылка, одно изображение из поста)."""
        cfg = self.env["ecc.vk.config"].sudo().search([], limit=1)
        if not cfg or not cfg.group_access_token or not cfg.group_id:
            raise UserError(
                _("В настройках ВК не заданы «ID сообщества» и «Токен доступа» (Эксперт CoPilot — ВКонтакте, только администратор).")
            )
        tok = cfg.group_access_token.strip()
        gid = cfg.group_id
        for rec in self:
            try:
                message = rec._vk_plain_text_for_wall()
                attach = None
                blob, fname = rec._vk_wall_image_blob()
                if blob:
                    attach = vk_wall.vk_wall_photo_attachment_string(tok, gid, blob, filename=fname or "photo.jpg")
                if not message and not attach:
                    raise UserError(
                        _("Добавьте текст заметки, ссылку или файл-картинку — для ВК нужен хотя бы один из элементов.")
                    )
                post_id = vk_wall.vk_wall_post_from_group(tok, gid, message, attachments=attach, timeout=120)
                rec.write(
                    {
                        "vk_wall_post_id": str(post_id),
                        "vk_published_at": fields.Datetime.now(),
                        "vk_publish_error": False,
                        "vk_schedule_wall_publish": False,
                        "status": "published",
                        "channel": rec.channel or "VK (сообщество)",
                    }
                )
                bits = []
                if message:
                    bits.append(_("текст или ссылка"))
                if attach:
                    bits.append(_("фото"))
                parts_log = " + ".join(bits) if bits else "?"
                rec.message_post(
                    body=_("Опубликовано на стене сообщества ВКонтакте (%s). post_id=%s.") % (parts_log, post_id)
                )
                if rec.repeat_weekly:
                    rec._create_next_weekly()
            except ValueError as e:
                rec.write({"vk_publish_error": str(e)})
                raise UserError(str(e)) from e
        return True

    def _create_next_weekly(self):
        """Копия поста на следующую неделю — для регулярных рубрик."""
        self.ensure_one()
        base = self.publish_date or fields.Date.context_today(self)
        nxt = self.copy(
            {
                "name": self.name,
                "publish_date": fields.Date.add(base, days=7),
                "status": "ready",
                "vk_schedule_wall_publish": True,
                "repeat_weekly": True,
            }
        )
        self.repeat_weekly = False  # повтор «переезжает» на новую запись
        self.message_post(body=_("Следующий выпуск рубрики запланирован на %s.") % nxt.publish_date)
        return nxt

    @api.model
    def cron_vk_publish_scheduled(self):
        """Раз в несколько минут: посты с флагом, датой публикации <= сегодня и без отправленного поста."""
        today = fields.Date.context_today(self)
        domain = [
            ("vk_schedule_wall_publish", "=", True),
            ("publish_date", "!=", False),
            ("publish_date", "<=", today),
            ("status", "in", ("ready", "published")),
            "|",
            ("vk_wall_post_id", "=", False),
            ("vk_wall_post_id", "=", ""),
        ]
        mats = self.search(domain, limit=80, order="publish_date asc, id asc")
        for mat in mats:
            try:
                mat.action_publish_vk_community()
            except UserError as e:
                _logger.warning("ECC VK cron: пост %s не опубликован: %s", mat.id, str(e))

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
            "vk_schedule_wall_publish": bool(self.vk_schedule_wall_publish),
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
        if {"name", "note_text", "link_url", "attachment_id", "material_type"} & set(vals):
            self.action_reindex_rag()
        return result

    def action_reindex_rag(self):
        Chunk = self.env["ecc.rag.chunk"]
        for rec in self:
            Chunk.search([("material_id", "=", rec.id)]).unlink()
            texts = []
            for piece in split_text_chunks(rec.note_text):
                texts.append(f"Пост «{rec.name}»:\n{piece}")
            if rec.link_url:
                texts.append(f"Пост «{rec.name}», ссылка: {rec.link_url}")
            if rec.attachment_id:
                texts.append(f"Пост «{rec.name}», файл: {rec.attachment_id.name}")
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
