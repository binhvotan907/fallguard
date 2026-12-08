"""Vẽ khung hình gửi lên web / app. Chế độ riêng tư: chỉ vẽ khung xương trên nền tối, không có ảnh người thật."""
import cv2
import numpy as np

from fallcore import COCO17, SKELETON

RED, ORANGE, CYAN, WHITE = (60, 60, 235), (0, 150, 255), (230, 200, 40), (235, 235, 235)


def _pts(row):
    pts = {kp: (row.get(f"{kp}_x", np.nan), row.get(f"{kp}_y", np.nan)) for kp in COCO17}
    ok = {kp: np.isfinite(x) and np.isfinite(y) and not (x < 1 and y < 1) for kp, (x, y) in pts.items()}
    return pts, ok


def draw_person(vis, row, color, label=None, thick=2):
    pts, ok = _pts(row)
    for a, b in SKELETON:
        if ok[a] and ok[b]:
            cv2.line(vis, tuple(map(int, pts[a])), tuple(map(int, pts[b])), color, thick, cv2.LINE_AA)
    for kp, (x, y) in pts.items():
        if ok[kp]:
            cv2.circle(vis, (int(x), int(y)), 3, WHITE, -1, cv2.LINE_AA)
    if np.isfinite(row.get("bbox_x1", np.nan)):
        x1, y1, x2, y2 = (int(row[k]) for k in ("bbox_x1", "bbox_y1", "bbox_x2", "bbox_y2"))
        cv2.rectangle(vis, (x1, y1), (x2, y2), color, 1, cv2.LINE_AA)
        if label:
            (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.45, 1)
            cv2.rectangle(vis, (x1, max(y1 - th - 8, 0)), (x1 + tw + 8, max(y1, th + 8)), color, -1)
            cv2.putText(vis, label, (x1 + 4, max(y1 - 5, th + 3)), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (20, 20, 20), 1, cv2.LINE_AA)


KP_DRAW = 0.15   # ngưỡng vẽ keypoint (thấp hơn ngưỡng 0,30 của mô hình) để ảnh người nằm sát camera vẫn có khung xương


def _raw_row(row, dets):
    """Lấy keypoint thô (kể cả độ tin cậy thấp) của detection trùng khung bao với `row`."""
    if dets is None or not len(dets) or not np.isfinite(row.get("bbox_x1", np.nan)):
        return row
    box = np.array([row["bbox_x1"], row["bbox_y1"], row["bbox_x2"], row["bbox_y2"]])
    d = dets[int(np.argmin(np.abs(dets[:, :4] - box).sum(1)))]
    if np.abs(d[:4] - box).sum() > 2:
        return row
    out = dict(row)
    for i, kp in enumerate(COCO17):
        x, y, c = d[5 + 3 * i: 8 + 3 * i]
        out[f"{kp}_x"], out[f"{kp}_y"] = (float(x), float(y)) if c >= KP_DRAW else (np.nan, np.nan)
    return out


def render(img, people, privacy: bool, dets=None):
    """img: khung 720×480 đã chuẩn bị; people: kết quả MultiPersonFallDetector.update; dets: detect_all (để vẽ keypoint thô)."""
    if privacy:
        vis = np.full_like(img, 28)
        for x in range(0, vis.shape[1], 60):
            cv2.line(vis, (x, 0), (x, vis.shape[0]), (38, 38, 38), 1)
        for y in range(0, vis.shape[0], 60):
            cv2.line(vis, (0, y), (vis.shape[1], y), (38, 38, 38), 1)
    else:
        vis = img.copy()
    for pp in people:
        if not pp.get("seen") or pp.get("row") is None:
            continue
        sm = pp["out"].get("smooth", np.nan)
        if (pp.get("fallen") or pp.get("pending")) and pp.get("peak") is not None and np.isfinite(pp["peak"]):
            sm = pp["peak"]                                  # đang báo ngã: xác suất cao nhất của cú ngã
        if pp.get("fallen"):
            color, tag = RED, "TE NGA"
        elif pp.get("pending"):
            color, tag = ORANGE, "NGHI NGA"
        elif pp["out"].get("detecting"):
            color, tag = ORANGE, ""
        else:
            color, tag = CYAN, ""
        label = f"#{pp['id']}" + (f" {sm:.2f}" if np.isfinite(sm) else "") + (f" {tag}" if tag else "")
        draw_person(vis, _raw_row(pp["row"], dets), color, label)
    if any(pp.get("fallen") for pp in people):
        cv2.rectangle(vis, (0, 0), (vis.shape[1] - 1, vis.shape[0] - 1), RED, 8)
    return vis


def jpeg(vis, quality=75) -> bytes:
    ok, buf = cv2.imencode(".jpg", vis, [cv2.IMWRITE_JPEG_QUALITY, quality])
    return buf.tobytes() if ok else b""
