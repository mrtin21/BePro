"""Các model AI chạy cục bộ bằng ONNX Runtime (DirectML -> GPU, tự lùi về CPU).

- YuNet: tìm khuôn mặt + 5 điểm mốc
- Face parsing ResNet34: tách 19 vùng mặt (da, mắt, môi, tóc...)
- BiRefNet (bản nhẹ swin-tiny, MIT): tách chủ thể khỏi nền. Chạy CPU vì DirectML thiếu bộ nhớ với model này.
  Không có file thì lùi về ISNet.
- RTMPose-m (body7, Apache-2.0): 17 điểm khớp cơ thể (vai, hông, gối, cổ chân...) cho nắn dáng
"""
import os
import threading

import cv2
import numpy as np

MODEL_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'models')

# nhãn face parsing
SKIN, L_BROW, R_BROW, L_EYE, R_EYE, EYE_G, L_EAR, R_EAR, EAR_R, NOSE, MOUTH, U_LIP, L_LIP, NECK, NECK_L, CLOTH, HAIR, HAT = range(1, 19)

_MEAN = np.array([0.485, 0.456, 0.406], np.float32)
_STD = np.array([0.229, 0.224, 0.225], np.float32)


def _session(name, cpu=False):
    import onnxruntime as ort
    so = ort.SessionOptions()
    so.log_severity_level = 3
    # không giữ vùng nhớ đệm của CPU sau mỗi lần chạy: BiRefNet giữ 7–12 GB RAM mãi nếu để mặc định
    # (kết quả y hệt, tốc độ như nhau); RAM trả lại ngay cho việc xuất ảnh
    so.enable_cpu_mem_arena = False
    path = os.path.join(MODEL_DIR, name)
    if cpu:
        return ort.InferenceSession(path, so, providers=['CPUExecutionProvider'])
    try:
        from . import he_may
        s = ort.InferenceSession(path, so, providers=he_may.providers())
    except Exception:
        return ort.InferenceSession(path, so, providers=['CPUExecutionProvider'])
    return s if s.get_providers()[0].startswith('CPU') else _GpuSafe(s, path, so)


class _GpuSafe:
    """Phiên chạy GPU (DirectML / CoreML) có lưới an toàn: lần chạy nào GPU báo lỗi (thiếu bộ nhớ, phép tính
    chưa hỗ trợ trên CoreML…) thì tự chuyển hẳn sang CPU và chạy lại, không làm hỏng việc đang làm."""

    def __init__(self, s, path, so):
        self._s, self._path, self._so = s, path, so

    def run(self, *a, **k):
        try:
            return self._s.run(*a, **k)
        except Exception:
            if self._s.get_providers()[0].startswith('CPU'):
                raise
            import onnxruntime as ort
            self._s = ort.InferenceSession(self._path, self._so, providers=['CPUExecutionProvider'])
            return self._s.run(*a, **k)

    def __getattr__(self, n):
        return getattr(self._s, n)


