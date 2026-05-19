# -*- coding: utf-8 -*-

from odoo import http
from odoo.http import request


class EccRagController(http.Controller):
    @http.route("/ecc/rag/search", type="json", auth="user")
    def rag_search(self, release_id, query, limit=8):
        """JSON API: лексический поиск по контексту кампании."""
        rel = request.env["ecc.release"].browse(int(release_id))
        if not rel.exists():
            return {"ok": False, "error": "release_not_found"}
        if rel.user_id.id != request.env.user.id and not request.env.user.has_group("base.group_system"):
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
