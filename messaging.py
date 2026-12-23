import json
from datetime import datetime, timezone, timedelta
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import or_, and_
from database import get_db
from auth import get_current_user
from models import User, Message, CircleMember, Block, MessageReceipt, Reaction, Notification
from schemas import MessageCreate, EditMessage, ReactionIn

router = APIRouter(prefix="/messages", tags=["Messaging"])

def dm_key(a, b):
    x, y = sorted([a, b])
    return f"dm:{x}:{y}"

def can_dm(db, a, b):
    return not db.query(Block).filter(or_(
        and_(Block.blocker_id == a, Block.blocked_id == b),
        and_(Block.blocker_id == b, Block.blocked_id == a)
    )).first()

def message_json(m, db):
    receipts = db.query(MessageReceipt).filter_by(message_id=m.id).all()
    reactions = db.query(Reaction).filter_by(message_id=m.id).all()
    sender = db.get(User, m.sender_id)
    return {"sender_name": sender.name if sender else None,
        "sender_picture_key": sender.profile_picture_key if sender else None,
        "id": m.id, "conversation_key": m.conversation_key, "sender_id": m.sender_id,
        "recipient_id": m.recipient_id, "circle_id": m.circle_id, "type": m.message_type,
        "body": None if m.deleted_at else m.body, "media_key": m.media_key,
        "media_name": m.media_name, "media_mime": m.media_mime, "reply_to_id": m.reply_to_id,
        "edited_at": m.edited_at, "deleted": bool(m.deleted_at), "created_at": m.created_at,
        "receipts": [{"user_id": r.user_id, "delivered_at": r.delivered_at, "read_at": r.read_at} for r in receipts],
        "reactions": [{"user_id": r.user_id, "emoji": r.emoji} for r in reactions]}

@router.post("")
def send_message(data: MessageCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if bool(data.recipient_id) == bool(data.circle_id):
        raise HTTPException(400, "Provide exactly one of recipient_id or circle_id")
    if data.message_type not in ("text", "image", "video", "audio", "document", "sticker"):
        raise HTTPException(400, "Unsupported message type")
    if data.message_type == "text" and not (data.body or "").strip():
        raise HTTPException(400, "Text message cannot be empty")
    if data.recipient_id:
        if data.recipient_id == user.id or not db.get(User, data.recipient_id): raise HTTPException(404, "Recipient not found")
        if not can_dm(db, user.id, data.recipient_id): raise HTTPException(403, "Messaging is blocked")
        key = dm_key(user.id, data.recipient_id)
        recipient = data.recipient_id
    else:
        member = db.query(CircleMember).filter_by(circle_id=data.circle_id, user_id=user.id).first()
        if not member: raise HTTPException(403, "You are not a circle member")
        key = f"circle:{data.circle_id}"
        recipient = None
    if data.media_key and not data.media_key.startswith(f"users/{user.id}/"):
        raise HTTPException(403, "Media key must belong to sender")
    m = Message(conversation_key=key, sender_id=user.id, recipient_id=recipient,
        circle_id=data.circle_id, message_type=data.message_type, body=data.body,
        media_key=data.media_key, media_name=data.media_name, media_mime=data.media_mime,
        reply_to_id=data.reply_to_id)
    db.add(m); db.flush()
    if recipient:
        db.add(MessageReceipt(message_id=m.id, user_id=recipient))
        db.add(Notification(user_id=recipient, kind="message",
            payload=json.dumps({"message_id": m.id, "sender_id": user.id})))
    db.commit(); db.refresh(m)
    return message_json(m, db)

@router.get("")
def list_messages(recipient_id: int | None = None, circle_id: int | None = None,
                  before_id: int | None = None, limit: int = Query(50, ge=1, le=100),
                  db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if bool(recipient_id) == bool(circle_id): raise HTTPException(400, "Provide recipient_id or circle_id")
    if recipient_id:
        if not can_dm(db, user.id, recipient_id): raise HTTPException(403, "Messaging is blocked")
        key = dm_key(user.id, recipient_id)
    else:
        if not db.query(CircleMember).filter_by(circle_id=circle_id, user_id=user.id).first():
            raise HTTPException(403, "Not a circle member")
        key = f"circle:{circle_id}"
    q = db.query(Message).filter_by(conversation_key=key)
    if before_id: q = q.filter(Message.id < before_id)
    rows = q.order_by(Message.id.desc()).limit(limit).all()
    return [message_json(m, db) for m in reversed(rows)]

@router.get("/conversations")
def conversations(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.query(Message).filter(Message.circle_id.is_(None), or_(
        Message.sender_id == user.id, Message.recipient_id == user.id)
    ).order_by(Message.id.desc()).limit(1000).all()
    out, done = [], set()
    for m in rows:
        other_id = m.recipient_id if m.sender_id == user.id else m.sender_id
        if other_id in done or not can_dm(db, user.id, other_id):
            continue
        done.add(other_id)
        other = db.get(User, other_id)
        if other and other.is_active:
            preview = "Message deleted" if m.deleted_at else (m.body or m.media_name or "Attachment")
            out.append({"id": other.id, "name": other.name, "phone": other.phone,
                "profile_picture_key": other.profile_picture_key, "preview": preview[:80]})
    return out

@router.patch("/{message_id}")
def edit_message(message_id: int, data: EditMessage, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    m = db.get(Message, message_id)
    if not m or m.sender_id != user.id: raise HTTPException(404, "Message not found")
    if m.deleted_at: raise HTTPException(400, "Deleted message cannot be edited")
    if datetime.now(timezone.utc) - m.created_at.replace(tzinfo=timezone.utc) > timedelta(minutes=5):
        raise HTTPException(400, "Edit window has expired")
    m.body = data.body; m.edited_at = datetime.now(timezone.utc)
    db.commit(); return {"ok": True, "edited_at": m.edited_at}

@router.delete("/{message_id}")
def delete_message(message_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    m = db.get(Message, message_id)
    if not m: raise HTTPException(404, "Message not found")
    if m.sender_id != user.id: raise HTTPException(403, "Only the sender can delete this message")
    m.deleted_at = datetime.now(timezone.utc); m.body = None; m.media_key = None
    db.commit(); return {"ok": True}

@router.post("/{message_id}/reactions")
def add_reaction(message_id: int, data: ReactionIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    m = db.get(Message, message_id)
    if not m: raise HTTPException(404, "Message not found")
    existing = db.query(Reaction).filter_by(message_id=message_id, user_id=user.id, emoji=data.emoji).first()
    if existing: db.delete(existing)
    else: db.add(Reaction(message_id=message_id, user_id=user.id, emoji=data.emoji))
    db.commit(); return {"ok": True, "active": not bool(existing)}

@router.post("/{message_id}/delivered")
def delivered(message_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    r = db.query(MessageReceipt).filter_by(message_id=message_id, user_id=user.id).first()
    if not r: raise HTTPException(404, "Receipt not found")
    r.delivered_at = r.delivered_at or datetime.now(timezone.utc)
    db.commit(); return {"ok": True}

@router.post("/{message_id}/read")
def read_message(message_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    r = db.query(MessageReceipt).filter_by(message_id=message_id, user_id=user.id).first()
    if not r: raise HTTPException(404, "Receipt not found")
    now = datetime.now(timezone.utc); r.delivered_at = r.delivered_at or now; r.read_at = now
    db.commit(); return {"ok": True}
    