class AI:
    _inst = None

    @classmethod
    def get(cls):
        if cls._inst is None:
            cls._inst = AI()
        return cls._inst

    def __init__(self):
        self._lock = threading.Lock()
        self._parse = None
        self._isnet = None
        self._yunet = None
        self._pose = None

    @property
    def device(self):
        s = self._parse
        if s is None:                    # chưa chạy mô hình nào (ảnh không có mặt): báo theo khả năng của máy
            from . import he_may
            return f'GPU ({he_may.GPU_NAME})' if he_may.has_gpu_ep() else 'CPU'
        p = s.get_providers()[0]
        return 'CPU' if p.startswith('CPU') else 'GPU (' + p.replace('ExecutionProvider', '').replace('Dml', 'DirectML') + ')'

    # ---------- khuôn mặt ----------
    def faces(self, rgb8):
        """rgb8: uint8 HxWx3. Trả về list dict(box=(x,y,w,h), lm=array 5x2, score)."""
        h, w = rgb8.shape[:2]
        s = min(1.0, 1280 / max(h, w))
        small = cv2.resize(rgb8, (round(w * s), round(h * s)), interpolation=cv2.INTER_AREA) if s < 1 else rgb8
        bgr = np.ascontiguousarray(small[..., ::-1])
        with self._lock:
            if self._yunet is None:
                self._yunet = cv2.FaceDetectorYN.create(os.path.join(MODEL_DIR, 'face_detection_yunet_2023mar.onnx'),
                                                        '', (320, 320), 0.75, 0.3, 5000)
            self._yunet.setInputSize((bgr.shape[1], bgr.shape[0]))
            _, det = self._yunet.detect(bgr)
        out = []
        if det is None:
            return out
        for d in det:
            x, y, bw, bh = (d[:4] / s).tolist()
            if bw * bh < 24 * 24:
                continue
            lm = (d[4:14].reshape(5, 2) / s).astype(np.float32)
            out.append({'box': (x, y, bw, bh), 'lm': lm, 'score': float(d[14])})
        out.sort(key=lambda f: -f['box'][2] * f['box'][3])
        return out

    # ---------- tách vùng mặt ----------
    def parse(self, rgb8, faces):
        """Trả về bản đồ nhãn uint8 HxW (0 = không thuộc mặt)."""
        h, w = rgb8.shape[:2]
        labels = np.zeros((h, w), np.uint8)
        if not faces:
            return labels
        with self._lock:
            if self._parse is None:
                self._parse = _session('face_parsing_resnet34.onnx')
        for f in faces:
            x, y, bw, bh = f['box']
            side = 1.9 * max(bw, bh)
            cx, cy = x + bw / 2, y + bh / 2 - 0.08 * bh
            sc = 512 / side
            M = np.array([[sc, 0, 256 - cx * sc], [0, sc, 256 - cy * sc]], np.float32)
            crop = cv2.warpAffine(rgb8, M, (512, 512), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
            inp = ((crop.astype(np.float32) / 255 - _MEAN) / _STD).transpose(2, 0, 1)[None]
            with self._lock:
                out = self._parse.run(None, {'input': inp})[0][0]
            lab = out.argmax(0).astype(np.uint8)
            Mi = cv2.invertAffineTransform(M)
            full = cv2.warpAffine(lab, Mi, (w, h), flags=cv2.INTER_NEAREST, borderValue=0)
            inside = cv2.warpAffine(np.ones((512, 512), np.uint8), Mi, (w, h), flags=cv2.INTER_NEAREST, borderValue=0)
            # chỉ nhận vùng gần khuôn mặt này (tránh lấn sang người bên cạnh)
            put = (full > 0) & (inside > 0) & (labels == 0)
            labels[put] = full[put]
        return labels

    # ---------- tách người ----------
    def person(self, rgb8):
        h, w = rgb8.shape[:2]
        from . import perf
        # máy yếu: dùng ISNet (nhẹ, chạy GPU) thay BiRefNet (nặng, chạy CPU)
        if os.path.exists(os.path.join(MODEL_DIR, 'birefnet-lite.onnx')) and not perf.LOW:
            with self._lock:
                if getattr(self, '_biref', None) is None:
                    self._biref = _session('birefnet-lite.onnx', cpu=True)
            im = cv2.resize(rgb8, (1024, 1024), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
            inp = ((im - _MEAN) / _STD).transpose(2, 0, 1)[None].astype(np.float32)
            out = self._biref.run(None, {'input_image': inp})[0][0, 0]   # chạy CPU, không giữ khóa GPU
            m = 1 / (1 + np.exp(-out))
            return cv2.resize(m.astype(np.float32), (w, h), interpolation=cv2.INTER_LINEAR)
        with self._lock:
            if self._isnet is None:
                self._isnet = _session('isnet-general-use.onnx')
        im = cv2.resize(rgb8, (1024, 1024), interpolation=cv2.INTER_AREA).astype(np.float32)
        im = im / max(1.0, im.max()) - 0.5
        inp = im.transpose(2, 0, 1)[None]
        with self._lock:
            out = self._isnet.run(None, {'input_image': inp})[0][0, 0]
        mn, mx = out.min(), out.max()
        m = (out - mn) / max(1e-6, mx - mn)
        return cv2.resize(m.astype(np.float32), (w, h), interpolation=cv2.INTER_LINEAR)


    # ---------- dáng người ----------
    def pose(self, rgb8, box):
        """box=(x,y,w,h) quanh một người. Trả về mảng 17x3 (x, y, độ tin cậy) theo thứ tự COCO."""
        with self._lock:
            if self._pose is None:
                self._pose = _session('rtmpose-m_body7_256x192.onnx')
        x, y, bw, bh = box
        cx, cy = x + bw / 2, y + bh / 2
        bw, bh = bw * 1.25, bh * 1.25
        if bw / bh > 192 / 256:
            bh = bw * 256 / 192
        else:
            bw = bh * 192 / 256
        sc = 192 / bw
        M = np.array([[sc, 0, 96 - cx * sc], [0, sc, 128 - cy * sc]], np.float32)
        crop = cv2.warpAffine(rgb8, M, (192, 256), flags=cv2.INTER_LINEAR, borderValue=(0, 0, 0))
        inp = ((crop.astype(np.float32) - _MEAN * 255) / (_STD * 255)).transpose(2, 0, 1)[None]
        with self._lock:
            sx, sy = self._pose.run(None, {'input': inp})
        sx, sy = sx[0], sy[0]
        px = sx.argmax(1) / 2.0
        py = sy.argmax(1) / 2.0
        conf = np.minimum(sx.max(1), sy.max(1))
        pts = np.stack([(px - M[0, 2]) / sc, (py - M[1, 2]) / sc, conf], 1).astype(np.float32)
        return pts


class Analysis:
    """Kết quả phân tích một ảnh (ở độ phân giải xem trước). Dùng lại cho mọi độ phân giải."""

    def __init__(self, rgb, need_person=False):
        ai = AI.get()
        rgb8 = (np.clip(rgb, 0, 1) * 255 + 0.5).astype(np.uint8)
        self.size = rgb.shape[:2]
        self.faces = ai.faces(rgb8)
        self.labels = ai.parse(rgb8, self.faces)
        self._rgb8 = rgb8
        self._person = None
        self._poses = None
        if need_person:
            self.person()

    def person(self):
        if self._person is None:
            self._person = AI.get().person(self._rgb8)
        return self._person

    def person_boxes(self):
        """Khung từng người: dựa vào khuôn mặt + mask người; ảnh không mặt thì lấy các mảng người lớn."""
        m = (self.person() > 0.5).astype(np.uint8)
        H, W = m.shape
        boxes = []
        if self.faces:
            for f in self.faces:
                x, y, bw, bh = f['box']
                cx = x + bw / 2
                x0, x1 = int(max(0, cx - 2.0 * bw)), int(min(W, cx + 2.0 * bw))
                y0 = int(max(0, y - 0.6 * bh))
                band = m[y0:, x0:x1]
                rows = np.nonzero(band.any(1))[0]
                y1 = y0 + (rows.max() + 1 if len(rows) else int(4 * bh))
                y1 = max(y1, int(y + 3 * bh))
                cols = np.nonzero(band[:y1 - y0].any(0))[0]
                if len(cols):
                    x0, x1 = x0 + cols.min(), x0 + cols.max() + 1
                boxes.append((x0, y0, x1 - x0, min(H, y1) - y0))
        else:
            n, _, st, _ = cv2.connectedComponentsWithStats(m)
            for i in range(1, n):
                if st[i, cv2.CC_STAT_AREA] > 0.02 * H * W:
                    boxes.append(tuple(int(v) for v in st[i, :4]))
        return boxes

    def poses(self):
        """Danh sách 17x3 điểm khớp cho từng người (toạ độ ảnh phân tích)."""
        if self._poses is None:
            ai = AI.get()
            self._poses = [ai.pose(self._rgb8, b) for b in self.person_boxes()]
        return self._poses

    def face_width(self, scale=1.0):
        if not self.faces:
            return 0
        return float(np.median([f['box'][2] for f in self.faces])) * scale


def label_in(lab, ids):
    """Điểm ảnh có nhãn thuộc ids (mảng bool). Tra bảng bằng OpenCV: nhanh gấp ~25 lần np.isin trên ảnh lớn."""
    if lab.dtype != np.uint8:
        return np.isin(lab, ids)
    t = np.zeros(256, np.uint8)
    t[list(ids)] = 1
    return cv2.LUT(lab, t).view(bool)
