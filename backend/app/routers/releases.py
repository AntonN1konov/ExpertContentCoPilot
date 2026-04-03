from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user
from app.models import Release, User
from app.schemas import ReleaseCreate, ReleaseOut, ReleaseUpdate

router = APIRouter(prefix="/releases", tags=["releases"])


@router.get("", response_model=list[ReleaseOut])
def list_releases(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.query(Release).filter(Release.owner_id == user.id).order_by(Release.updated_at.desc()).all()
    return rows


@router.post("", response_model=ReleaseOut)
def create_release(body: ReleaseCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    r = Release(title=body.title.strip(), owner_id=user.id)
    db.add(r)
    db.commit()
    db.refresh(r)
    return r


@router.get("/{release_id}", response_model=ReleaseOut)
def get_release(release_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    r = db.get(Release, release_id)
    if not r or r.owner_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Release not found")
    return r


@router.patch("/{release_id}", response_model=ReleaseOut)
def update_release(
    release_id: str,
    body: ReleaseUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    r = db.get(Release, release_id)
    if not r or r.owner_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Release not found")
    r.title = body.title.strip()
    db.commit()
    db.refresh(r)
    return r


@router.delete("/{release_id}")
def delete_release(release_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    r = db.get(Release, release_id)
    if not r or r.owner_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Release not found")
    db.delete(r)
    db.commit()
    return {"ok": True}
