import json
from datetime import datetime, timezone
from fastapi import FastAPI, Depends, HTTPException, Query, Body
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from sqlalchemy import or_
from database import Base, engine, get_db, run_migrations
from config import settings
from models import User, Block, Report, Notification
from schemas import RegisterIn, LoginIn, ProfileUpdate, ReportIn
from auth import hash_password, verify_password, create_access_token, get_current_user
from messaging import router as messaging_router
from circles import router as circles_router
from media import router as media_router
from presence import router as presence_router

app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description="Auraclub account, messaging, circles, media and presence API."
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)

app.include_router(messaging_router)
app.include_router(circles_router)
app.include_router(media_router)
app.include_router(presence_router)


@app.on_event("startup")
def startup():
    Base.metadata.create_all(bind=engine)
    run_migrations()

    if (
        settings.environment == "production"
        and settings.secret_key == "CHANGE-ME-BEFORE-DEPLOYING"
    ):
        raise RuntimeError(
            "Set a secure SECRET_KEY before production deployment"
        )


@app.get("/")
def root():
    return {
        "service": "Auraclub API",
        "status": "running",
        "docs": "/docs"
    }


@app.get("/health")
def health():
    return {
        "ok": True,
        "database": "configured",
        "r2": settings.r2_ready
    }


@app.post("/auth/register", status_code=201)
def register(data: RegisterIn, db: Session = Depends(get_db)):
    if db.query(User).filter_by(phone=data.phone).first():
        raise HTTPException(409, "Phone number already registered")

    user = User(
        name=data.name,
        phone=data.phone,
        password_hash=hash_password(data.password)
    )

    db.add(user)
    db.commit()
    db.refresh(user)

    return {
        "access_token": create_access_token(user.id),
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "name": user.name,
            "phone": user.phone
        }
    }


@app.post("/auth/login")
def login(data: LoginIn, db: Session = Depends(get_db)):
    user = db.query(User).filter_by(phone=data.phone).first()

    if not user or not verify_password(data.password, user.password_hash):
        raise HTTPException(401, "Incorrect phone number or password")

    return {
        "access_token": create_access_token(user.id),
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "name": user.name,
            "phone": user.phone
        }
    }


@app.get("/users/me")
def my_profile(user: User = Depends(get_current_user)):
    return profile_json(user)


def profile_json(user):
    try:
        links = json.loads(user.social_links) if user.social_links else {}
    except Exception:
        links = {}

    return {
        "id": user.id,
        "name": user.name,
        "phone": user.phone,
        "bio": user.bio,
        "age": user.age,
        "profile_picture_key": user.profile_picture_key,
        "background_video_key": user.background_video_key,
        "social_links": links,
        "last_seen": user.last_seen
    }


@app.patch("/users/me")
def update_profile(
    data: ProfileUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):
    if data.name is not None:
        user.name = data.name

    if data.bio is not None:
        user.bio = data.bio

    if data.age is not None:
        user.age = data.age

    if data.social_links is not None:
        user.social_links = json.dumps(data.social_links)

    db.commit()
    db.refresh(user)

    return profile_json(user)


@app.post("/users/me/profile-picture")
def set_profile_picture(
    key: str = Body(..., embed=True),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):
    if not key.startswith(f"users/{user.id}/"):
        raise HTTPException(403, "Invalid media ownership")

    user.profile_picture_key = key
    db.commit()

    return {"ok": True}


@app.post("/users/me/background-video")
def set_background_video(
    key: str = Body(..., embed=True),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):
    if not key.startswith(f"users/{user.id}/"):
        raise HTTPException(403, "Invalid media ownership")

    user.background_video_key = key
    db.commit()

    return {"ok": True}


@app.get("/users/search")
def search_users(
    q: str = Query(min_length=1, max_length=80),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):
    rows = db.query(User).filter(
        User.id != user.id,
        User.is_active == True,
        or_(
            User.name.ilike(f"%{q}%"),
            User.phone.ilike(f"%{q}%")
        )
    ).limit(30).all()

    blocked_ids = {
        x.blocked_id
        for x in db.query(Block).filter_by(blocker_id=user.id).all()
    }

    blocked_by = {
        x.blocker_id
        for x in db.query(Block).filter_by(blocked_id=user.id).all()
    }

    return [
        {
            "id": u.id,
            "name": u.name,
            "phone": u.phone,
            "profile_picture_key": u.profile_picture_key
        }
        for u in rows
        if u.id not in blocked_ids | blocked_by
    ]


@app.post("/users/{user_id}/block")
def block_user(
    user_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):
    if user_id == user.id or not db.get(User, user_id):
        raise HTTPException(404, "User not found")

    if not db.query(Block).filter_by(
        blocker_id=user.id,
        blocked_id=user_id
    ).first():
        db.add(Block(blocker_id=user.id, blocked_id=user_id))
        db.commit()

    return {"ok": True}


@app.delete("/users/{user_id}/block")
def unblock_user(
    user_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):
    row = db.query(Block).filter_by(
        blocker_id=user.id,
        blocked_id=user_id
    ).first()

    if row:
        db.delete(row)
        db.commit()

    return {"ok": True}


@app.post("/reports")
def report_user(
    data: ReportIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):
    if data.reported_user_id == user.id or not db.get(User, data.reported_user_id):
        raise HTTPException(404, "User not found")

    db.add(
        Report(
            reporter_id=user.id,
            reported_user_id=data.reported_user_id,
            reason=data.reason
        )
    )

    db.commit()

    return {"ok": True}


@app.get("/notifications")
def notifications(
    unread_only: bool = False,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):
    q = db.query(Notification).filter_by(user_id=user.id)

    if unread_only:
        q = q.filter(Notification.read_at.is_(None))

    return [
        {
            "id": n.id,
            "kind": n.kind,
            "payload": json.loads(n.payload),
            "read_at": n.read_at,
            "created_at": n.created_at
        }
        for n in q.order_by(Notification.id.desc()).limit(100).all()
    ]


@app.post("/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):
    n = db.query(Notification).filter_by(
        id=notification_id,
        user_id=user.id
    ).first()

    if not n:
        raise HTTPException(404, "Notification not found")

    n.read_at = datetime.now(timezone.utc)
    db.commit()

    return {"ok": True}


@app.get("/users/{user_id}")
def public_profile(
    user_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):
    other = db.get(User, user_id)
    blocked = db.query(Block).filter(or_(
        (Block.blocker_id == user.id) & (Block.blocked_id == user_id),
        (Block.blocker_id == user_id) & (Block.blocked_id == user.id)
    )).first()

    if not other or not other.is_active or blocked:
        raise HTTPException(404, "User not found")

    data = profile_json(other)
    data.pop("phone")
    data.pop("last_seen")
    return data
    
