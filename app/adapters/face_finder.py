"""Finds faces on a photo with OpenCV's YuNet model. It says where a face is, never whose it is."""
from __future__ import annotations

import os
import threading
from pathlib import Path

os.environ.setdefault("OPENCV_IO_MAX_IMAGE_PIXELS", "20000000")  # refuse a huge image before decoding it; read on import

import cv2  # noqa: E402
import numpy as np  # noqa: E402

from app.errors import UserError  # noqa: E402

MODEL = Path(__file__).parent / "models" / "face_detection_yunet_2023mar.onnx"
MAX_SIDE = 2000  # pixels; 3000 found nobody more on our class photos and needed twice the memory
MIN_SCORE = 0.4  # chosen in Ex2 on 16 class photos

_lock = threading.Lock()  # the detector is not thread-safe, and one photo at a time keeps memory low
_detector = None


def find_faces(photo: bytes) -> list[list[float]]:
    """Boxes [x, y, width, height] as fractions of the picture. The photo is only read in memory."""
    global _detector
    with _lock:
        try:
            picture = cv2.imdecode(np.frombuffer(photo, np.uint8), cv2.IMREAD_COLOR) if photo else None
        except cv2.error:
            picture = None
        if picture is None:
            raise UserError("This photo could not be read. Try another one.")
        scale = MAX_SIDE / max(picture.shape[:2])
        if scale < 1:
            picture = cv2.resize(picture, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        height, width = picture.shape[:2]
        if _detector is None:
            _detector = cv2.FaceDetectorYN.create(str(MODEL), "", (320, 320), MIN_SCORE, 0.3, 5000)
        _detector.setInputSize((width, height))
        faces = _detector.detect(picture)[1]
    return [] if faces is None else [[round(float(v), 5) for v in (f[0] / width, f[1] / height, f[2] / width, f[3] / height)] for f in faces]
