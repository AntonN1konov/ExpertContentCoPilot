# -*- coding: utf-8 -*-
{
    "name": "Expert Content CoPilot",
    "summary": "Выпуски, материалы, версии контента, RAG и трассировка агента",
    "version": "17.0.1.0.0",
    "category": "Productivity",
    "author": "ExpertContentCoPilot",
    "license": "LGPL-3",
    "depends": ["base", "mail", "web"],
    "data": [
        "security/expert_content_copilot_security.xml",
        "data/bootstrap_users.xml",
        "security/ir.model.access.csv",
        "views/release_views.xml",
        "views/material_views.xml",
        "views/version_views.xml",
        "views/rag_views.xml",
        "views/agent_views.xml",
        "views/menus.xml",
    ],
    "installable": True,
    "application": True,
}
