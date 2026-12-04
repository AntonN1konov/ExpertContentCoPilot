# -*- coding: utf-8 -*-
"""Клиент языковой модели (YandexGPT или Gemini) без внешних зависимостей.

Оба провайдера вызываются через OpenAI-совместимый метод Chat Completions:
  * YandexGPT (Yandex AI Studio): https://ai.api.cloud.yandex.net/v1/chat/completions,
    заголовки «Authorization: Api-Key <ключ>» и «OpenAI-Project: <folder_id>»,
    модель в виде gpt://<folder_id>/<имя модели>;
  * Gemini (Google AI Studio): https://generativelanguage.googleapis.com/v1beta/openai/chat/completions,
    заголовок «Authorization: Bearer <ключ>».

Настройки читаются из переменных окружения (файл .env в docker-compose),
а если переменной нет — из системных параметров Odoo (ir.config_parameter «ecc.<имя в нижнем регистре>»),
что удобно при запуске без Docker.
"""

import json
import logging
import os
import urllib.error
import urllib.request

_logger = logging.getLogger(__name__)

DEFAULTS = {
    "LLM_PROVIDER": "yandex",
    "YANDEX_MODEL": "yandexgpt-5.1",
    "YANDEX_BASE_URL": "https://ai.api.cloud.yandex.net/v1",
    "GEMINI_MODEL": "gemini-3.5-flash-lite",
    "GEMINI_BASE_URL": "https://generativelanguage.googleapis.com/v1beta/openai",
    "LLM_TEMPERATURE": "0.6",
    "LLM_MAX_TOKENS": "2000",
    "LLM_TIMEOUT": "90",
}

PROVIDER_TITLES = {"yandex": "YandexGPT", "gemini": "Gemini"}


class LlmNotConfigured(Exception):
    """Ключ не задан — работаем в демо-режиме."""


class LlmError(Exception):
    """Ошибка обращения к модели (сеть, ключ, квота и т. п.)."""


def _setting(env, name):
    value = (os.environ.get(name) or "").strip()
    if not value and env is not None:
        value = (env["ir.config_parameter"].sudo().get_param("ecc." + name.lower()) or "").strip()
    return value or DEFAULTS.get(name, "")


def _num(value, cast, default):
    try:
        return cast(value)
    except (TypeError, ValueError):
        return default


def get_settings(env=None):
    """Собирает настройки провайдера. Ключи в результат не логируются."""
    provider = (_setting(env, "LLM_PROVIDER") or "yandex").lower()
    if provider not in PROVIDER_TITLES:
        provider = "yandex"
    cfg = {
        "provider": provider,
        "title": PROVIDER_TITLES[provider],
        "temperature": _num(_setting(env, "LLM_TEMPERATURE"), float, 0.6),
        "max_tokens": _num(_setting(env, "LLM_MAX_TOKENS"), int, 2000),
        "timeout": _num(_setting(env, "LLM_TIMEOUT"), int, 90),
    }
    if provider == "yandex":
        folder = _setting(env, "YANDEX_FOLDER_ID")
        model = _setting(env, "YANDEX_MODEL")
        if model and not model.startswith("gpt://") and folder:
            model = f"gpt://{folder}/{model}"
        cfg.update(
            api_key=_setting(env, "YANDEX_API_KEY"),
            folder_id=folder,
            model=model,
            base_url=_setting(env, "YANDEX_BASE_URL").rstrip("/"),
        )
        cfg["missing"] = [n for n, v in (("YANDEX_API_KEY", cfg["api_key"]), ("YANDEX_FOLDER_ID", folder)) if not v]
    else:
        cfg.update(
            api_key=_setting(env, "GEMINI_API_KEY"),
            folder_id="",
            model=_setting(env, "GEMINI_MODEL"),
            base_url=_setting(env, "GEMINI_BASE_URL").rstrip("/"),
        )
        cfg["missing"] = [] if cfg["api_key"] else ["GEMINI_API_KEY"]
    cfg["configured"] = not cfg["missing"]
    return cfg


def status_text(env=None):
    cfg = get_settings(env)
    if cfg["configured"]:
        return f"ИИ подключён: {cfg['title']} ({cfg['model'].split('/', 3)[-1]})"
    return (
        f"Демо-режим ИИ: не заданы {', '.join(cfg['missing'])} в файле .env — "
        "ответы собираются по шаблону из материалов хранилища."
    )


def chat(env, messages, temperature=None, max_tokens=None):
    """messages: [{"role": "system"|"user"|"assistant", "content": str}]. Возвращает текст ответа."""
    cfg = get_settings(env)
    if not cfg["configured"]:
        raise LlmNotConfigured(", ".join(cfg["missing"]))

    body = {
        "model": cfg["model"],
        "messages": messages,
        "temperature": cfg["temperature"] if temperature is None else temperature,
        "max_tokens": max_tokens or cfg["max_tokens"],
    }
    headers = {"Content-Type": "application/json"}
    if cfg["provider"] == "yandex":
        headers["Authorization"] = f"Api-Key {cfg['api_key']}"
        headers["OpenAI-Project"] = cfg["folder_id"]
    else:
        headers["Authorization"] = f"Bearer {cfg['api_key']}"

    url = cfg["base_url"] + "/chat/completions"
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=cfg["timeout"]) as resp:
            raw = resp.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="replace")[:500]
        _logger.warning("ECC LLM %s HTTP %s: %s", cfg["provider"], e.code, detail)
        hint = ""
        if e.code in (401, 403) or (e.code == 400 and "api key" in detail.lower()):
            hint = " Проверьте ключ API (и folder ID для YandexGPT) в .env."
        elif e.code == 404:
            hint = " Проверьте имя модели в .env."
        elif e.code == 429:
            hint = " Превышена квота или частота запросов, попробуйте позже."
        raise LlmError(f"{cfg['title']} вернул HTTP {e.code}.{hint} Ответ: {detail}") from e
    except urllib.error.URLError as e:
        raise LlmError(f"Нет связи с {cfg['title']}: {e.reason}") from e
    except TimeoutError as e:
        raise LlmError(f"{cfg['title']} не ответил за {cfg['timeout']} с") from e

    try:
        payload = json.loads(raw)
        text = payload["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError) as e:
        raise LlmError(f"Неожиданный ответ {cfg['title']}: {raw[:300]}") from e
    if isinstance(text, list):  # на случай ответа частями
        text = "".join(p.get("text", "") for p in text if isinstance(p, dict))
    text = (text or "").strip()
    if not text:
        raise LlmError(f"{cfg['title']} вернул пустой ответ")
    return text
