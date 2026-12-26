"""Đóng Gói tăng tốc NVIDIA cho BePro (Windows).

Cách làm (máy có mạng, một lần):
  uv venv --python 3.12 goi_tam
  uv pip install --python goi_tam/Scripts/python.exe "onnxruntime-gpu[cuda,cudnn]==<cùng bản với onnxruntime-directml>"
  python tools/tao_goi_nvidia.py goi_tam  <thư mục ra>
Kết quả: <thư mục ra>/goi-nvidia (onnxruntime bản CUDA + thư viện NVIDIA cần thiết) và goi-nvidia.zip.
Người dùng giải nén thư mục goi-nvidia vào cạnh BePro.exe là xong."""
import glob
import os
import shutil
import sys

NEED = ('cublas', 'cudnn', 'cuda_runtime', 'cufft', 'curand', 'nvjitlink')   # cuda_nvrtc: không cần cho ONNX


def main(venv, out):
    sp = glob.glob(os.path.join(venv, 'Lib', 'site-packages'))[0]
    dst = os.path.join(out, 'goi-nvidia')
    if os.path.exists(dst):
        shutil.rmtree(dst)
    os.makedirs(dst)
    shutil.copytree(os.path.join(sp, 'onnxruntime'), os.path.join(dst, 'onnxruntime'),
                    ignore=shutil.ignore_patterns('__pycache__', 'tools', 'transformers', 'quantization', '*.pyi'))
    for n in NEED:
        src = os.path.join(sp, 'nvidia', n)
        if os.path.isdir(src):
            shutil.copytree(src, os.path.join(dst, 'nvidia', n), ignore=shutil.ignore_patterns('include', 'lib', '__pycache__'))
    with open(os.path.join(dst, 'DOC-TRUOC.txt'), 'w', encoding='utf-8') as fo:
        fo.write('Gói tăng tốc NVIDIA cho BePro. Giải nén cả thư mục goi-nvidia vào cạnh BePro.exe rồi mở lại BePro.\n'
                 'BeWe sẽ ghi "Tăng tốc: card NVIDIA (CUDA)". Cần driver NVIDIA mới. Xoá thư mục này để quay về như cũ.\n'
                 'Thành phần: onnxruntime-gpu (MIT, Microsoft), CUDA / cuDNN / cuBLAS (giấy phép NVIDIA, được phép kèm theo).\n')
    size = sum(os.path.getsize(f) for f in glob.glob(os.path.join(dst, '**', '*'), recursive=True) if os.path.isfile(f))
    print('goi-nvidia', round(size / 1e9, 2), 'GB')
    if '--zip' in sys.argv:
        shutil.make_archive(os.path.join(out, 'goi-nvidia'), 'zip', out, 'goi-nvidia')


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
