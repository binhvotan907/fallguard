"""Gửi dữ liệu lên API ở luồng nền, có hàng đợi + thử lại để mất mạng ngắn không làm mất cảnh báo."""
import logging
import queue
import threading
import time

import httpx

log = logging.getLogger("worker.api")


class ApiClient:
    def __init__(self, base_url: str, token: str, timeout: float = 10.0):
        self.http = httpx.Client(base_url=base_url.rstrip("/"), headers={"X-Worker-Token": token}, timeout=timeout)
        self.q: queue.Queue = queue.Queue(maxsize=5000)
        self._stop = threading.Event()
        threading.Thread(target=self._loop, daemon=True, name="api-sender").start()

    # ---------- gọi đồng bộ ----------
    def get_config(self) -> dict:
        r = self.http.get("/api/worker/config")
        r.raise_for_status()
        return r.json()

    def heartbeat(self, payload: dict) -> dict:
        try:
            r = self.http.post("/api/worker/heartbeat", json=payload, timeout=5)
            r.raise_for_status()
            return r.json()
        except httpx.HTTPError as e:
            log.warning("heartbeat lỗi: %s", e)
            return {}

    def frame(self, camera_id: int, jpeg: bytes):
        try:
            self.http.post(f"/api/worker/cameras/{camera_id}/frame", content=jpeg,
                           headers={"Content-Type": "image/jpeg"}, timeout=2)
        except httpx.HTTPError:
            pass

    # ---------- gửi nền (giữ thứ tự, thử lại) ----------
    def send(self, method: str, url: str, critical: bool = False, **kw):
        """critical=True (sự kiện cảnh báo): thử lại đến khi thành công; dữ liệu khác bỏ nếu hàng đợi đầy."""
        try:
            self.q.put_nowait((method, url, critical, kw, 0))
        except queue.Full:
            if critical:
                self.q.put((method, url, critical, kw, 0))
            else:
                log.warning("hàng đợi đầy - bỏ %s", url)

    def _loop(self):
        while not self._stop.is_set():
            try:
                method, url, critical, kw, tries = self.q.get(timeout=0.5)
            except queue.Empty:
                continue
            try:
                r = self.http.request(method, url, **kw)
                if r.status_code >= 500:
                    raise httpx.HTTPStatusError("server error", request=r.request, response=r)
                if r.status_code >= 400:
                    log.error("%s %s → %s %s", method, url, r.status_code, r.text[:200])
            except httpx.HTTPError as e:
                if critical or tries < 3:
                    wait = min(2 ** tries, 30)
                    log.warning("gửi %s lỗi (%s) - thử lại sau %ss", url, e, wait)
                    time.sleep(wait)
                    self._requeue_front(method, url, critical, kw, tries + 1)

    def _requeue_front(self, *item):
        # giữ thứ tự sự kiện: đưa lại lên đầu hàng đợi
        with self.q.mutex:
            self.q.queue.appendleft(item)
            self.q.not_empty.notify()

    def close(self, flush_seconds: float = 5.0):
        end = time.time() + flush_seconds
        while not self.q.empty() and time.time() < end:
            time.sleep(0.1)
        self._stop.set()
        self.http.close()
