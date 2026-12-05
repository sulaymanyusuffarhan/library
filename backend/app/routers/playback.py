"""Playback authorisation & session analytics (spec Part D.6, Part K).

Entitlement is enforced here on the server; the client only ever receives a
signed, time-limited token. Device limits are enforced against the user's
registered devices and their package entitlement.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..audit import audit
from ..db import get_db
from ..deps import client_ip, get_current_user
from ..models import (Channel, ContentItem, Device, MediaAsset, PlaybackSession, Rendition,
                      User, ViewingHistory, utcnow)
from ..security import create_playback_token
from ..serializers import asset_url
from ..services import entitlements

router = APIRouter(prefix="/playback", tags=["playback"])


class TokenIn(BaseModel):
    content_slug: str = ""
    content_id: int | None = None
    device_id: int | None = None


class SessionStartIn(BaseModel):
    content_id: int | None = None
    channel_id: int | None = None
    device_id: int | None = None
    quality: str = Field(default="", max_length=20)
    country: str = Field(default="", max_length=2, pattern=r"^$|^[A-Za-z]{2}$")


class SessionStopIn(BaseModel):
    errors: int = Field(default=0, ge=0)
    rebuffer_seconds: float = Field(default=0.0, ge=0)


@router.post("/token")
def playback_token(body: TokenIn, request: Request, db: Session = Depends(get_db),
                   user: User = Depends(get_current_user)):
    if body.content_id:
        item = db.get(ContentItem, body.content_id)
    elif body.content_slug:
        item = db.execute(select(ContentItem).where(ContentItem.slug == body.content_slug)).scalars().first()
    else:
        raise HTTPException(status_code=422, detail="content_slug or content_id required.")
    if item is None:
        raise HTTPException(status_code=404, detail="Item not found.")

    access = entitlements.evaluate_access(db, item, user.id)
    if not access["can_play"]:
        raise HTTPException(status_code=403, detail=access["detail"])

    # device registration/limit check
    device_id = body.device_id
    if device_id is not None:
        device = db.get(Device, device_id)
        if device is None or device.user_id != user.id:
            raise HTTPException(status_code=403, detail="Device not registered to this account.")
    limit = entitlements.device_limit_for(db, user.id)
    count = entitlements.device_count(db, user.id)
    if count > limit:
        raise HTTPException(status_code=403, detail=f"Device limit ({limit}) exceeded for your package.")

    # locate a playable asset: prefer a rendition-bearing derivative, else any video asset
    video_assets = db.execute(select(MediaAsset).where(MediaAsset.content_id == item.id,
                                                       MediaAsset.kind == "video")).scalars().all()
    asset = None
    for va in video_assets:
        if va.storage_class == "derivatives":
            asset = va
            break
    asset = asset or next((va for va in video_assets if va.storage_class != "masters"), None) or (video_assets[0] if video_assets else None)

    token, exp = create_playback_token(user.id, device_id, item.id, asset.asset_uid if asset else "")
    playlist = None
    if asset is not None:
        rend = db.execute(select(Rendition).where(Rendition.asset_id == asset.id,
                                                   Rendition.container == "hls").order_by(Rendition.bitrate_kbps.desc()).limit(1)).scalars().first()
        playlist = (f"/api/v1/media/hls/{asset.id}/{rend.profile}/{rend.profile}.m3u8" if rend else f"/api/v1/media/public/{asset.id}") + f"?token={token}"
    audit(db, user_id=user.id, action="playback.token", entity_type="content", entity_id=item.id,
          detail={"device_id": device_id, "reason": access["reason"]}, ip_address=client_ip(request))
    db.commit()
    return {"token": token, "expires_at": exp.isoformat(), "playlist_url": playlist,
            "access": access, "content_id": item.id}


@router.post("/session/start")
def session_start(body: SessionStartIn, request: Request, db: Session = Depends(get_db),
                  user: User = Depends(get_current_user)):
    if body.content_id is None and body.channel_id is None:
        raise HTTPException(status_code=422, detail="content_id or channel_id required.")
    if body.content_id is not None:
        item = db.get(ContentItem, body.content_id)
        if item is None or item.status != "published":
            raise HTTPException(status_code=404, detail="Item not found.")
        access = entitlements.evaluate_access(db, item, user.id)
        if not access["can_play"]:
            raise HTTPException(status_code=403, detail=access["detail"])
        item.watch_count += 1  # real recorded consumption — drives "most watched"
    if body.channel_id is not None:
        channel = db.get(Channel, body.channel_id)
        if channel is None or not channel.is_active or channel.stream_status != "online":
            raise HTTPException(status_code=409, detail="Channel is not online.")
    session = PlaybackSession(user_id=user.id, content_id=body.content_id, channel_id=body.channel_id,
                              device_id=body.device_id, quality=body.quality, country=body.country.lower(),
                              last_heartbeat_at=utcnow())
    db.add(session)
    db.commit()
    db.refresh(session)
    return {"session_id": session.id, "started_at": session.started_at.isoformat()}


@router.post("/session/{session_id}/heartbeat")
def session_heartbeat(session_id: int, body: SessionStopIn | None = None, db: Session = Depends(get_db),
                      user: User = Depends(get_current_user)):
    session = db.get(PlaybackSession, session_id)
    if session is None or session.user_id != user.id or session.ended_at is not None:
        raise HTTPException(status_code=404, detail="Session not found or already ended.")
    session.last_heartbeat_at = utcnow()
    if body is not None:
        session.errors += body.errors
        session.rebuffer_seconds += body.rebuffer_seconds
    db.commit()
    return {"ok": True, "last_heartbeat_at": session.last_heartbeat_at.isoformat()}


@router.post("/session/{session_id}/stop")
def session_stop(session_id: int, body: SessionStopIn, db: Session = Depends(get_db),
                 user: User = Depends(get_current_user)):
    session = db.get(PlaybackSession, session_id)
    if session is None or session.user_id != user.id:
        raise HTTPException(status_code=404, detail="Session not found.")
    if session.ended_at is None:
        session.ended_at = utcnow()
        session.last_heartbeat_at = session.ended_at
        session.errors = body.errors
        session.rebuffer_seconds = body.rebuffer_seconds
        if session.content_id:
            hist = db.execute(select(ViewingHistory).where(ViewingHistory.user_id == user.id,
                                                           ViewingHistory.content_id == session.content_id)).scalars().first()
            if hist is None:
                hist = ViewingHistory(user_id=user.id, content_id=session.content_id)
                db.add(hist)
            hist.updated_at = utcnow()
            if body.errors == 0 and session.ended_at and session.started_at:
                # a clean, reasonably long session counts as progress, not completion
                hist.position_seconds = 0
    db.commit()
    return {"ok": True, "ended_at": session.ended_at.isoformat() if session.ended_at else None}
