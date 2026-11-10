from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from ..core.db import SessionLocal
from ..services.realtime import Client, hub
from .deps import user_from_token, visible_camera_ids

router = APIRouter()


@router.websocket("/api/ws")
async def events(ws: WebSocket, token: str | None = None):
    """Kênh sự kiện realtime cho web / app: alert.created, alert.updated, camera.status, camera.updated, camera.deleted.
    Xác thực: ?token=<JWT>. Client gửi "ping" để giữ kết nối."""
    with SessionLocal() as db:
        user = user_from_token(db, token)
        ids = visible_camera_ids(db, user) if user else None
    if user is None:
        await ws.close(code=4401)
        return
    await ws.accept()
    client = Client(ws=ws, user_id=user.id, camera_ids=set(ids) if ids is not None else None)
    await hub.connect(client)
    try:
        while True:
            msg = await ws.receive_text()
            if msg == "ping":
                await ws.send_text('{"event":"pong"}')
    except WebSocketDisconnect:
        pass
    finally:
        hub.disconnect(client)
