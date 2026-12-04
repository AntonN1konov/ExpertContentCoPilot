# -*- coding: utf-8 -*-
import html
import logging
import re
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from .rag_chunk import split_text_chunks

_logger = logging.getLogger(__name__)

_FETCH_TIMEOUT = 10
_FETCH_MAX_BYTES = 2 * 1024 * 1024
_FETCH_MAX_TEXT = 6000


class _PageTextParser(HTMLParser):
    """Достаёт заголовок, описание и видимый текст из HTML-страницы (без внешних библиотек)."""

    _SKIP = {"script", "style", "noscript", "svg", "nav", "footer", "header", "form", "iframe"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.description = ""
        self._in_title = False
        self._skip_depth = 0
        self._parts = []
        self._para_depth = 0
        self._para = []

    _PARA = {"p", "li", "h1", "h2", "h3", "blockquote"}

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "title":
            self._in_title = True
        elif tag == "meta":
            key = (a.get("name") or a.get("property") or "").lower()
            if key in ("description", "og:description") and not self.description:
                self.description = (a.get("content") or "").strip()
            if key == "og:title" and not self.title:
                self.title = (a.get("content") or "").strip()
        elif tag in self._SKIP:
            self._skip_depth += 1
        elif tag in self._PARA:
            self._para_depth += 1

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        elif tag in self._SKIP and self._skip_depth:
            self._skip_depth -= 1
        elif tag in self._PARA and self._para_depth:
            self._para_depth -= 1
            if not self._para_depth:
                self._para.append("\n")

    def handle_data(self, data):
        if self._in_title:
            if not self.title:
                self.title = data.strip()
            return
        if self._skip_depth:
            return
        if self._para_depth:
            self._para.append(data)
        t = data.strip()
        if len(t) > 30:  # отбрасываем пункты меню и кнопки
            self._parts.append(t)

    @property
    def text(self):
        # В первую очередь — текст абзацев и списков; если их почти нет, весь заметный текст страницы.
        paras = [re.sub(r"\s+", " ", p).strip() for p in "".join(self._para).split("\n")]
        para_text = "\n".join(p for p in paras if len(p) > 20)
        if len(para_text) > 300:
            return para_text
        return re.sub(r"\s+", " ", " ".join(self._parts)).strip()


def _to_ascii_url(url):
    """Ссылки с кириллицей (IRI) переводим в допустимый для HTTP вид."""
    parts = urllib.parse.urlsplit(url.strip())
    host = parts.hostname.encode("idna").decode("ascii") if parts.hostname else ""
    netloc = host + (f":{parts.port}" if parts.port else "")
    return urllib.parse.urlunsplit(
        (
            parts.scheme,
            netloc,
            urllib.parse.quote(parts.path, safe="/%:@!$&'()*+,;=-._~"),
            urllib.parse.quote(parts.query, safe="=&%:@/?+,;-._~"),
            "",
        )
    )


def fetch_page_summary(url):
    """Возвращает (заголовок, текст) страницы или выбрасывает ValueError."""
    try:
        url = _to_ascii_url(url)
    except (ValueError, UnicodeError) as e:
        raise ValueError(_("Некорректная ссылка")) from e
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (compatible; ExpertContentCoPilot/1.0)",
            "Accept-Language": "ru,en;q=0.8",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=_FETCH_TIMEOUT) as resp:
            ctype = resp.headers.get("Content-Type", "")
            raw = resp.read(_FETCH_MAX_BYTES)
            charset = resp.headers.get_content_charset() or "utf-8"
    except urllib.error.HTTPError as e:
        raise ValueError(_("Сайт ответил ошибкой HTTP %s") % e.code) from e
    except (urllib.error.URLError, TimeoutError, ValueError) as e:
        raise ValueError(_("Не удалось открыть ссылку: %s") % getattr(e, "reason", e)) from e
    if "html" not in ctype and "text" not in ctype:
        raise ValueError(_("По ссылке не веб-страница (%s)") % (ctype or "неизвестный тип"))
    parser = _PageTextParser()
    parser.feed(raw.decode(charset, errors="replace"))
    title = html.unescape(parser.title)[:250]
    body = parser.text
    text = "\n".join(p for p in (parser.description, body) if p)[:_FETCH_MAX_TEXT]
    return title, text


