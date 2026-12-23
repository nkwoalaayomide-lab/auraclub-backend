import json
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from database import get_db
from auth import get_current_user
from models import User, Circle, CircleMember, Notification
from schemas import CircleCreate, CircleMemberAdd

router = APIRouter(prefix="/circles", tags=["Circles"])

def require_member(db, circle_id, user_id):
    member = db.query(CircleMember).filter_by(circle_id=circle_id, user_id=user_id).first()
    if not member:
        raise HTTPException(403, "You are not a member of this circle")
    return member

def require_admin(db, circle_id, user_id):
    member = require_member(db, circle_id, user_id)
    if member.role not in ("owner", "admin"):
        raise HTTPException(403, "Circle administrator permission required")
    return member

@router.post("")
def create_circle(data: CircleCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    circle = Circle(name=data.name, description=data.description, owner_id=user.id)
    db.add(circle); db.flush()
    db.add(CircleMember(circle_id=circle.id, user_id=user.id, role="owner"))
    db.commit(); db.refresh(circle)
    return {"id": circle.id, "name": circle.name, "description": circle.description}

@router.get("")
def list_circles(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    memberships = db.query(CircleMember).filter_by(user_id=user.id).all()
    out = []
    for m in memberships:
        c = db.get(Circle, m.circle_id)
        if c: out.append({"id": c.id, "name": c.name, "description": c.description, "role": m.role})
    return out

@router.get("/{circle_id}/members")
def list_members(circle_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    require_member(db, circle_id, user.id)
    rows = db.query(CircleMember, User).join(User, User.id == CircleMember.user_id).filter(
        CircleMember.circle_id == circle_id).all()
    return [{"id": u.id, "name": u.name, "profile_picture_key": u.profile_picture_key,
             "role": m.role} for m, u in rows]

@router.post("/{circle_id}/leave")
def leave_circle(circle_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    member = require_member(db, circle_id, user.id)
    if member.role == "owner": raise HTTPException(400, "The creator can delete the circle instead")
    db.delete(member); db.commit()
    return {"ok": True}

@router.post("/{circle_id}/members")
def add_member(circle_id: int, data: CircleMemberAdd, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    require_admin(db, circle_id, user.id)
    if not db.get(User, data.user_id): raise HTTPException(404, "User not found")
    if db.query(CircleMember).filter_by(circle_id=circle_id, user_id=data.user_id).first():
        raise HTTPException(409, "Already a member")
    db.add(CircleMember(circle_id=circle_id, user_id=data.user_id))
    db.add(Notification(user_id=data.user_id, kind="circle_invite",
        payload=json.dumps({"circle_id": circle_id})))
    db.commit()
    return {"ok": True}

@router.delete("/{circle_id}/members/{member_id}")
def remove_member(circle_id: int, member_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    require_admin(db, circle_id, user.id)
    member = db.query(CircleMember).filter_by(circle_id=circle_id, user_id=member_id).first()
    if not member: raise HTTPException(404, "Member not found")
    if member.role == "owner": raise HTTPException(400, "Transfer ownership before removing the owner")
    db.delete(member); db.commit()
    return {"ok": True}

@router.patch("/{circle_id}/members/{member_id}/admin")
def set_admin(circle_id: int, member_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    require_admin(db, circle_id, user.id)
    member = db.query(CircleMember).filter_by(circle_id=circle_id, user_id=member_id).first()
    if not member: raise HTTPException(404, "Member not found")
    if member.role != "owner": member.role = "admin" if member.role != "admin" else "member"
    db.commit()
    return {"user_id": member_id, "role": member.role}

@router.delete("/{circle_id}")
def delete_circle(circle_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    circle = db.get(Circle, circle_id)
    if not circle: raise HTTPException(404, "Circle not found")
    if circle.owner_id != user.id: raise HTTPException(403, "Only the owner can delete this circle")
    db.delete(circle); db.commit()
    return {"ok": True}
    
