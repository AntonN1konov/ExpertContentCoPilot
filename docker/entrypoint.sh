#!/bin/bash
# Ждём PostgreSQL, затем запускаем Odoo с автоматической установкой/обновлением модуля.
# При первом запуске создаётся база "ecc" с демо-данными, при следующих — модуль обновляется
# (подхватываются изменения кода и данных).
set -e
python3 /usr/local/bin/wait-for-psql.py --db_host db --db_port 5432 --db_user odoo --db_password odoo --timeout 60
exec odoo -c /etc/odoo/odoo.conf -d ecc -i expert_content_copilot -u expert_content_copilot --load-language=ru_RU "$@"
