from datetime import datetime, timezone, timedelta
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import or_
from database import get_db
from auth import get_current_user
from models import User, Block
from config import settings

router = APIRouter(prefix="/presence", tags=["Presence"])

@router.post("/heartbeat")
def heartbeat(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    now = datetime.now(timezone.utc)
    user.last_heartbeat = now
    user.last_seen = now
    db.commit()
    return {"ok": True, "heartbeat_seconds": settings.heartbeat_seconds}

@router.get("/{user_id}")
def get_presence(user_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    target = db.get(User, user_id)
    if not target:
        from fastapi import HTTPException
        raise HTTPException(404, "User not found")
    blocked = db.query(Block).filter(or_(
        (Block.blocker_id == user.id) & (Block.blocked_id == user_id),
        (Block.blocker_id == user_id) & (Block.blocked_id == user.id)
    )).first()
    if blocked:
        from fastapi import HTTPException
        raise HTTPException(403, "Presence unavailable")
    now = datetime.now(timezone.utc)
    online = bool(target.last_heartbeat and
        (now - target.last_heartbeat.replace(tzinfo=timezone.utc) if target.last_heartbeat.tzinfo is None
         else now - target.last_heartbeat).total_seconds() <= settings.online_timeout_seconds)
    return {"user_id": user_id, "online": online, "last_seen": target.last_seen}
