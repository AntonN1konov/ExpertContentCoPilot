import os
import re
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.deps import get_current_user
from app.models import Material, MaterialType, Release, User
from app.schemas import MaterialCreateLink, MaterialCreateNote, MaterialOut

router = APIRouter(prefix="/releases", tags=["materials"])

UPLOAD_ROOT = Path(settings.upload_dir)


def _ensure_release_dir(release_id: str) -> Path:
    d = UPLOAD_ROOT / release_id
    d.mkdir(parents=True, exist_ok=True)
    return d


def _safe_filename(name: str) -> str:
    base = os.path.basename(name) or "file"
    base = re.sub(r"[^\w.\-]", "_", base)
    return base[:200] if len(base) > 200 else base


def _material_to_out(m: Material) -> MaterialOut:
    dl = None
    if m.type == MaterialType.FILE.value and m.id:
        dl = f"{base_url}/api/releases/{m.release_id}/materials/{m.id}/download"
    return MaterialOut(
        id=m.id,
        release_id=m.release_id,
        type=m.type,
        link_url=m.link_url,
        note_text=m.note_text,
        file_original_name=m.file_original_name,
        download_url=dl,
        created_at=m.created_at,
    )


def _get_owned_release(db: Session, release_id: str, user: User) -> Release:
    r = db.get(Release, release_id)
    if not r or r.owner_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Release not found")
    return r


@router.get("/{release_id}/materials", response_model=list[MaterialOut])
def list_materials(
    release_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _get_owned_release(db, release_id, user)
    rows = db.query(Material).filter(Material.release_id == release_id).order_by(Material.created_at.asc()).all()
    return [_material_to_out(m) for m in rows]


@router.post("/{release_id}/materials/link", response_model=MaterialOut)
def add_link(
    release_id: str,
    body: MaterialCreateLink,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _get_owned_release(db, release_id, user)
    if body.type != MaterialType.LINK:
        raise HTTPException(status_code=400, detail="Expected type link")
    m = Material(
        release_id=release_id,
        type=MaterialType.LINK.value,
        link_url=body.link_url.strip(),
    )
    db.add(m)
    db.commit()
    db.refresh(m)
    return _material_to_out(m)


@router.post("/{release_id}/materials/note", response_model=MaterialOut)
def add_note(
    release_id: str,
    body: MaterialCreateNote,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _get_owned_release(db, release_id, user)
    if body.type != MaterialType.NOTE:
        raise HTTPException(status_code=400, detail="Expected type note")
    m = Material(
        release_id=release_id,
        type=MaterialType.NOTE.value,
        note_text=body.note_text,
    )
    db.add(m)
    db.commit()
    db.refresh(m)
    return _material_to_out(m)


@router.post("/{release_id}/materials/file", response_model=MaterialOut)
async def add_file(
    release_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    file: UploadFile = File(...),
):
    _get_owned_release(db, release_id, user)
    if not file.filename:
        raise HTTPException(status_code=400, detail="File name required")
    uid = str(uuid.uuid4())
    safe = _safe_filename(file.filename)
    rel = f"{release_id}/{uid}_{safe}"
    full = UPLOAD_ROOT / rel
    _ensure_release_dir(release_id)
    content = await file.read()
    if len(content) > 25 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="File too large (max 25 MB)")
    full.write_bytes(content)
    m = Material(
        release_id=release_id,
        type=MaterialType.FILE.value,
        file_path=rel,
        file_original_name=file.filename,
    )
    db.add(m)
    db.commit()
    db.refresh(m)
    return _material_to_out(m)


@router.get("/{release_id}/materials/{material_id}/download")
def download_file(
    release_id: str,
    material_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _get_owned_release(db, release_id, user)
    m = db.get(Material, material_id)
    if not m or m.release_id != release_id or m.type != MaterialType.FILE.value or not m.file_path:
        raise HTTPException(status_code=404, detail="File not found")
    path = UPLOAD_ROOT / m.file_path
    if not path.is_file():
        raise HTTPException(status_code=404, detail="File missing on disk")
    return FileResponse(
        path,
        filename=m.file_original_name or path.name,
        media_type="application/octet-stream",
    )


@router.delete("/{release_id}/materials/{material_id}")
def delete_material(
    release_id: str,
    material_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _get_owned_release(db, release_id, user)
    m = db.get(Material, material_id)
    if not m or m.release_id != release_id:
        raise HTTPException(status_code=404, detail="Material not found")
    if m.type == MaterialType.FILE.value and m.file_path:
        p = UPLOAD_ROOT / m.file_path
        if p.is_file():
            p.unlink()
    db.delete(m)
    db.commit()
    return {"ok": True}
