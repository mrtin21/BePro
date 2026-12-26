"""BeLe: bầu trời và ghép phơi sáng (chạy trên máy, không AI trả phí).

- sky_mask: dò vùng trời (mảng mịn, sáng / xanh, liền với mép trên ảnh), làm mềm mép theo ảnh bằng guided filter
  để ranh cây, mái nhà, núi không bị viền.
- sky: trời xanh sâu hơn, mây nổi khối (tăng tương phản cục bộ chỉ trong trời), trời sáng / tối hơn.
- hdr: ghép nhiều tấm phơi sáng khác nhau (bracketing) bằng Mertens exposure fusion, có căn khớp ảnh (rung tay nhẹ).
"""
import cv2
import numpy as np

from . import retouch as R


def sky_mask(img):
    """img float RGB 0..1 -> mask trời 0..1 cùng cỡ."""
    H, W = img.shape[:2]
    s = 512 / max(H, W)
    sm = cv2.resize(img, (max(8, int(W * s)), max(8, int(H * s))), interpolation=cv2.INTER_AREA).astype(np.float32)
    Y = R._luma1(sm)
    gx = cv2.Sobel(Y, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(Y, cv2.CV_32F, 0, 1, ksize=3)
    g = cv2.GaussianBlur(np.sqrt(gx * gx + gy * gy), (0, 0), 2.0)
    h, w = Y.shape
    smooth = (g < 0.045) & (Y > 0.12)
    # theo từng cột: trời chạy từ mép trên xuống tới khi gặp một đoạn "không mịn" đủ dài (mặt đất, núi, nhà);
    # chỗ gợn ngắn giữa trời (mây, chim, dây điện) vẫn tính là trời
    run = max(3, int(0.035 * h))
    bad = (~smooth).astype(np.float32)
    k = np.ones((run, 1), np.float32) / run
    dense = cv2.filter2D(bad, -1, k, anchor=(0, 0), borderType=cv2.BORDER_CONSTANT) > 0.8
    # đoạn gợn mà NGAY DƯỚI nó trời mịn lại (mây) thì đi tiếp; gợn mà dưới vẫn gợn (đất, núi, nhà, cây) thì dừng
    L = max(4, int(0.18 * h))
    cs = np.vstack([np.zeros((1, w)), np.cumsum(smooth.astype(np.float32), 0)])
    idx = np.arange(h)
    lo = np.minimum(idx + run, h)
    hi = np.minimum(idx + run + L, h)
    below = (cs[hi] - cs[lo]) / np.maximum(1, (hi - lo))[:, None]
    stop = dense & (below < 0.55)
    stop[-1] = True
    end = np.argmax(stop, 0)
    # không cho trời lấn xuống dưới đường chân trời / mặt nước
    hy = _horizon(Y)
    if hy is not None:
        end = np.minimum(end, int((hy + 0.015) * h))
    # đường ranh trời theo bề ngang: lấy mức cao (phân vị 80) trong cửa sổ rộng ~15% ảnh -> mây gợn làm cột dừng
    # sớm không thành sọc; đường chân trời vẫn chặn dưới
    win = max(9, int(0.15 * w)) | 1
    env = np.percentile(np.lib.stride_tricks.sliding_window_view(np.pad(end, win // 2, mode='edge'), win), 80, 1)
    if hy is not None:
        env = np.minimum(env, int((hy + 0.015) * h))
    end = np.median(np.lib.stride_tricks.sliding_window_view(np.pad(env, 4, mode='edge'), 9), 1)
    first = np.ones(w, bool)
    keep = ((idx[:, None] < end[None, :]) & first[None, :]).astype(np.uint8)
    keep[int(h * 0.92):] = 0
    if keep.mean() < 0.01:
        return np.zeros((H, W), np.float32)
    keep = cv2.morphologyEx(keep, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    m = keep.astype(np.float32)
    m = R.guided(Y, m, max(2, int(min(sm.shape[:2]) / 60)), 1e-3)
    m = np.clip(m, 0, 1)
    full = cv2.resize(m, (W, H), interpolation=cv2.INTER_LINEAR)
    Yf = R._luma1(img.astype(np.float32))
    full = R.guided(Yf, full, max(4, int(max(H, W) / 300)), 2e-3)
    return np.clip(full, 0, 1).astype(np.float32)


def _horizon(Y):
    """Hàng chân trời (0..1) trên ảnh xám nhỏ: hàng có nét ngang mạnh trải rộng nhất; không rõ -> None."""
    gy = np.abs(cv2.Sobel(cv2.GaussianBlur(Y, (0, 0), 1.5), cv2.CV_32F, 0, 1, ksize=3))
    cover = (gy > np.percentile(gy, 90)).mean(1)
    cover = np.convolve(cover, np.ones(3) / 3, 'same')
    h = len(cover)
    cover[:int(h * 0.08)] = 0
    cover[int(h * 0.95):] = 0
    y = int(np.argmax(cover))
    return (y / h) if cover[y] >= 0.45 else None


def sky(img, m, blue=0, cloud=0, exp=0):
    """blue / cloud / exp: -100..100. Chỉ tác động trong mask trời m."""
    if m is None or not m.any() or not (blue or cloud or exp):
        return img
    out = img.astype(np.float32)
    if exp:
        out = out * (2 ** (exp / 100 * 0.8))
    if cloud:
        Y = R._luma1(out)
        base = R.blur(Y, max(4.0, max(img.shape[:2]) / 120))
        d = (Y - base) * (cloud / 100 * 1.6)
        out = out + d[..., None]
    if blue:
        lab = cv2.cvtColor(np.clip(out, 0, 1), cv2.COLOR_RGB2LAB)
        bl = np.clip(-lab[..., 2] / 25, 0, 1)             # phần trời xanh: xanh sâu hơn; trời cam / hồng: đậm màu hơn
        k = blue / 100
        sat = 1 + 0.35 * k
        lab[..., 1] = lab[..., 1] * sat * (1 - 0.15 * k * bl)
        lab[..., 2] = lab[..., 2] * sat - k * 10 * bl
        lab[..., 0] = lab[..., 0] - k * 6 * bl            # xanh sâu hơn thì hơi tối lại cho tự nhiên
        out = cv2.cvtColor(lab, cv2.COLOR_LAB2RGB)
    out = np.clip(out, 0, 1)
    return (img + (out - img) * m[..., None]).astype(np.float32)


def hdr(imgs, progress=None):
    """imgs: list ảnh float RGB 0..1 cùng cỡ (các mức phơi sáng). Trả ảnh ghép float."""
    u8 = [(np.clip(a, 0, 1) * 255).astype(np.uint8) for a in imgs]
    if progress:
        progress('Đang căn khớp ảnh')
    try:
        cv2.createAlignMTB().process(u8, u8)
    except cv2.error:
        pass
    if progress:
        progress('Đang ghép phơi sáng')
    fused = cv2.createMergeMertens().process([a.astype(np.float32) / 255 for a in u8])
    lo, hi = np.percentile(fused, 0.05), np.percentile(fused, 99.95)
    return np.clip((fused - lo) / max(1e-4, hi - lo), 0, 1).astype(np.float32)
