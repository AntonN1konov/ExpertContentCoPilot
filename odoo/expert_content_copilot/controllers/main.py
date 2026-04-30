# -*- coding: utf-8 -*-
import base64

from markupsafe import escape

from odoo import http
from odoo.http import request


class EccRagController(http.Controller):
    @http.route("/ecc/rag/search", type="json", auth="user")
    def rag_search(self, release_id, query, limit=8):
        """JSON API: лексический RAG по чанкам выпуска."""
        rel = http.request.env["ecc.release"].browse(int(release_id))
        if not rel.exists():
            return {"ok": False, "error": "release_not_found"}
        if rel.user_id.id != http.request.env.user.id and not http.request.env.user.has_group("base.group_system"):
            return {"ok": False, "error": "forbidden"}
        chunks = rel.rag_search(query or "", limit=int(limit))
        return {
            "ok": True,
            "chunks": [
                {
                    "id": c.id,
                    "text": c.chunk_text,
                    "material": c.material_id.display_name,
                }
                for c in chunks
            ],
        }


class EccMessengerController(http.Controller):
    def _get_release(self, release_id=None):
        Release = request.env["ecc.release"]
        if release_id:
            release = Release.browse(int(release_id))
            if release.exists():
                return release
        return Release.search([], limit=1, order="id desc")

    def _redirect(self, release):
        url = "/ecc/app"
        if release and release.exists():
            url = f"/ecc/app/{release.id}"
        return request.redirect(url)

    def _create_attachment_for_material(self, material, upload):
        if not upload:
            return False
        raw = upload.read()
        if not raw:
            return False
        attachment = request.env["ir.attachment"].create(
            {
                "name": upload.filename or "file",
                "datas": base64.b64encode(raw).decode("ascii"),
                "res_model": "ecc.material",
                "res_id": material.id,
                "mimetype": upload.content_type or "application/octet-stream",
            }
        )
        material.write({"attachment_id": attachment.id, "name": attachment.name, "material_type": "file"})
        return attachment

    def _create_plan_materials(self, release, audience, goal, topics):
        Material = request.env["ecc.material"]
        normalized_topics = [t.strip("- •\t ") for t in (topics or "").splitlines() if t.strip()]
        if not normalized_topics:
            normalized_topics = ["Вводный пост", "Практический разбор", "Итоговый материал"]
        for index, topic in enumerate(normalized_topics, start=1):
            note = (
                f"Тема: {topic}\n"
                f"Аудитория: {audience or 'не указана'}\n"
                f"Цель: {goal or 'не указана'}\n\n"
                "Структура материала:\n"
                "1. Зацепка: какую проблему читателя цепляем.\n"
                "2. Основная мысль: что эксперт объясняет.\n"
                "3. Доказательство: пример, кейс или цифра.\n"
                "4. Призыв к действию: что сделать после прочтения.\n"
            )
            mat = Material.create(
                {
                    "release_id": release.id,
                    "name": f"{index}. {topic}",
                    "material_type": "note",
                    "note_text": note,
                    "status": "draft",
                    "channel": "Пост / статья",
                }
            )
            mat.action_create_version("Сгенерировано из контент-плана")
        return True

    def _metrics(self, release):
        materials = release.material_ids
        total = len(materials)
        versions = sum(len(m.version_ids) for m in materials)
        chunks = sum(len(m.chunk_ids) for m in materials)
        return {
            "total": total,
            "ideas": len(materials.filtered(lambda m: m.status == "idea")),
            "drafts": len(materials.filtered(lambda m: m.status == "draft")),
            "ready": len(materials.filtered(lambda m: m.status == "ready")),
            "published": len(materials.filtered(lambda m: m.status == "published")),
            "versions": versions,
            "chunks": chunks,
            "messages": len(release.chat_message_ids),
        }

    def _recommendations(self, release):
        metrics = self._metrics(release)
        recs = []
        if metrics["total"] == 0:
            recs.append("Создайте контент-план: 3–5 тем достаточно для первого цикла.")
        if metrics["drafts"] and not metrics["ready"]:
            recs.append("Выберите один черновик и доведите его до статуса «Готово».")
        if metrics["published"] == 0 and metrics["ready"]:
            recs.append("Есть готовые материалы: отметьте один как опубликованный для аналитики.")
        if metrics["versions"] < metrics["total"]:
            recs.append("Зафиксируйте версии у ключевых материалов перед правками.")
        if metrics["chunks"] == 0 and metrics["total"]:
            recs.append("Контекст для ассистента будет собран автоматически из материалов.")
        if not recs:
            recs.append("Выпуск выглядит хорошо: можно спрашивать ассистента и готовить публикацию.")
        return recs[:4]

    @http.route(["/ecc/app", "/ecc/app/<int:release_id>"], type="http", auth="user", methods=["GET", "POST"], csrf=False)
    def messenger(self, release_id=None, **post):
        if request.httprequest.method == "POST":
            return self._handle_post(release_id, post)
        release = self._get_release(release_id)
        return request.make_response(self._render_app(release), [("Content-Type", "text/html; charset=utf-8")])

    @http.route(
        "/ecc/app/<int:release_id>/material/<int:material_id>",
        type="http",
        auth="user",
        methods=["GET", "POST"],
        csrf=False,
    )
    def material_editor(self, release_id, material_id, **post):
        release = self._get_release(release_id)
        material = request.env["ecc.material"].browse(int(material_id))
        if not release.exists() or not material.exists() or material.release_id.id != release.id:
            return request.redirect("/ecc/app")
        if request.httprequest.method == "POST":
            return self._handle_material_post(release, material, post)
        return request.make_response(
            self._render_material_editor(release, material),
            [("Content-Type", "text/html; charset=utf-8")],
        )

    def _handle_material_post(self, release, material, post):
        action = post.get("action")
        if action == "save_material":
            name = (post.get("name") or material.name or "Материал").strip() or "Материал"
            vals = {
                "name": name,
                "link_url": (post.get("link_url") or "").strip(),
                "note_text": post.get("note_text") or "",
                "status": post.get("status") or material.status,
                "channel": (post.get("channel") or "").strip(),
                "publish_date": post.get("publish_date") or False,
            }
            material.write(vals)
            material.action_reindex_rag()
        elif action == "upload_file":
            upload = request.httprequest.files.get("file")
            if upload:
                self._create_attachment_for_material(material, upload)
                material.action_create_version("Загрузка файла")
                material.action_reindex_rag()
        elif action == "save_version":
            material.action_create_version((post.get("label") or "Ручная версия").strip())
        elif action == "restore_version":
            version = request.env["ecc.content.version"].browse(int(post.get("version_id") or 0))
            if version.exists() and version.material_id.id == material.id:
                version.action_restore()
        elif action == "reindex_material":
            material.action_reindex_rag()
        return request.redirect(f"/ecc/app/{release.id}/material/{material.id}")

    def _handle_post(self, release_id, post):
        action = post.get("action")
        Release = request.env["ecc.release"]
        Material = request.env["ecc.material"]
        Chat = request.env["ecc.chat.message"]
        Trace = request.env["ecc.agent.trace"]

        release = self._get_release(release_id)
        if action == "create_release":
            name = (post.get("name") or "").strip()
            if name:
                release = Release.create({"name": name})
            return self._redirect(release)

        if action == "create_plan":
            name = (post.get("plan_name") or "Контент-план").strip()
            audience = (post.get("audience") or "").strip()
            goal = (post.get("goal") or "").strip()
            topics = post.get("topics") or ""
            release = Release.create({"name": name})
            self._create_plan_materials(release, audience, goal, topics)
            Chat.create(
                {
                    "release_id": release.id,
                    "role": "assistant",
                    "content": "Контент-план создан. Я подготовил черновики тем, структуру материалов и RAG-контекст.",
                }
            )
            return self._redirect(release)

        if not release or not release.exists():
            return self._redirect(False)

        if action == "send_message":
            prompt = (post.get("prompt") or "").strip()
            if prompt:
                Chat.create({"release_id": release.id, "role": "user", "content": prompt})
                trace = Trace.create({"release_id": release.id, "query": prompt})
                answer = trace.run_pipeline(prompt) or "Нет ответа."
                Chat.create(
                    {
                        "release_id": release.id,
                        "role": "assistant",
                        "content": answer,
                        "trace_id": trace.id,
                    }
                )
        elif action == "add_note":
            text = (post.get("note_text") or "").strip()
            if text:
                mat = Material.create({"release_id": release.id, "material_type": "note", "note_text": text})
                mat.action_create_version("Первичная версия")
                mat.action_reindex_rag()
        elif action == "add_link":
            url = (post.get("link_url") or "").strip()
            if url:
                mat = Material.create({"release_id": release.id, "material_type": "link", "link_url": url})
                mat.action_create_version("Первичная версия")
                mat.action_reindex_rag()
        elif action == "add_file":
            upload = request.httprequest.files.get("file")
            if upload:
                mat = Material.create({"release_id": release.id, "material_type": "file", "name": upload.filename or "Файл"})
                self._create_attachment_for_material(mat, upload)
                mat.action_create_version("Первичная версия")
                mat.action_reindex_rag()
        elif action == "set_status":
            material = Material.browse(int(post.get("material_id") or 0))
            status = post.get("status")
            if material.exists() and material.release_id.id == release.id and status in ["idea", "draft", "ready", "published"]:
                material.write({"status": status})
        elif action == "version_material":
            material = Material.browse(int(post.get("material_id") or 0))
            if material.exists() and material.release_id.id == release.id:
                material.action_create_version("Ручная версия")
        elif action == "reindex_material":
            material = Material.browse(int(post.get("material_id") or 0))
            if material.exists() and material.release_id.id == release.id:
                material.action_reindex_rag()
        elif action == "reindex_all":
            release.material_ids.action_reindex_rag()

        return self._redirect(release)

    def _render_app(self, release):
        releases = request.env["ecc.release"].search([], order="id desc")
        active_id = release.id if release and release.exists() else 0
        release_cards = []
        for rel in releases:
            active = " active" if rel.id == active_id else ""
            release_cards.append(
                f"""
                <a class="server{active}" href="/ecc/app/{rel.id}">
                    <div class="server-title">{escape(rel.name)}</div>
                    <div class="server-sub">{len(rel.material_ids)} материалов</div>
                </a>
                """
            )

        chat_html = ""
        materials_html = ""
        chunks_html = ""
        analytics_html = ""
        recommendations_html = ""
        title = "Создайте выпуск"
        if release and release.exists():
            title = escape(release.name)
            metrics = self._metrics(release)
            analytics_html = f"""
                <div class="metric"><b>{metrics['total']}</b><span>материалов</span></div>
                <div class="metric"><b>{metrics['drafts']}</b><span>черновиков</span></div>
                <div class="metric"><b>{metrics['ready']}</b><span>готово</span></div>
                <div class="metric"><b>{metrics['published']}</b><span>опубликовано</span></div>
                <div class="metric"><b>{metrics['versions']}</b><span>версий</span></div>
                <div class="metric"><b>{metrics['messages']}</b><span>сообщений</span></div>
            """
            recommendations_html = "".join(
                f'<div class="recommendation">{escape(rec)}</div>' for rec in self._recommendations(release)
            )
            for msg in release.chat_message_ids:
                mine = msg.role == "user"
                cls = "mine" if mine else "bot"
                author = "Вы" if mine else "Ассистент"
                chat_html += (
                    f'<div class="msg-row {cls}">'
                    f'<div class="bubble"><div class="meta">{author}</div>{escape(msg.content)}</div>'
                    f"</div>"
                )
            if not chat_html:
                chat_html = '<div class="empty">Пока пусто. Напишите первый запрос ассистенту.</div>'

            for mat in release.material_ids:
                body = mat.note_text or mat.link_url or (mat.attachment_id.name if mat.attachment_id else "")
                preview = ""
                if mat.attachment_id and (mat.attachment_id.mimetype or "").startswith("image/"):
                    preview = f'<img class="material-thumb" src="/web/content/{mat.attachment_id.id}?download=false" alt="preview"/>'
                status_labels = {
                    "idea": "Идея",
                    "draft": "Черновик",
                    "ready": "Готово",
                    "published": "Опубликовано",
                }
                materials_html += f"""
                    <div class="material">
                        {preview}
                        <div class="material-type">{escape(mat.material_type)} · {escape(status_labels.get(mat.status, mat.status or ''))} · {len(mat.version_ids)} версий</div>
                        <div class="material-title">{escape(mat.name)}</div>
                        <div class="material-body">{escape(body[:180])}</div>
                        <div class="material-body">{escape(mat.channel or '')} {escape(str(mat.publish_date or ''))}</div>
                        <form method="post" class="material-actions">
                            <input type="hidden" name="material_id" value="{mat.id}"/>
                            <a class="small-link" href="/ecc/app/{release.id}/material/{mat.id}">Открыть</a>
                            <button name="action" value="version_material">Версия</button>
                        </form>
                        <form method="post" class="status-actions">
                            <input type="hidden" name="material_id" value="{mat.id}"/>
                            <input type="hidden" name="action" value="set_status"/>
                            <button name="status" value="ready">Готово</button>
                            <button name="status" value="published">Опубликовано</button>
                        </form>
                    </div>
                """
            if not materials_html:
                materials_html = '<div class="empty side-empty">Материалов пока нет.</div>'

            for ch in request.env["ecc.rag.chunk"].search([("release_id", "=", release.id)], limit=8, order="id desc"):
                chunks_html += f'<div class="chunk">{escape(ch.chunk_text[:240])}</div>'
            if not chunks_html:
                chunks_html = '<div class="empty side-empty">RAG-чанки появятся после индексации.</div>'

        return f"""
<!doctype html>
<html lang="ru">
<head>
    <meta charset="utf-8"/>
    <meta name="viewport" content="width=device-width, initial-scale=1"/>
    <title>Expert CoPilot</title>
    <style>
        * {{ box-sizing: border-box; }}
        body {{ margin: 0; font-family: Inter, Arial, sans-serif; background: #0f1117; color: #e5e7eb; }}
        .app {{ display: grid; grid-template-columns: 270px minmax(420px, 1fr) 360px; height: 100vh; }}
        .sidebar {{ background: #111827; border-right: 1px solid #263244; padding: 18px 14px; overflow-y: auto; }}
        .brand {{ font-size: 20px; font-weight: 800; margin-bottom: 18px; letter-spacing: -0.02em; }}
        .new-release {{ display: flex; gap: 8px; margin-bottom: 18px; }}
        input, textarea {{ width: 100%; border: 1px solid #334155; background: #0b1220; color: #e5e7eb; border-radius: 12px; padding: 10px 12px; outline: none; }}
        textarea {{ resize: vertical; min-height: 82px; }}
        button {{ border: 0; border-radius: 12px; padding: 10px 14px; background: #5865f2; color: white; font-weight: 700; cursor: pointer; }}
        button:hover {{ background: #4752c4; }}
        .server {{ display: block; text-decoration: none; color: inherit; padding: 12px; border-radius: 14px; margin-bottom: 8px; background: transparent; }}
        .server:hover, .server.active {{ background: #1f2937; }}
        .server-title {{ font-weight: 700; }}
        .server-sub {{ color: #94a3b8; font-size: 12px; margin-top: 3px; }}
        .chat {{ display: grid; grid-template-rows: auto 1fr auto; background: #151923; }}
        .chat-head {{ padding: 18px 22px; border-bottom: 1px solid #263244; display: flex; justify-content: space-between; align-items: center; }}
        .chat-title {{ font-size: 22px; font-weight: 800; }}
        .chat-sub {{ color: #94a3b8; font-size: 13px; margin-top: 3px; }}
        .messages {{ padding: 22px; overflow-y: auto; background:
            radial-gradient(circle at top left, rgba(88,101,242,0.13), transparent 28%),
            #151923;
        }}
        .msg-row {{ display: flex; margin-bottom: 14px; }}
        .msg-row.mine {{ justify-content: flex-end; }}
        .msg-row.bot {{ justify-content: flex-start; }}
        .bubble {{ max-width: 78%; padding: 12px 14px; border-radius: 18px; white-space: pre-wrap; line-height: 1.42; box-shadow: 0 8px 24px rgba(0,0,0,.22); }}
        .mine .bubble {{ background: #22c55e; color: #052e16; border-bottom-right-radius: 5px; }}
        .bot .bubble {{ background: #232b3a; color: #e5e7eb; border-bottom-left-radius: 5px; }}
        .meta {{ font-size: 11px; opacity: .72; font-weight: 800; margin-bottom: 5px; }}
        .composer {{ padding: 16px 22px; border-top: 1px solid #263244; background: #111827; }}
        .composer form {{ display: flex; gap: 10px; align-items: flex-end; }}
        .right {{ background: #0f172a; border-left: 1px solid #263244; overflow-y: auto; padding: 18px; }}
        .panel {{ background: #111827; border: 1px solid #263244; border-radius: 18px; padding: 14px; margin-bottom: 16px; }}
        .panel h3 {{ margin: 0 0 12px; font-size: 15px; }}
        .material {{ border: 1px solid #263244; background: #172033; border-radius: 14px; padding: 12px; margin-bottom: 10px; }}
        .material-thumb {{ width: 100%; max-height: 150px; object-fit: cover; border-radius: 12px; margin-bottom: 10px; border: 1px solid #263244; }}
        .material-type {{ color: #94a3b8; font-size: 11px; text-transform: uppercase; }}
        .material-title {{ font-weight: 800; margin-top: 4px; }}
        .material-body {{ color: #cbd5e1; font-size: 13px; margin-top: 6px; white-space: pre-wrap; }}
        .material-actions {{ display: flex; gap: 8px; margin-top: 10px; }}
        .status-actions {{ display: flex; gap: 8px; margin-top: 8px; }}
        .status-actions button {{ background: #1f2937; color: #cbd5e1; padding: 7px 10px; font-size: 12px; }}
        .material-actions button, .small-btn {{ padding: 7px 10px; font-size: 12px; border-radius: 10px; background: #334155; }}
        .small-link {{ padding: 7px 10px; font-size: 12px; border-radius: 10px; background: #334155; color: white; text-decoration: none; font-weight: 700; }}
        .chunk {{ background: #0b1220; border: 1px solid #263244; color: #cbd5e1; padding: 10px; border-radius: 12px; font-size: 13px; margin-bottom: 8px; }}
        .muted {{ color: #94a3b8; font-size: 13px; }}
        .analytics {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 8px; }}
        .metric {{ background: #0b1220; border: 1px solid #263244; border-radius: 14px; padding: 10px; }}
        .metric b {{ display: block; font-size: 22px; }}
        .metric span {{ color: #94a3b8; font-size: 12px; }}
        .recommendation {{ background: #172033; border: 1px solid #334155; border-radius: 14px; padding: 10px; margin-bottom: 8px; color: #dbeafe; font-size: 13px; }}
        .empty {{ color: #94a3b8; text-align: center; padding: 42px 12px; }}
        .side-empty {{ padding: 10px 0; text-align: left; }}
        .back {{ color: #94a3b8; text-decoration: none; font-size: 13px; }}
        @media (max-width: 1100px) {{ .app {{ grid-template-columns: 220px 1fr; }} .right {{ display: none; }} }}
    </style>
</head>
<body>
    <div class="app">
        <aside class="sidebar">
            <div class="brand">Expert CoPilot</div>
            <form method="post" class="new-release">
                <input name="name" placeholder="Новый выпуск"/>
                <button name="action" value="create_release">+</button>
            </form>
            {''.join(release_cards) or '<div class="empty side-empty">Выпусков нет.</div>'}
        </aside>

        <main class="chat">
            <header class="chat-head">
                <div>
                    <div class="chat-title">{title}</div>
                    <div class="chat-sub">Чат + RAG + версии контента</div>
                </div>
                <a class="back" href="/web">Odoo admin</a>
            </header>
            <section class="messages">{chat_html}</section>
            <footer class="composer">
                <form method="post">
                    <textarea name="prompt" placeholder="Напиши запрос ассистенту..."></textarea>
                    <button name="action" value="send_message">Отправить</button>
                </form>
            </footer>
        </main>

        <aside class="right">
            <div class="panel">
                <h3>Создать контент-план за 3 минуты</h3>
                <form method="post">
                    <input name="plan_name" placeholder="Название кампании"/>
                    <input name="audience" placeholder="Для кого контент?" style="margin-top:8px"/>
                    <input name="goal" placeholder="Цель: заявки, охват, доверие..." style="margin-top:8px"/>
                    <textarea name="topics" placeholder="Темы, каждая с новой строки" style="margin-top:8px"></textarea>
                    <button name="action" value="create_plan" style="margin-top:8px;width:100%">Собрать план</button>
                </form>
            </div>
            <div class="panel">
                <h3>Аналитика активности</h3>
                <div class="analytics">{analytics_html or '<div class="muted">Создайте выпуск, чтобы увидеть аналитику.</div>'}</div>
            </div>
            <div class="panel">
                <h3>Авто-рекомендации</h3>
                {recommendations_html or '<div class="empty side-empty">Рекомендации появятся после создания выпуска.</div>'}
            </div>
            <div class="panel">
                <h3>Добавить материал</h3>
                <form method="post">
                    <textarea name="note_text" placeholder="Заметка, тезисы, идеи..."></textarea>
                    <button name="action" value="add_note" style="margin-top:8px;width:100%">Добавить заметку</button>
                </form>
                <form method="post" style="margin-top:10px">
                    <input name="link_url" placeholder="https://..."/>
                    <button name="action" value="add_link" style="margin-top:8px;width:100%">Добавить ссылку</button>
                </form>
                <form method="post" enctype="multipart/form-data" style="margin-top:10px">
                    <input type="file" name="file" accept="image/*,.pdf,.doc,.docx,.txt"/>
                    <button name="action" value="add_file" style="margin-top:8px;width:100%">Загрузить файл/картинку</button>
                </form>
            </div>
            <div class="panel">
                <h3>Материалы</h3>
                {materials_html}
            </div>
            <div class="panel">
                <h3>RAG-контекст</h3>
                <div class="muted" style="margin-bottom:10px">Обновляется автоматически после правок.</div>
                {chunks_html}
            </div>
        </aside>
    </div>
</body>
</html>
"""

    def _render_material_editor(self, release, material):
        body = material.note_text or material.link_url or (material.attachment_id.name if material.attachment_id else "")
        preview = ""
        download = ""
        if material.attachment_id:
            url = f"/web/content/{material.attachment_id.id}?download=false"
            if (material.attachment_id.mimetype or "").startswith("image/"):
                preview = f'<img class="hero-image" src="{url}" alt="image preview"/>'
            else:
                preview = f'<div class="file-card">Файл: {escape(material.attachment_id.name)}</div>'
            download = f'<a class="ghost" href="/web/content/{material.attachment_id.id}?download=true">Скачать файл</a>'

        versions_html = ""
        for version in material.version_ids:
            snap = version.snapshot_dict()
            file_label = ""
            if snap.get("attachment_id"):
                file_label = f" · attachment #{snap.get('attachment_id')}"
            versions_html += f"""
                <div class="version">
                    <div>
                        <div class="version-title">{escape(version.label or "Версия")}{file_label}</div>
                        <div class="muted">{version.create_date or ""}</div>
                    </div>
                    <form method="post">
                        <input type="hidden" name="version_id" value="{version.id}"/>
                        <button name="action" value="restore_version">Восстановить</button>
                    </form>
                </div>
            """
        if not versions_html:
            versions_html = '<div class="muted">Версий пока нет.</div>'

        chunks_html = ""
        for chunk in material.chunk_ids:
            chunks_html += f'<div class="chunk">{escape(chunk.chunk_text[:260])}</div>'
        if not chunks_html:
            chunks_html = '<div class="muted">RAG-чанков пока нет.</div>'
        status_options = ""
        for value, label in [("idea", "Идея"), ("draft", "Черновик"), ("ready", "Готово"), ("published", "Опубликовано")]:
            selected = " selected" if material.status == value else ""
            status_options += f'<option value="{value}"{selected}>{label}</option>'

        return f"""
<!doctype html>
<html lang="ru">
<head>
    <meta charset="utf-8"/>
    <meta name="viewport" content="width=device-width, initial-scale=1"/>
    <title>{escape(material.name)}</title>
    <style>
        * {{ box-sizing: border-box; }}
        body {{ margin: 0; font-family: Inter, Arial, sans-serif; background: #0f1117; color: #e5e7eb; }}
        .layout {{ display: grid; grid-template-columns: 280px 1fr 360px; min-height: 100vh; }}
        .left {{ background: #111827; border-right: 1px solid #263244; padding: 18px; }}
        .main {{ padding: 24px; background: #151923; overflow-y: auto; }}
        .right {{ background: #0f172a; border-left: 1px solid #263244; padding: 18px; overflow-y: auto; }}
        a {{ color: #93c5fd; text-decoration: none; }}
        .brand {{ font-size: 20px; font-weight: 900; margin-bottom: 18px; }}
        .crumb {{ color: #94a3b8; font-size: 13px; margin-bottom: 14px; }}
        .title {{ font-size: 28px; font-weight: 900; margin-bottom: 6px; }}
        .muted {{ color: #94a3b8; font-size: 13px; }}
        .card {{ background: #111827; border: 1px solid #263244; border-radius: 18px; padding: 16px; margin-bottom: 16px; }}
        input, textarea {{ width: 100%; border: 1px solid #334155; background: #0b1220; color: #e5e7eb; border-radius: 12px; padding: 11px 12px; outline: none; }}
        select {{ width: 100%; border: 1px solid #334155; background: #0b1220; color: #e5e7eb; border-radius: 12px; padding: 11px 12px; outline: none; }}
        textarea {{ min-height: 220px; resize: vertical; line-height: 1.45; }}
        label {{ display: block; color: #94a3b8; font-size: 12px; margin: 12px 0 6px; text-transform: uppercase; letter-spacing: .04em; }}
        button, .ghost {{ display: inline-block; border: 0; border-radius: 12px; padding: 10px 14px; background: #5865f2; color: white; font-weight: 800; cursor: pointer; }}
        button:hover {{ background: #4752c4; }}
        .ghost {{ background: #334155; }}
        .actions {{ display: flex; flex-wrap: wrap; gap: 10px; margin-top: 14px; }}
        .hero-image {{ width: 100%; max-height: 420px; object-fit: contain; border-radius: 18px; background: #0b1220; border: 1px solid #263244; margin-bottom: 16px; }}
        .file-card {{ padding: 18px; border: 1px dashed #475569; border-radius: 16px; background: #0b1220; margin-bottom: 16px; color: #cbd5e1; }}
        .version {{ display: flex; gap: 10px; align-items: center; justify-content: space-between; padding: 12px; border: 1px solid #263244; border-radius: 14px; background: #172033; margin-bottom: 10px; }}
        .version-title {{ font-weight: 800; }}
        .chunk {{ background: #0b1220; border: 1px solid #263244; color: #cbd5e1; padding: 10px; border-radius: 12px; font-size: 13px; margin-bottom: 8px; white-space: pre-wrap; }}
        .type-pill {{ display: inline-block; padding: 5px 9px; background: #1f2937; border: 1px solid #334155; border-radius: 999px; color: #cbd5e1; font-size: 12px; margin-bottom: 12px; }}
        @media (max-width: 1100px) {{ .layout {{ grid-template-columns: 1fr; }} .left, .right {{ display: none; }} }}
    </style>
</head>
<body>
    <div class="layout">
        <aside class="left">
            <div class="brand">Expert CoPilot</div>
            <div class="crumb">Выпуск</div>
            <a href="/ecc/app/{release.id}">{escape(release.name)}</a>
            <div style="height:18px"></div>
            <a class="ghost" href="/ecc/app/{release.id}">Назад в чат</a>
        </aside>

        <main class="main">
            <div class="type-pill">{escape(material.material_type)} · {len(material.version_ids)} версий · {len(material.chunk_ids)} RAG</div>
            <div class="title">{escape(material.name)}</div>
            <div class="muted">Отдельное окно материала: редактирование, файлы, картинки, версии, RAG.</div>

            <div class="card" style="margin-top:18px">
                {preview}
                <form method="post" enctype="multipart/form-data">
                    <label>Название</label>
                    <input name="name" value="{escape(material.name or '')}"/>
                    <label>Ссылка</label>
                    <input name="link_url" value="{escape(material.link_url or '')}" placeholder="https://..."/>
                    <label>Статус</label>
                    <select name="status">{status_options}</select>
                    <label>Канал публикации</label>
                    <input name="channel" value="{escape(material.channel or '')}" placeholder="Telegram, VK, статья, рассылка..."/>
                    <label>Дата публикации</label>
                    <input type="date" name="publish_date" value="{material.publish_date or ''}"/>
                    <label>Текст / описание</label>
                    <textarea name="note_text" placeholder="Текст материала, описание картинки или заметки...">{escape(material.note_text or '')}</textarea>
                    <div class="actions">
                        <button name="action" value="save_material">Сохранить</button>
                        <button name="action" value="save_version">Зафиксировать версию</button>
                        {download}
                    </div>
                </form>
            </div>

            <div class="card">
                <h3>Загрузить картинку или файл</h3>
                <form method="post" enctype="multipart/form-data">
                    <input type="file" name="file" accept="image/*,.pdf,.doc,.docx,.txt"/>
                    <div class="actions">
                        <button name="action" value="upload_file">Загрузить как новую версию</button>
                    </div>
                </form>
                <div class="muted">Каждая загрузка создаёт новый attachment и фиксирует версию материала.</div>
            </div>
        </main>

        <aside class="right">
            <div class="card">
                <h3>Версии</h3>
                {versions_html}
            </div>
            <div class="card">
                <h3>RAG-чанки</h3>
                {chunks_html}
            </div>
        </aside>
    </div>
</body>
</html>
"""