class EccResource(models.Model):
    _name = "ecc.resource"
    _description = "Материал хранилища кампании (ссылки, идеи, тексты, файлы)"
    _order = "sequence, id"

    name = fields.Char(string="Название", required=True, default=lambda self: _("Новый материал"))
    sequence = fields.Integer(default=10)
    resource_type = fields.Selection(
        [
            ("link", "Ссылка"),
            ("idea", "Идея"),
            ("text", "Текст"),
            ("image", "Изображение"),
            ("document", "Документ"),
        ],
        string="Тип",
        default="link",
        required=True,
    )
    url = fields.Char(string="Ссылка (статья, видео…)")
    fetched_text = fields.Text(
        string="Содержимое ссылки",
        help="Заголовок и текст страницы, загруженные по ссылке. Их читает ИИ-помощник. Можно поправить вручную.",
    )
    fetch_error = fields.Char(string="Ошибка загрузки ссылки", readonly=True)
    content = fields.Text(string="Содержимое / заметка")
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
    chunk_ids = fields.One2many("ecc.rag.chunk", "resource_id", string="Фрагменты для ИИ")

    # ------------------------------------------------------------------ ссылки
    def action_fetch_link(self):
        """Загрузить текст страницы по ссылке (вручную по кнопке)."""
        for rec in self:
            if not rec.url:
                raise UserError(_("Сначала укажите ссылку."))
            rec._fetch_link(raise_on_error=True)
        return True

    def _fetch_link(self, raise_on_error=False):
        for rec in self:
            url = (rec.url or "").strip()
            if not url:
                continue
            if not re.match(r"^https?://", url, re.I):
                url = "https://" + url
            try:
                title, text = fetch_page_summary(url)
            except ValueError as e:
                rec.with_context(ecc_no_fetch=True).write({"fetch_error": str(e)})
                if raise_on_error:
                    raise UserError(str(e)) from e
                continue
            vals = {"fetched_text": text or title, "fetch_error": False, "url": url}
            if title and (not rec.name or rec.name in (_("Новый материал"), rec.url, url)):
                vals["name"] = title
            rec.with_context(ecc_no_fetch=True).write(vals)

    # ------------------------------------------------------------------ RAG
    def _rag_texts(self):
        self.ensure_one()
        head = f"{dict(self._fields['resource_type'].selection).get(self.resource_type)}: {self.name}"
        texts = []
        if self.url:
            head += f"\nСсылка: {self.url}"
        body = "\n".join(p for p in (self.fetched_text, self.content) if p and p.strip())
        if self.attachment_id:
            head += f"\nФайл: {self.attachment_id.name}"
        pieces = split_text_chunks(body) or [""]
        for p in pieces:
            texts.append((head + ("\n" + p if p else "")).strip())
        return texts

    def action_reindex_rag(self):
        Chunk = self.env["ecc.rag.chunk"]
        for rec in self:
            rec.chunk_ids.unlink()
            for i, t in enumerate(rec._rag_texts()):
                Chunk.create(
                    {
                        "release_id": rec.release_id.id,
                        "resource_id": rec.id,
                        "sequence": 10 + i,
                        "chunk_text": t,
                    }
                )
        return True

    @api.onchange("url")
    def _onchange_url(self):
        for rec in self:
            if rec.url and (not rec.name or rec.name == _("Новый материал")):
                rec.name = rec.url[:120]

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        if not self.env.context.get("ecc_no_fetch") and not self.env.context.get("install_mode"):
            records.filtered(lambda r: r.url and not r.fetched_text)._fetch_link()
        records.action_reindex_rag()
        return records

    def write(self, vals):
        res = super().write(vals)
        if "url" in vals and not self.env.context.get("ecc_no_fetch") and "fetched_text" not in vals:
            self.filtered("url")._fetch_link()
        if {"name", "url", "fetched_text", "content", "attachment_id", "resource_type"} & set(vals):
            self.action_reindex_rag()
        return res
