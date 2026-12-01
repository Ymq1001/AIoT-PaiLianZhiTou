import json
from datetime import datetime, timedelta

from backend.app import db
from backend.app.models import PageContextSnapshot


DEFAULT_PAGE = "etf_detail"
SNAPSHOT_EXPIRE_MINUTES = 5


def upsert_page_context_snapshot(
    openid,
    page=DEFAULT_PAGE,
    etf_code=None,
    etf_name=None,
    detail_payload=None,
    synced_at=None,
):
    if not openid:
        raise ValueError("缺少openid")
    if not etf_code:
        raise ValueError("缺少etf_code")

    page = page or DEFAULT_PAGE
    detail_payload = detail_payload or {}
    synced_time = _parse_synced_at(synced_at) or datetime.utcnow()

    snapshot = PageContextSnapshot.query.filter_by(openid=openid, page=page).first()
    if not snapshot:
        snapshot = PageContextSnapshot(openid=openid, page=page, etf_code=etf_code)
        db.session.add(snapshot)

    snapshot.etf_code = etf_code
    snapshot.etf_name = etf_name or detail_payload.get("etf_name")
    snapshot.payload_json = json.dumps(detail_payload, ensure_ascii=False)
    snapshot.synced_at = synced_time
    snapshot.updated_at = datetime.utcnow()
    db.session.commit()
    return snapshot


def get_latest_page_context_snapshot(openid, page=DEFAULT_PAGE, allow_expired=False):
    if not openid:
        return None

    snapshot = PageContextSnapshot.query.filter_by(openid=openid, page=page or DEFAULT_PAGE).first()
    if not snapshot:
        return None

    if allow_expired or not is_snapshot_expired(snapshot):
        return snapshot
    return None


def is_snapshot_expired(snapshot, expire_minutes=SNAPSHOT_EXPIRE_MINUTES):
    if not snapshot or not snapshot.synced_at:
        return True
    return snapshot.synced_at < datetime.utcnow() - timedelta(minutes=expire_minutes)


def _parse_synced_at(synced_at):
    if not synced_at:
        return None

    if isinstance(synced_at, datetime):
        return synced_at

    if isinstance(synced_at, str):
        text = synced_at.strip()
        if not text:
            return None
        normalized = text.replace("Z", "+00:00")
        try:
            return datetime.fromisoformat(normalized)
        except ValueError:
            for pattern in ("%Y-%m-%d %H:%M:%S", "%Y/%m/%d %H:%M:%S"):
                try:
                    return datetime.strptime(text, pattern)
                except ValueError:
                    continue
    return None
