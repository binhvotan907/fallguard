"""Trạng thái realtime trong bộ nhớ của tiến trình API:
- Hub: đẩy sự kiện (cảnh báo, trạng thái camera) tới web / app qua WebSocket, lọc theo quyền xem camera
- LiveFrames: khung hình mới nhất của mỗi camera (worker gửi lên khi có người đang xem) → phát MJPEG
- CommandQueue: lệnh gửi xuống worker (vd xóa trạng thái "đã ngã" khi người chăm sóc xử lý xong), trả về qua heartbeat

Chạy một tiến trình uvicorn (đủ cho quy mô khóa luận); nhiều tiến trình thì thay bằng Redis pub/sub.
"""
import asyncio
import json
import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass, field

from fastapi import WebSocket
from fastapi.encoders import jsonable_encoder


@dataclass(eq=False)
class Client:
    ws: WebSocket
    user_id: int
    camera_ids: set[int] | None   # None = mọi camera


class Hub:
    def __init__(self):
        self.clients: set[Client] = set()
        self.loop: asyncio.AbstractEventLoop | None = None

    def bind_loop(self, loop: asyncio.AbstractEventLoop):
        self.loop = loop

    async def connect(self, client: Client):
        self.clients.add(client)

    def disconnect(self, client: Client):
        self.clients.discard(client)

    def grant(self, user_id: int, camera_ids):
        """Người dùng vừa thêm camera / nhận lời mời → kết nối đang mở nhận luôn sự kiện của camera đó."""
        for c in list(self.clients):
            if c.user_id == user_id and c.camera_ids is not None:
                c.camera_ids.update(camera_ids)

    async def _send_all(self, text: str, camera_id: int | None, staff_only: bool = False):
        dead = []
        for c in list(self.clients):
            if staff_only and c.camera_ids is not None:      # viewer (người nhà) không nhận sự kiện vận hành
                continue
            if camera_id is not None and c.camera_ids is not None and camera_id not in c.camera_ids:
                continue
            try:
                await c.ws.send_text(text)
            except Exception:
                dead.append(c)
        for c in dead:
            self.disconnect(c)

    def publish(self, event: str, data, camera_id: int | None = None, staff_only: bool = False):
        """Gọi được từ cả code đồng bộ (threadpool) lẫn async."""
        if self.loop is None or not self.clients:
            return
        text = json.dumps({"event": event, "data": jsonable_encoder(data), "ts": time.time()}, ensure_ascii=False)
        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if running is self.loop:
            self.loop.create_task(self._send_all(text, camera_id, staff_only))
        else:
            asyncio.run_coroutine_threadsafe(self._send_all(text, camera_id, staff_only), self.loop)


@dataclass
class _Live:
    jpeg: bytes | None = None
    ts: float = 0.0
    viewers: int = 0
    frame_at: object = None
    cond: threading.Condition = field(default_factory=threading.Condition)


class LiveFrames:
    def __init__(self):
        self._cams: dict[int, _Live] = defaultdict(_Live)

    def put(self, camera_id: int, jpeg: bytes):
        lv = self._cams[camera_id]
        with lv.cond:
            lv.jpeg, lv.ts = jpeg, time.time()
            lv.cond.notify_all()

    def latest(self, camera_id: int) -> tuple[bytes | None, float]:
        lv = self._cams[camera_id]
        return lv.jpeg, lv.ts

    def set_frame_at(self, camera_id: int, at):
        self._cams[camera_id].frame_at = at

    def frame_at(self, camera_id: int):
        return self._cams[camera_id].frame_at

    def viewers(self, camera_id: int) -> int:
        return self._cams[camera_id].viewers

    def add_viewer(self, camera_id: int, delta: int):
        lv = self._cams[camera_id]
        with lv.cond:
            lv.viewers = max(0, lv.viewers + delta)


class CommandQueue:
    def __init__(self):
        self._q: dict[int, deque] = defaultdict(deque)
        self._lock = threading.Lock()
        self.config_version = 1          # tăng khi cấu hình camera / mô hình thay đổi → worker nạp lại

    def push(self, camera_id: int, command: dict):
        with self._lock:
            self._q[camera_id].append(command)

    def pop_all(self, camera_id: int) -> list[dict]:
        with self._lock:
            items = list(self._q[camera_id])
            self._q[camera_id].clear()
            return items

    def bump_config(self):
        with self._lock:
            self.config_version += 1


hub = Hub()
live = LiveFrames()
commands = CommandQueue()
