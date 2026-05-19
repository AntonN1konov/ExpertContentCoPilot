# -*- coding: utf-8 -*-
{
    "name": "Expert Content CoPilot",
    "summary": "AI-ассистент для экспертного контента с планированием и публикацией во ВКонтакте",
    "version": "17.0.3.1.0",
    "category": "Productivity",
    "author": "ExpertContentCoPilot",
    "license": "LGPL-3",
    "depends": ["base", "mail", "web"],
    "data": [
        "security/expert_content_copilot_security.xml",
        "data/bootstrap_users.xml",
        "data/vk_config_data.xml",
        "data/cron_vk.xml",
        "security/ir.model.access.csv",
        "views/vk_config_views.xml",
        "views/release_views.xml",
        "views/material_views.xml",
        "views/resource_views.xml",
        "views/version_views.xml",
        "views/rag_views.xml",
        "views/agent_views.xml",
        "views/menus.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "expert_content_copilot/static/src/scss/ecc_forms.scss",
            "expert_content_copilot/static/src/scss/ecc_chat.scss",
        ],
    },
    "installable": True,
    "application": True,
}
