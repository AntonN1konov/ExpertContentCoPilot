# -*- coding: utf-8 -*-
"""Обёртка над VK API (stdlib, без requests): wall.post, загрузка фото на стену группы."""

import json
import random
import urllib.error
import urllib.parse
import urllib.request

VK_API_VERSION = "5.199"
VK_API_BASE = "https://api.vk.ru/method/"


def vk_call(access_token, method_name, params, timeout=120):
    """Вызов method_name с доп. параметрами (access_token и v добавятся здесь)."""
    merged = dict(params or {})
    merged["access_token"] = access_token
    merged["v"] = VK_API_VERSION
    out = []
    for k, v in merged.items():
        if v is None:
            continue
        if isinstance(v, bool):
            v = int(v)
        out.append((k, str(v)))
    merged_params_bytes = urllib.parse.urlencode(out, doseq=True).encode("utf-8")
    req = urllib.request.Request(VK_API_BASE + method_name, data=merged_params_bytes, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        body_exc = e.read().decode("utf-8", errors="replace")
        raise ValueError(f"HTTP {e.code}: {body_exc}") from e
    except urllib.error.URLError as e:
        raise ValueError(f"Сеть: {e.reason}") from e
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as e:
        raise ValueError(f"Некорректный ответ ВК ({method_name}): {raw[:200]}") from e
    if "error" in payload:
        err = payload["error"]
        code = err.get("error_code", "?")
        msg = err.get("error_msg", str(err))
        raise ValueError(f"VK API {method_name} ({code}): {msg}")
    return payload.get("response")


def _multipart_photo_body(file_bytes, filename, field_name="photo"):
    boundary = "----ECCWallBoundary%x" % random.randrange(1 << 62)
    disp = f'Content-Disposition: form-data; name="{field_name}"; filename="{filename}"'.encode()
    prelude = (
        b"--" + boundary.encode() + b"\r\n"
        + disp
        + b"\r\n"
        + b"Content-Type: application/octet-stream\r\n\r\n"
    )
    ending = b"\r\n--" + boundary.encode() + b"--\r\n"
    return boundary, prelude + file_bytes + ending


def vk_upload_photo_to_wall_server(upload_url, file_bytes, filename="photo.jpg", timeout=180):
    """POST multipart на upload_url после photos.getWallUploadServer."""
    boundary, body = _multipart_photo_body(file_bytes, filename)
    headers = {"Content-Type": f"multipart/form-data; boundary={boundary}"}
    req = urllib.request.Request(upload_url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        body_exc = e.read().decode("utf-8", errors="replace")
        raise ValueError(f"Загрузка фото: HTTP {e.code}: {body_exc}") from e
    except urllib.error.URLError as e:
        raise ValueError(f"Загрузка фото: {e.reason}") from e
    try:
        return json.loads(raw)
    except json.JSONDecodeError as e:
        raise ValueError(f"Ответ сервера загрузки не JSON: {raw[:240]}") from e


def vk_wall_photo_attachment_string(access_token, group_numeric_id, image_bytes, filename="photo.jpg", timeout=240):
    """Загрузка байтов изображения; возвращает строку вида photo{owner_id}_{id} для wall.post."""
    if not image_bytes:
        raise ValueError("Пустые данные изображения")
    gid = int(group_numeric_id)
    resp_srv = vk_call(access_token, "photos.getWallUploadServer", {"group_id": gid}, timeout=timeout)
    upload_url = (resp_srv or {}).get("upload_url")
    if not upload_url:
        raise ValueError("VK не вернул upload_url (getWallUploadServer)")
    upl = vk_upload_photo_to_wall_server(upload_url, image_bytes, filename=filename, timeout=timeout)
    if upl.get("error"):
        raise ValueError(f"Сервер загрузки вернул ошибку: {upl}")
    server = upl.get("server")
    hs = upl.get("hash")
    photo_raw = upl.get("photo")
    if server is None or hs is None or photo_raw is None:
        raise ValueError(f"Неполный ответ загрузки: {upl!r}")
    if isinstance(photo_raw, (dict, list)):
        photo_raw = json.dumps(photo_raw, ensure_ascii=False)
    elif not isinstance(photo_raw, str):
        photo_raw = str(photo_raw)
    sv = vk_call(
        access_token,
        "photos.saveWallPhoto",
        {"group_id": gid, "server": server, "photo": photo_raw, "hash": hs},
        timeout=timeout,
    )
    if isinstance(sv, list) and sv:
        p0 = sv[0]
    elif isinstance(sv, dict):
        p0 = sv
    else:
        raise ValueError(f"saveWallPhoto: неожиданный ответ: {sv!r}")
    oid = p0.get("owner_id")
    pid = p0.get("id")
    if oid is None or pid is None:
        raise ValueError(f"saveWallPhoto: нет owner_id/id: {p0!r}")
    return f"photo{oid}_{pid}"


def vk_wall_post_from_group(access_token, group_numeric_id, message="", attachments=None, timeout=60):
    """Стена сообщества: from_group=1. Допускается пустое message при наличии attachments."""
    if not message and not attachments:
        raise ValueError("VK wall.post: нужен текст заметки/ссылка или файл-картинка как вложение")
    owner_id = -abs(int(group_numeric_id))
    params_list = [
        ("access_token", access_token),
        ("v", VK_API_VERSION),
        ("owner_id", str(owner_id)),
        ("from_group", "1"),
    ]
    if message:
        params_list.append(("message", message))
    if attachments:
        params_list.append(("attachments", attachments))
    data = urllib.parse.urlencode(params_list).encode("utf-8")
    req = urllib.request.Request("https://api.vk.ru/method/wall.post", data=data, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        body_exc = e.read().decode("utf-8", errors="replace")
        raise ValueError(f"HTTP {e.code}: {body_exc}") from e
    except urllib.error.URLError as e:
        raise ValueError(f"Сеть: {e.reason}") from e
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as e:
        raise ValueError(f"Некорректный ответ ВК: {raw[:200]}") from e
    if "error" in payload:
        err = payload["error"]
        code = err.get("error_code", "?")
        msg = err.get("error_msg", str(err))
        raise ValueError(f"VK API wall.post ({code}): {msg}")
    response = payload.get("response") or {}
    post_id = response.get("post_id")
    if post_id is None:
        raise ValueError(f"В ответе нет post_id: {raw[:300]}")
    return int(post_id)
