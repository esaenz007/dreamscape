from typing import List, Tuple
import cv2
import numpy as np


def compute_and_warp(jpeg_bytes: bytes, src_points: List[List[float]], dst_points: List[List[float]], out_size: Tuple[int, int], tolerance: float) -> bytes:
    arr = np.frombuffer(jpeg_bytes, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("Invalid input image")

    src = np.array(src_points, dtype=np.float32)
    dst = np.array(dst_points, dtype=np.float32)
    if src.shape[0] < 4 or dst.shape[0] < 4:
        raise ValueError("Need at least 4 point pairs")

    H, mask = cv2.findHomography(src, dst, cv2.RANSAC, ransacReprojThreshold=float(tolerance))
    if H is None:
        raise ValueError("Homography could not be estimated")

    out_w, out_h = out_size
    warped = cv2.warpPerspective(img, H, (out_w, out_h))
    ok, buf = cv2.imencode('.jpg', warped, [int(cv2.IMWRITE_JPEG_QUALITY), 90])
    if not ok:
        raise ValueError("Encoding failed")
    return bytes(buf)

