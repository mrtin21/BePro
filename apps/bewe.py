"""BeWe · ảnh động vật hoang dã (thuộc bộ BePro, phát triển bởi Lưu Thành Đạt).

- Khử nhiễu AI ảnh ISO cao (SCUNet, cùng model với BeSe), tái tạo nét lông / lông vũ, làm nét, cứu sáng.
- Phóng to 2× khi xuất (nội suy, chưa phải AI).
- Timelapse KHOÁ MẮT từ loạt ảnh chụp liên tục (engine/timelapse.py, công thức timelapse bói cá vlog chim tập 85):
  chấm mắt trên một hoặc vài ảnh → mắt đứng yên suốt video, bản ngang 4K + bản dọc 9:16, 12 ảnh / giây,
  khử nhiễu nlmeans, mỗi ảnh một tiếng màn trập thật.
"""
import json
import os

import numpy as np
import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout,
                               QWidget)

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from apps.khung import PhotoTool, dev_params, upscale   # noqa: E402
from engine import denoise_ai, develop, ffm             # noqa: E402
from engine.i18n import tr                              # noqa: E402

LIGHT = ['exposure', 'highlights', 'shadows', 'vibrance', 'sharpen', 'texture_g']
PER_SEC = [6, 8, 10, 12, 15, 24]
BIG = 600                                            # quá số ảnh này: phải chọn một đoạn (Video 1, 2…) mới dò / dựng


class BeWeWindow(PhotoTool):
    NAME = 'BeWe'
    CACHE_THUMBS = True          # ảnh nhỏ danh sách lưu vào bộ nhớ nạp ảnh (engine/bo_nho.py)

    def __init__(self):
        super().__init__()
        self.setWindowTitle(tr('BeWe · ảnh động vật hoang dã · phát triển bởi Lưu Thành Đạt') + ' · v' + __import__('engine.version', fromlist=['VERSION']).VERSION)
        self.canvas.clicked.connect(self.set_point)
        self._cancel = False

    def build_panel(self, root):
        self.anchors = {}                            # đường dẫn -> (x, y) 0..1: mắt con vật khách chấm tay
        self.track_pts = {}                          # đường dẫn -> (x, y) 0..1: mắt máy dò được (vòng vàng)
        self._dets = {}                              # đường dẫn -> khung con vật D-FINE (không nhận diện lại)
        self._smalls = {}                            # đường dẫn -> ảnh nhỏ 1400 px đã đọc (dò mắt không đọc lại)
        self.lost = []                               # đường dẫn các ảnh mất dấu ở lần dò gần nhất
        # chọn chế độ: Làm ảnh | Video timelapse
        top = QHBoxLayout()
        top.setSpacing(4)
        self.m_photo = QPushButton(tr('Làm ảnh'))
        self.m_tl = QPushButton(tr('Video timelapse'))
        self.m_photo.setToolTip(tr('Khử nhiễu, làm nét, chỉnh sáng rồi xuất ảnh.'))
        self.m_tl.setToolTip(tr('Loạt ảnh chụp liên tục -> video timelapse.'))
        grp = QButtonGroup(self)
        from engine import theme
        css = (f'QPushButton:checked {{ background: {theme.color(self.NAME, 1)}; color: #111; font-weight: 700; '
               f'border-color: {theme.color(self.NAME, 1)}; }}')
        for b in (self.m_photo, self.m_tl):
            b.setCheckable(True)
            b.setStyleSheet(css)
            b.setMinimumHeight(38)
            grp.addButton(b)
            top.addWidget(b)
        root.addLayout(top)
        self.pg_photo, self.pg_tl = QWidget(), QWidget()
        pv, tv = QVBoxLayout(self.pg_photo), QVBoxLayout(self.pg_tl)
        for l in (pv, tv):
            l.setContentsMargins(0, 0, 0, 0)
        root.addWidget(self.pg_photo)
        root.addWidget(self.pg_tl)

        # ----- trang Làm ảnh -----
        v = pv
        self.b_auto = self.button(v, '✦ BeWe · tự chỉnh, đồng bộ mọi ảnh', self.auto_all, accent=True,
                                  tip='Đo nhiễu (ISO), độ sáng của loạt ảnh rồi đặt khử nhiễu AI, nét, sáng CHUNG một bộ '
                                      'thông số cho mọi ảnh, để cả loạt đều màu đều nét. Xuất tất cả là áp cho cả loạt.')
        self.b_auto.setMinimumHeight(38)
        ha = QLabel(tr('Thông số bên dưới dùng chung cho mọi ảnh trong danh sách: chỉnh một lần, "Xuất tất cả" là '
                       'cả loạt giống nhau.'))
        ha.setObjectName('hint')
        ha.setWordWrap(True)
        v.addWidget(ha)
        self.section(v, 'Khử nhiễu và chi tiết')
        self.slider(v, 'ai_nr', 'Khử nhiễu AI', 0, 100, tip='Khử nhiễu ảnh ISO cao bằng AI, giữ lông và lông vũ.')
        self.slider(v, 'ai_detail', 'Tái tạo nét lông', 0, 100, tip='Làm rõ sợi lông, lông vũ, mắt sau khi khử nhiễu.')
        self.slider(v, 'sharpen', 'Làm nét', 0, 150)
        self.slider(v, 'texture_g', 'Tăng chi tiết (texture)', -100, 100)
        if not denoise_ai.available():
            lab = QLabel(tr('Thiếu model khử nhiễu AI trong thư mục models.'))
            lab.setObjectName('hint')
            v.addWidget(lab)
        self.section(v, 'Ánh sáng')
        self.slider(v, 'exposure', 'Phơi sáng', -100, 100)
        self.slider(v, 'highlights', 'Vùng sáng', -100, 100)
        self.slider(v, 'shadows', 'Vùng tối', -100, 100)
        self.slider(v, 'vibrance', 'Độ rực', -100, 100)
        v.addWidget(QLabel(tr('Phóng to khi xuất ảnh')))
        self.scale = QComboBox()
        for n in ('1× (giữ cỡ)', '2× (nội suy, chưa phải AI)'):
            self.scale.addItem(tr(n))
        v.addWidget(self.scale)

        # ----- trang Video timelapse -----
        v = tv
        self.section(v, 'Video timelapse')
        hint = QLabel(tr('Dùng cả danh sách ảnh, theo thứ tự tên file. Chỉ muốn một đoạn: Ctrl / Shift + bấm '
                         'để chọn các ảnh đó (Ctrl+A chọn hết).'))
        hint.setObjectName('hint')
        v.addWidget(hint)
        self._build_blocks(v)
        self.k_lock = QCheckBox(tr('Khoá mắt vào tâm ảnh'))
        self.k_lock.setToolTip(tr('Mắt con vật đứng yên giữa khung suốt video. Bỏ chọn: giữ nguyên khung ảnh gốc.'))
        self.k_lock.setChecked(True)
        v.addWidget(self.k_lock)
        self.lock_box = QWidget()
        lv = QVBoxLayout(self.lock_box)
        lv.setContentsMargins(0, 0, 0, 0)
        h2 = QLabel(tr('Bấm vào mắt con vật ở ẢNH ĐẦU, BeWe bám theo mắt qua cả loạt và hiện vòng vàng trên từng '
                       'ảnh. Ảnh nào vòng lệch thì bấm vào đúng mắt ở ảnh đó, BeWe tự dò lại. Chưa chấm thì máy '
                       'tự đoán mắt ở ảnh đầu.'))
        h2.setObjectName('hint')
        h2.setWordWrap(True)
        lv.addWidget(h2)
        self.button(lv, 'Bỏ điểm sửa ảnh này', self.clear_point)
        self.n_eye = QLabel('')
        self.n_eye.setObjectName('hint')
        self.n_eye.setWordWrap(True)
        lv.addWidget(self.n_eye)
        self.track_sum = QLabel('')                  # tổng kết dò: đã dò bao nhiêu / còn bao nhiêu cần chấm tay
        self.track_sum.setWordWrap(True)
        self.track_sum.hide()
        lv.addWidget(self.track_sum)
        self.button(lv, 'Dò thử (nhanh)', self.try_track,
                    tip='Máy tự tìm mắt và dò qua cả loạt trong vài giây, hiện điểm dò trên từng ảnh để anh xem, sửa.')
        self.b_next = self.button(lv, '→ Đến ảnh mất dấu tiếp theo', self.next_lost)
        self.b_next.setEnabled(False)
        self.zoom_auto = True                        # chưa kéo tay: dùng cỡ khung BeWe đề xuất
        self._zoom_sug = None
        self.slider(lv, 'tl_zoom', 'Cỡ khung quanh con vật (%)', 15, 100, 45,
                    tip='Phần trăm bề ngang ảnh gốc. Nhỏ: con vật to, cận. Lớn: thấy nhiều cảnh xung quanh.')
        self.sliders['tl_zoom'].s.sliderMoved.connect(lambda _: self._zoom_by_hand())
        self.sliders['tl_zoom'].name.mouseDoubleClickEvent = lambda e: self._zoom_back()
        self.zoom_hint = QLabel(tr('BeWe tự đề xuất cỡ khung khi dò mắt'))
        self.zoom_hint.setToolTip(tr('Cỡ đề xuất: con vật chiếm khoảng 1/4 bề ngang khung, và khung đủ nhỏ để mắt ít khi '
                                     'phải lệch tâm vì con vật chạm mép ảnh gốc. Chưa kéo tay thì Tạo timelapse '
                                     'tự dùng cỡ đề xuất.'))
        self.zoom_hint.setObjectName('hint')
        self.zoom_hint.setWordWrap(True)
        lv.addWidget(self.zoom_hint)
        self.k_fixed = QCheckBox(tr('Giữ cỡ khung cố định'))
        self.k_fixed.setToolTip(tr('Bỏ chọn: con vật sát mép thì BeWe zoom vào dần để mắt vẫn giữa khung, và khung co '
                                   'giãn theo cỡ con vật. Chọn: khung giữ nguyên cỡ, chỉ trượt theo con vật, '
                                   'hình thoáng hơn nhưng mắt có lúc lệch tâm.'))
        lv.addWidget(self.k_fixed)
        v.addWidget(self.lock_box)
        self.k_lock.toggled.connect(self.lock_box.setVisible)
        self.k_lock.toggled.connect(lambda _: (self._canvas_mode(), self._mark()))
        v.addWidget(QLabel(tr('Nhịp ảnh')))
        self.per = QComboBox()
        tip12 = tr('12 ảnh / giây: thông số cho thước phim đẹp, mượt nhất')
        for i, x in enumerate(PER_SEC):
            self.per.addItem(f'{x} ' + tr('ảnh / giây') + (' ' + tr('(đề xuất)') if x == 12 else ''))
            if x == 12:
                self.per.setItemData(i, tip12, Qt.ToolTipRole)
        self.per.setCurrentIndex(PER_SEC.index(12))
        self.per.setToolTip(tip12)
        v.addWidget(self.per)
        self.k_h = QCheckBox(tr('Bản ngang 16:9 (4K)'))
        self.k_v = QCheckBox(tr('Bản dọc 9:16 (1080×1920)'))
        self.k_dn = QCheckBox(tr('Khử nhiễu video'))
        self.k_snd = QCheckBox(tr('Tiếng màn trập mỗi ảnh'))
        self.k_edit = QCheckBox(tr('Khử nhiễu AI + chỉnh bên "Làm ảnh"'))
        self.k_edit.setToolTip(tr('Áp khử nhiễu AI, tái tạo nét lông, sáng, nét đã đặt ở chế độ Làm ảnh lên từng khung video.'))
        self.k_drop = QCheckBox(tr('Tự bỏ ảnh out nét / mất con vật'))
        self.k_drop.setToolTip(tr('Ảnh BeWe đo là out nét hoặc không thấy con vật được bỏ khỏi video để hình không khựng. '
                                  'Chỉ bỏ khi còn lại đủ nhiều ảnh (ít nhất một nửa).'))
        self.k_flick = QCheckBox(tr('Cân sáng giữa các ảnh (chống nhấp nháy)'))
        self.k_flick.setToolTip(tr('Ảnh chụp liên tục hay lệch sáng do mây hoặc máy tự đo sáng: BeWe cân lại theo các '
                                   'ảnh bên cạnh cho video mượt. Đổi sáng thật (bay vào bóng râm) vẫn giữ, chỉ chuyển dần.'))
        self.k_interp = QCheckBox(tr('Chèn khung giữa cho mượt hơn (thử nghiệm)'))
        self.k_interp.setToolTip(tr('Mô hình RIFE tạo khung chuyển tiếp giữa hai ảnh thay vì giữ nguyên ảnh: chuyển động '
                                    'mượt hơn, dựng lâu hơn. Ảnh cách xa nhau (cánh đập khác hẳn) có thể nhoè ở cánh.'))
        for k, on in ((self.k_h, True), (self.k_v, True), (self.k_dn, True), (self.k_drop, True), (self.k_flick, True),
                      (self.k_interp, False), (self.k_snd, True), (self.k_edit, False)):
            k.setChecked(on)
            v.addWidget(k)
        # tiếng màn trập: chọn kiểu + nghe thử (ngay dưới ô "Tiếng màn trập mỗi ảnh")
        from engine import timelapse as _tl
        self._shutters = _tl.shutters()
        row = QHBoxLayout()
        self.snd = QComboBox()
        for i in range(len(self._shutters)):
            self.snd.addItem(tr('Tiếng màn trập') + f' {i + 1}')
        row.addWidget(self.snd, 1)
        self.b_listen = QPushButton('▶ ' + tr('Nghe thử'))
        self.b_listen.setToolTip(tr('Nghe tiếng đã chọn theo nhịp ảnh / giây đang chọn'))
        self.b_listen.clicked.connect(self.listen_shutter)
        row.addWidget(self.b_listen)
        self.snd_box = QWidget()
        self.snd_box.setLayout(row)
        row.setContentsMargins(22, 0, 0, 0)
        v.insertWidget(v.indexOf(self.k_snd) + 1, self.snd_box)
        self.k_snd.toggled.connect(self.snd_box.setEnabled)
        self.snd.currentIndexChanged.connect(lambda _: self.listen_shutter())

        # logo + thông số máy ảnh trên video: hiện ngay trên ảnh đang xem để chỉnh vị trí, cỡ, độ mờ
        from engine import overlay as _ov
        from PySide6.QtWidgets import QPlainTextEdit
        self.k_logo = QCheckBox(tr('Chèn logo'))
        v.addWidget(self.k_logo)
        self.logo_box = QWidget()
        lb = QVBoxLayout(self.logo_box)
        lb.setContentsMargins(22, 0, 0, 0)
        lrow = QHBoxLayout()
        self.b_logo = QPushButton(tr('Chọn file logo…'))
        self.b_logo.setToolTip(tr('Nên dùng PNG nền trong suốt'))
        self.b_logo.clicked.connect(self.pick_logo)
        lrow.addWidget(self.b_logo, 1)
        lb.addLayout(lrow)
        prow = QHBoxLayout()
        prow.addWidget(QLabel(tr('Vị trí')))
        self.logo_pos = QComboBox()
        for x in _ov.POSITIONS:
            self.logo_pos.addItem(tr(x))
        prow.addWidget(self.logo_pos, 1)
        lb.addLayout(prow)
        self.slider(lb, 'logo_size', 'Cỡ logo (%)', 5, 40, 16)
        self.slider(lb, 'logo_op', 'Độ rõ logo (%)', 10, 100, 100)
        v.addWidget(self.logo_box)
        self.logo_path = ''

        self.k_info = QCheckBox(tr('Thông số máy ảnh + ống kính'))
        self.k_info.setToolTip(tr('Máy tự đọc từ ảnh: máy, ống kính, tiêu cự, khẩu, tốc, ISO. Anh duyệt và sửa trong ô.'))
        v.addWidget(self.k_info)
        self.info_box = QWidget()
        ib = QVBoxLayout(self.info_box)
        ib.setContentsMargins(22, 0, 0, 0)
        self.info_text = QPlainTextEdit()
        self.info_text.setPlaceholderText(tr('Máy ảnh · ống kính\nTiêu cự · khẩu · tốc · ISO'))
        self.info_text.setFixedHeight(62)
        self.info_text.setToolTip(tr('Sửa, xoá, viết lại tuỳ ý. Mỗi dòng một hàng chữ trên video.'))
        ib.addWidget(self.info_text)
        self.info_note = QLabel('')
        self.info_note.setObjectName('hint')
        self.info_note.setWordWrap(True)
        ib.addWidget(self.info_note)
        self.b_info_auto = QPushButton('↺ ' + tr('Tự đọc lại từ ảnh'))
        self.b_info_auto.setToolTip(tr('Bỏ chữ đã sửa, quay về tự đọc thông số từng ảnh'))
        self.b_info_auto.clicked.connect(lambda: self._info_auto(True))
        ib.addWidget(self.b_info_auto)
        irow = QHBoxLayout()
        irow.addWidget(QLabel(tr('Vị trí')))
        self.info_pos = QComboBox()
        for x in _ov.POSITIONS:
            self.info_pos.addItem(tr(x))
        self.info_pos.setCurrentIndex(1)
        irow.addWidget(self.info_pos, 1)
        ib.addLayout(irow)
        self.slider(ib, 'info_size', 'Cỡ chữ (%)', 50, 250, 100)
        self.slider(ib, 'info_op', 'Độ rõ chữ (%)', 10, 100, 90)
        v.addWidget(self.info_box)
        self.info_custom = False
        self._info_setting = False
        self.info_text.textChanged.connect(self._info_edited)
        for k, box in ((self.k_logo, self.logo_box), (self.k_info, self.info_box)):
            k.setChecked(False)
            box.setVisible(False)
            k.toggled.connect(box.setVisible)
            k.toggled.connect(lambda _: self.refresh())
        self.k_info.toggled.connect(lambda on: on and not self.info_text.toPlainText().strip() and self._info_auto(False))
        for c in (self.logo_pos, self.info_pos):
            c.currentIndexChanged.connect(lambda _: self.refresh())

        h3 = QLabel(tr('Ô cuối: mọi chỉnh đã đặt ở chế độ Làm ảnh được áp lên từng khung video. Đẹp hơn nhưng dựng lâu '
                       'hơn nhiều, nhất là bản 4K. Không tick thì video vẫn có khử nhiễu video thường.'))
        h3.setObjectName('hint')
        h3.setWordWrap(True)
        v.addWidget(h3)
        from engine import goi_nvidia
        st = goi_nvidia.status()
        if st:
            self.nv_lab = QLabel('⚡ ' + tr('Tăng tốc: card NVIDIA (CUDA)') if st == 'cuda' else
                                 tr('Gói tăng tốc NVIDIA đang bỏ qua vì driver card cũ: cập nhật driver NVIDIA rồi mở lại.')
                                 if st == 'driver' else
                                 tr('Tuỳ chọn: máy có card NVIDIA, tải thêm Gói tăng tốc NVIDIA thì nhận diện con vật nhanh gấp ~8 lần. Không tải vẫn dùng bình thường.'))
            self.nv_lab.setObjectName('hint')
            self.nv_lab.setWordWrap(True)
            v.addWidget(self.nv_lab)
            if st == 'can':
                self.button(v, 'Hướng dẫn cài Gói tăng tốc NVIDIA', self.nvidia_help)
        self.b_prev = self.button(v, '👁 Xem trước khung video', self.preview_frames,
                                  tip='Chạy thử khung cắt trên cả loạt ảnh trước khi xuất: nới / siết cỡ khung, '
                                      'xem bản ngang và bản dọc.')
        self.b_video = self.button(v, '▶ Tạo timelapse', self.make_video, accent=True)
        self.b_video.setMinimumHeight(40)
        self.b_stop = self.button(v, 'Dừng', self.stop_video)
        self.b_stop.setEnabled(False)

        self.m_photo.toggled.connect(lambda on: self.set_mode('tl' if not on else 'photo'))
        self.m_photo.setChecked(True)
        self.set_mode('photo')
        # lăn bánh xe chuột trên ô chọn (tiếng màn trập, nhịp ảnh…) KHÔNG đổi lựa chọn, chỉ cuộn bảng điều khiển;
        # muốn đổi thì bấm vào ô cho xổ danh sách rồi chọn
        from PySide6.QtWidgets import QAbstractSpinBox
        for w in self.pg_photo.findChildren(QComboBox) + self.pg_tl.findChildren(QComboBox) + \
                self.pg_tl.findChildren(QAbstractSpinBox):
            w.setFocusPolicy(Qt.StrongFocus)
            w.wheelEvent = lambda e: e.ignore()

    def nvidia_help(self):
        from PySide6.QtWidgets import QMessageBox
        from engine import goi_nvidia
        QMessageBox.information(self, 'BeWe', tr('Gói tăng tốc NVIDIA (tải riêng, khoảng 1,5 GB) dùng card NVIDIA để '
                                                 'nhận diện con vật, đo nét, khử nhiễu AI nhanh hơn nhiều lần.') + '\n\n' +
                                tr('1. Tải file goi-nvidia.zip ở trang phần mềm luuthanhdat.org.') + '\n' +
                                tr('2. Giải nén, đặt thư mục goi-nvidia cạnh phần mềm:') + '\n   ' + goi_nvidia.pack_dir() + '\n' +
                                tr('3. Mở lại BePro. Dòng "Tăng tốc: card NVIDIA (CUDA)" hiện ra là xong.') + '\n\n' +
                                tr('Không cần thì xoá thư mục goi-nvidia, phần mềm chạy như cũ.'))

    def set_mode(self, mode):
        tl = mode == 'tl'
        self.mode = mode
        self.pg_photo.setVisible(not tl)
        self.pg_tl.setVisible(tl)
        for b in (self.b_one, self.b_all):          # nút xuất ảnh chỉ thuộc chế độ Làm ảnh
            b.setVisible(not tl)
        self._canvas_mode()
        if tl and self.files:
            self.preload()
            self._auto_blocks()
        self._mark()
        self.refresh()

    def params(self):
        p = super().params()
        if getattr(self, 'mode', 'photo') == 'tl' and hasattr(self, 'k_info'):
            p['_ov'] = self._overlay_opt()
            p['_ov_path'] = self.cur_path() if self.files else ''
        p['scale'] = 2 if self.scale.currentIndex() == 1 else 1
        return p

    def listen_shutter(self):
        if not self._shutters:
            return
        try:
            import tempfile
            from engine import he_may, timelapse as _tl
            per = PER_SEC[self.per.currentIndex()]
            counts = np.array(_tl.frame_counts(8, per, 0, 0))
            out = os.path.join(tempfile.gettempdir(), 'bewe_nghe_thu.wav')
            _tl.click_track(counts, out, src=self._shutters[self.snd.currentIndex()])
            he_may.play_sound(out)
        except Exception as e:
            self.status.setText(tr('Không phát được tiếng: ') + str(e))

    def _overlay_opt(self):
        o = {}
        if self.k_logo.isChecked() and self.logo_path and os.path.exists(self.logo_path):
            o.update(logo=self.logo_path, logo_pos=self.logo_pos.currentIndex(),
                     logo_size=self.sliders['logo_size'].value(), logo_op=self.sliders['logo_op'].value())
        if self.k_info.isChecked():
            o.update(info=True, info_pos=self.info_pos.currentIndex(), info_size=self.sliders['info_size'].value(),
                     info_op=self.sliders['info_op'].value(),
                     info_text=self.info_text.toPlainText().splitlines() if self.info_custom else None)
        return o or None

    def _info_auto(self, reset):
        """Điền ô thông số bằng chữ máy đọc từ ảnh đang xem (reset: bỏ chữ khách đã sửa)."""
        from engine import overlay as _ov
        if reset:
            self.info_custom = False
        if self.info_custom:
            return
        p = self.cur_path() if self.files else None
        lines = _ov.info_lines(p) if p else []
        self._info_setting = True
        self.info_text.setPlainText('\n'.join(lines))
        self._info_setting = False
        self.info_note.setText(tr('Máy tự đọc từng ảnh (tốc, ISO… đổi theo ảnh). Sửa chữ trong ô thì dùng chữ đã sửa '
                                  'cho mọi ảnh.') if lines else tr('Ảnh này không có thông số máy. Anh gõ vào ô.'))
        self.refresh()

    def _info_edited(self):
        if self._info_setting:
            return
        self.info_custom = True
        self.info_note.setText(tr('Đang dùng chữ anh đã sửa cho mọi ảnh. Bấm "Tự đọc lại" để quay về tự đọc.'))
        self.refresh()

    def pick_logo(self):
        from PySide6.QtWidgets import QFileDialog
        p, _ = QFileDialog.getOpenFileName(self, tr('Chọn file logo'), os.path.dirname(self.logo_path or ''),
                                           'Logo (*.png *.jpg *.jpeg *.webp)')
        if p:
            self._set_logo(p)
            self.k_logo.setChecked(True)

    def _set_logo(self, p):
        self.logo_path = p
        self.b_logo.setText('🖼 ' + os.path.basename(p))
        self.b_logo.setToolTip(p)

    # ---------- nhớ lần mở trước (lưu trong máy: %LOCALAPPDATA%\\BePro\\bewe_lan_truoc.json, không ghi vào thư mục ảnh) ----------
    from engine.he_may import data_dir as _dd
    HIST = _dd('bewe_lan_truoc.json')      # Windows: %LOCALAPPDATA%\\BePro · Mac: ~/Library/Application Support/BePro

    def save_history(self):
        try:
            d = dict(files=list(self.files), cur=self.cur, mode=getattr(self, 'mode', 'photo'),
                     sliders={k: s.value() for k, s in self.sliders.items()}, zoom_auto=self.zoom_auto,
                     per=self.per.currentIndex(), scale=self.scale.currentIndex(),
                     checks={n: getattr(self, n).isChecked() for n in ('k_lock', 'k_h', 'k_v', 'k_dn', 'k_snd', 'k_edit', 'k_logo', 'k_info', 'k_fixed', 'k_drop', 'k_flick', 'k_interp')},
                     snd=self.snd.currentIndex(), logo=self.logo_path, logo_pos=self.logo_pos.currentIndex(),
                     info_pos=self.info_pos.currentIndex(),
                     info_text=self.info_text.toPlainText() if self.info_custom else None,
                     anchors={p: list(xy) for p, xy in self.anchors.items()})
            os.makedirs(os.path.dirname(self.HIST), exist_ok=True)
            tmp = self.HIST + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as fo:
                json.dump(d, fo, ensure_ascii=False)
            os.replace(tmp, self.HIST)
        except Exception:
            pass

    def load_history(self):
        try:
            with open(self.HIST, encoding='utf-8') as fi:
                d = json.load(fi)
        except Exception:
            return False
        files = [p for p in d.get('files', []) if os.path.isfile(p)]
        for k, v in d.get('sliders', {}).items():
            if k in self.sliders:
                self.sliders[k].set(v)
        self.zoom_auto = d.get('zoom_auto', True)
        for n, on in d.get('checks', {}).items():
            if hasattr(self, n):
                getattr(self, n).setChecked(bool(on))
        # nhịp ảnh không lấy theo lần trước: luôn mở ở 12 ảnh / giây (đề xuất)
        if 0 <= d.get('scale', -1) < self.scale.count():
            self.scale.setCurrentIndex(d['scale'])
        # tiếng màn trập không lấy theo lần trước: luôn mở ở Tiếng màn trập 1
        if d.get('logo') and os.path.exists(d['logo']):
            self._set_logo(d['logo'])
        for n in ('logo_pos', 'info_pos'):
            if 0 <= d.get(n, -1) < getattr(self, n).count():
                getattr(self, n).setCurrentIndex(d[n])
        if d.get('info_text') is not None:
            self.info_text.setPlainText(d['info_text'])   # textChanged -> info_custom = True
        have = set(files)
        self.anchors.update({p: tuple(xy) for p, xy in d.get('anchors', {}).items() if p in have})
        if d.get('mode') == 'tl':
            self.m_tl.setChecked(True)
        if files:
            self.add_paths(files)
            cur = d.get('cur', 0)
            if 0 <= cur < len(self.files):
                self.list.setCurrentRow(cur)
            self.status.setText(tr('Mở lại lần trước: ') + f'{len(files)} ' + tr('ảnh') +
                                (f' · {len(self.anchors)} ' + tr('điểm mắt đã chấm') if self.anchors else ''))
        return bool(files)

    def closeEvent(self, e):
        self.save_history()
        super().closeEvent(e)

    # ---------- chấm mắt ----------
    def _canvas_mode(self):
        on = getattr(self, 'mode', 'photo') == 'tl' and self.k_lock.isChecked()
        self.canvas.mode = 'point' if on else None   # chế độ timelapse: bấm lên ảnh = sửa điểm mắt

    def set_point(self, x, y):
        self.anchors[self.cur_path()] = (x, y)
        self.save_history()
        self._mark()
        if len(self.files) >= 2:                     # dò lại ngay, bám theo điểm anh vừa chấm
            from PySide6.QtCore import Qt, QTimer
            if not hasattr(self, '_retrack'):
                self._retrack = QTimer(self)
                self._retrack.setSingleShot(True)
                self._retrack.timeout.connect(self.try_track)
            self._retrack.start(400)

    def clear_point(self):
        self.anchors.pop(self.cur_path(), None)
        self._mark()

    def clear_all(self):
        self.anchors.clear()
        self.track_pts.clear()
        self._mark()

    def _mark(self):
        cur = self.cur_path()
        a = self.anchors.get(cur)
        show = getattr(self, 'mode', 'photo') == 'tl' and self.k_lock.isChecked()
        self.canvas.points = [a] if a and show else []
        g = self.track_pts.get(cur)
        self.canvas.ghost = [g] if g and show and not a else []
        self.canvas.update()
        n = len(self.anchors)
        if n:
            self.n_eye.setText(tr('Anh đã sửa điểm mắt trên ') + f'{n} ' + tr('ảnh'))
        elif self.track_pts:
            self.n_eye.setText(tr('Vòng vàng = mắt máy dò. Lệch thì bấm vào đúng mắt.'))
        else:
            self.n_eye.setText(tr('Bấm "Dò thử" để xem máy tìm mắt.'))

    def image_loaded(self):
        self._mark()
        if hasattr(self, 'k_info') and self.k_info.isChecked() and not self.info_custom:
            self._info_auto(False)

    def clear(self):
        super().clear()
        if hasattr(self, 'anchors'):
            self.anchors.clear()
            self.track_pts.clear()
            self.track_sum.hide()
            self._smalls.clear()
            self._dets.clear()
            self.blocks = []
            self.blk_sharp = {}
            self._sharp_gen = getattr(self, '_sharp_gen', 0) + 1
            self._blocks_key = None
            self.blk_list.clear()
            self._blk_rows = []
            self.blk_list.hide()
            self.b_batch.hide()
            self.blk_sum.setText('')

    def files_changed(self):
        if getattr(self, 'mode', 'photo') == 'tl':
            self.preload()
            self._auto_blocks()

    def _auto_blocks(self):
        """Từ 60 ảnh trở lên: tự tìm các đoạn chụp liên tục (chỉ đọc giờ chụp, nhanh) để hiện Video 1, 2, 3…"""
        if len(self.files) >= 60 and (self._blocks_key is None or self._blocks_key[0] != tuple(self.files)):
            self.find_blocks()

    # ---------- xử lý ảnh ----------
    def process(self, img, p, ctx, full=False, progress=None):
        out = img
        if p.get('ai_nr') or p.get('ai_detail'):
            out = denoise_ai.apply(out, {'ai_nr': p.get('ai_nr', 0), 'ai_detail': p.get('ai_detail', 0)}, keep=not full)
        dp = dev_params(**{k: p.get(k, 0) for k in LIGHT})
        if any(dp[k] for k in LIGHT):
            out = develop.apply(out, dp)
        if full and p.get('scale', 1) > 1:
            out = upscale(out, p['scale'])
        if not full and p.get('_ov'):              # chỉ ảnh xem trước: minh hoạ logo + thông số đúng chỗ sẽ in
            from engine import overlay as _ov
            out = _ov.apply_float(out, p['_ov'], p.get('_ov_path', ''))
        return out

    # ---------- ✦ BeWe: tự chỉnh chung cho cả loạt ----------
    def auto_all(self):
        if not self.files:
            self.status.setText(tr('Mở ảnh trước đã.'))
            return
        sel = self.selected_files()
        pool = sel if len(sel) >= 2 else self.files
        step = max(1, len(pool) // 6)
        sample = pool[::step][:6]                    # đo tối đa 6 ảnh rải đều cả loạt, lấy trung vị
        self.b_auto.setEnabled(False)

        def work(sig, files):
            from engine import autoedit, imageio as io
            rows = []
            for i, f in enumerate(files):
                sig.progress.emit(i, os.path.basename(f))
                img, _ = io.load(f, 1600)
                try:
                    iso = int(io.shot_info(f)[1].get('iso') or 0)
                except Exception:
                    iso = 0
                d, _ = autoedit._detail(img, {'_iso': iso}, None)
                Y = img @ np.float32([0.299, 0.587, 0.114])
                p5, p50, p995 = np.percentile(Y, [5, 50, 99.5])
                ev = float(np.clip(np.log2(0.40 / max(p50, 0.02)) / 3 * 100 * 0.4, -30, 30))   # nền tối của ảnh chim: sửa nhẹ tay
                nr = d.get('ai_nr', 0)
                if not nr and iso >= 1600 and denoise_ai.available():   # chim thú tele ISO cao: khử nhiễu AI giữ lông
                    nr = 35 if iso < 3200 else 55
                rows.append(dict(ai_nr=nr, ai_detail=25 if nr else (15 if d.get('nr_luma') else 0),
                                 sharpen=d.get('sharpen', 40), exposure=ev,
                                 highlights=-30 if p995 > 0.97 else -10, shadows=20 if p5 < 0.04 else 8,
                                 vibrance=12, texture_g=15, iso=iso))
            return {k: int(round(float(np.median([r[k] for r in rows])))) for k in rows[0]}

        def done(q):
            self.b_auto.setEnabled(True)
            self.busy.stop('auto')
            for k, v in q.items():
                if k in self.sliders:
                    self.sliders[k].set(v)
            self.refresh()
            self.status.setText(tr('✦ BeWe: đã đặt chung cho ') + f'{len(self.files)} ' + tr('ảnh') +
                                (f' · ISO ~{q["iso"]}' if q.get('iso') else '') +
                                f' · ' + tr('khử nhiễu AI') + f' {q["ai_nr"]} · ' + tr('nét') + f' {q["sharpen"]}')

        def fail(m):
            self.b_auto.setEnabled(True)
            self.busy.stop('auto')
            self.status.setText(tr('Tự chỉnh lỗi: ') + m.strip().splitlines()[-1])
        j = self.Job(work, sample)
        self.busy.start('auto', 'Đang đo loạt ảnh', len(sample))
        j.sig.progress.connect(lambda i, n: self.busy.step('auto', i + 1))
        j.sig.done.connect(done)
        j.sig.fail.connect(fail)
        self.pool.start(j)

    # ---------- timelapse ----------
    def _tl_files(self):
        """Chọn từ 2 ảnh trở lên (Ctrl / Shift + bấm, Ctrl+A) thì chỉ dùng các ảnh đó, không thì cả danh sách."""
        sel = self.selected_files()
        fs = sel if len(sel) >= 2 else self.files
        return sorted(fs, key=lambda f: os.path.basename(f).lower())

    def _too_big(self):
        """Loạt quá lớn mà chưa chọn đoạn: nhắc chọn một Video trong danh sách (không dò cả nghìn ảnh một lúc)."""
        if len(self._tl_files()) > BIG:
            self.status.setText(tr('Loạt quá lớn cho một video: bấm "Tìm các đoạn chụp liên tục" rồi chọn một Video '
                                   'trong danh sách, hoặc bấm "Tạo các video đã chọn".'))
            return True
        return False

    # ---------- tách loạt lớn thành nhiều video ----------
    def _build_blocks(self, v):
        from PySide6.QtWidgets import QDoubleSpinBox, QListWidget, QSpinBox
        self.blocks = []
        self._blocks_key = None
        self.section(v, 'Tách thành nhiều video')
        hb = QLabel(tr('Đổ cả thư mục vài nghìn ảnh chưa lọc vào cũng được: BeWe đọc giờ chụp, tìm các đoạn chụp liên '
                       'tục, mỗi đoạn là một video. Tick video muốn làm, bấm một dòng để xem và chỉnh đoạn đó.'))
        hb.setObjectName('hint')
        hb.setWordWrap(True)
        v.addWidget(hb)
        row = QHBoxLayout()
        row.addWidget(QLabel(tr('Mỗi video ít nhất')))
        self.min_frames = QSpinBox()
        self.min_frames.setRange(6, 2000)
        self.min_frames.setValue(24)
        self.min_frames.setSuffix(' ' + tr('ảnh'))
        self.min_frames.setToolTip(tr('Đoạn ngắn hơn số ảnh này thì bỏ qua (24 ảnh = 2 giây video ở 12 ảnh / giây).'))
        row.addWidget(self.min_frames)
        row.addStretch(1)
        v.addLayout(row)
        row = QHBoxLayout()
        row.addWidget(QLabel(tr('Sang đoạn mới khi nghỉ chụp quá')))
        self.gap_s = QDoubleSpinBox()
        self.gap_s.setRange(0, 600)
        self.gap_s.setDecimals(1)
        self.gap_s.setSingleStep(0.5)
        self.gap_s.setSpecialValueText(tr('Tự động'))
        self.gap_s.setSuffix(' ' + tr('giây'))
        self.gap_s.setValue(0)
        self.gap_s.setToolTip(tr('Tự động: BeWe tính theo nhịp chụp của loạt (chụp liên tục nhanh thì nhả nút quá khoảng '
                                 '1 giây là sang đoạn mới). Zoom ống kính giữa chừng cũng tách thành đoạn mới. '
                                 'Đặt số lớn hơn để gộp các loạt chụp gần nhau thành một video.'))
        row.addWidget(self.gap_s)
        row.addStretch(1)
        v.addLayout(row)
        self.b_find = self.button(v, '🔎 Tìm các đoạn chụp liên tục', self.find_blocks)
        self.blk_sum = QLabel('')
        self.blk_sum.setObjectName('hint')
        self.blk_sum.setWordWrap(True)
        v.addWidget(self.blk_sum)
        self.blk_list = QListWidget()
        self.blk_list.setMinimumHeight(160)
        self.blk_list.setMaximumHeight(300)
        self.blk_list.setSelectionMode(QListWidget.NoSelection)
        self.blk_list.setStyleSheet('QListWidget { padding: 2px; }')
        self._blk_rows = []                          # mỗi Video một dòng: (ô tích, chữ, khung dòng)
        v.addWidget(self.blk_list)
        row = QHBoxLayout()
        for t, on in (('Chọn hết', True), ('Bỏ hết', False)):
            b = QPushButton(tr(t))
            b.clicked.connect(lambda _=False, on=on: self._check_all(on))
            row.addWidget(b)
        v.addLayout(row)
        self.b_batch = self.button(v, '▶ Tạo các video đã chọn', self.make_batch,
                                   tip='Dựng lần lượt từng video đã tick, dùng các tuỳ chọn bên dưới (nhịp ảnh, bản '
                                       'ngang / dọc, tiếng, logo…). BeWe tự tìm mắt con vật ở từng video.')
        self.blk_list.hide()
        self.b_batch.hide()

    def find_blocks(self, auto=False):
        from engine import chia_doan
        if len(self.files) < 2 or getattr(self, '_finding', False):
            return
        self._finding = True
        files = list(self.files)
        mn, gap = self.min_frames.value(), self.gap_s.value()

        def work(sig, files):
            ts = self._times if getattr(self, '_times_for', None) == tuple(files) else \
                chia_doan.times(files, progress=lambda i, s: sig.progress.emit(i, s))
            return files, ts
        j = self.Job(work, files)
        self.busy.start('blk', 'Đang đọc giờ chụp', len(files))
        j.sig.progress.connect(lambda i, s: (self.busy.step('blk', i + 1), self.status.setText(tr('Đang đọc giờ chụp') +
                                                                                            f' {i + 1}/{len(files)}')))

        def done(r):
            self.busy.stop('blk')
            self._finding = False
            files, ts = r
            self._times, self._times_for = ts, tuple(files)
            self._blocks_key = (tuple(files), mn, gap)
            blocks, order = chia_doan.split(files, ts, mn, gap or None, focals=[chia_doan.focal(f) for f in files])
            self.blocks = [[files[order[k]] for k in range(a, b + 1)] for a, b in blocks]
            self.blk_sharp = {}
            self._fill_blocks()
            self._measure_sharp()
        j.sig.done.connect(done)
        j.sig.fail.connect(lambda m: (self.busy.stop('blk'), setattr(self, '_finding', False),
                                      self.status.setText(tr('Tìm đoạn lỗi: ') + m.strip().splitlines()[-1])))
        self.pool.start(j)

    ROW_CSS = ('QFrame#blkrow { border: 1px solid #3a3a3a; border-radius: 6px; background: %s; }'
               'QCheckBox::indicator { width: 22px; height: 22px; border: 2px solid #9a9a9a; border-radius: 4px;'
               ' background: #1c1c1c; }'
               'QCheckBox::indicator:checked { background: #2e9e44; border-color: #2e9e44; image: url(%s); }'
               'QCheckBox::indicator:hover { border-color: #ffffff; }')

    def _row_css(self, bg):
        tick = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'assets', 'tich.svg')
        return self.ROW_CSS % (bg, tick.replace('\\', '/'))

    def _fill_blocks(self, order=None):
        """Mỗi Video một dòng riêng: ô tích to ở đầu dòng (tích / bỏ đúng video đó), bấm vào chữ để mở đoạn ảnh."""
        from PySide6.QtWidgets import QFrame, QListWidgetItem
        keep = {i: r[0].isChecked() for i, r in enumerate(self._blk_rows) if r} if order is not None else {}
        self.blk_list.clear()
        self._blk_rows = [None] * len(self.blocks)
        self._blk_items = {}
        self._blk_order = list(order) if order is not None else list(range(len(self.blocks)))
        ps = PER_SEC[self.per.currentIndex()]
        for i in self._blk_order:
            fs = self.blocks[i]
            a = os.path.splitext(os.path.basename(fs[0]))[0]
            b = os.path.splitext(os.path.basename(fs[-1]))[0]
            sec = len(fs) / ps + 2.5
            base = f'<b>Video {i + 1}</b> · {a} → {b} · {len(fs)} ' + tr('ảnh') + f' · ~{sec:.0f} ' + tr('giây')
            row = QFrame()
            row.setObjectName('blkrow')
            row.setStyleSheet(self._row_css('#262626'))
            h = QHBoxLayout(row)
            h.setContentsMargins(8, 6, 8, 6)
            h.setSpacing(10)
            cb = QCheckBox(tr('Chọn'))
            cb.setChecked(keep.get(i, True))
            cb.setCursor(Qt.PointingHandCursor)
            cb.setToolTip(tr('Tích: làm video này khi bấm "Tạo các video đã chọn"'))
            cb.toggled.connect(lambda _: self._blocks_count())
            lab = QLabel(base)
            lab.setWordWrap(True)
            lab.setTextFormat(Qt.RichText)
            lab.setCursor(Qt.PointingHandCursor)
            lab.setToolTip(tr('Bấm để mở đoạn ảnh này: xem, dò mắt, xem trước khung') + '\n' + os.path.dirname(fs[0]))
            lab.mousePressEvent = lambda e, k=i: self._block_clicked(k)
            row.mousePressEvent = lambda e, k=i: self._block_clicked(k)
            h.addWidget(cb, 0, Qt.AlignTop)
            h.addWidget(lab, 1)
            it = QListWidgetItem()
            self.blk_list.addItem(it)
            self.blk_list.setItemWidget(it, row)
            it.setSizeHint(row.sizeHint())
            self._blk_rows[i] = (cb, lab, row, base)
            self._blk_items[i] = it
            self._sharp_row(i)
        n_in = sum(len(b) for b in self.blocks)
        if self.blocks:
            self.blk_sum.setText(tr('Tìm thấy ') + f'{len(self.blocks)} ' + tr('đoạn làm được video') +
                                 f' ({n_in}/{len(self.files)} ' + tr('ảnh') + '). ' +
                                 tr('Ảnh lẻ, đoạn quá ngắn được bỏ qua.'))
        else:
            self.blk_sum.setText(tr('Không tìm thấy đoạn chụp liên tục nào đủ dài. Thử giảm số ảnh tối thiểu hoặc '
                                    'tăng thời gian nghỉ.'))
        self.blk_list.setVisible(bool(self.blocks))
        self.b_batch.setVisible(bool(self.blocks))
        self._blocks_count()

    # ---------- độ nét từng chuỗi ----------
    def _measure_sharp(self):
        """Đo độ nét con vật ở từng ảnh của mọi chuỗi (chạy nền, chuỗi nào xong hiện cảnh báo ngay ở dòng đó)."""
        from engine import chia_doan, subject, bo_nho
        if not subject.available() or not self.blocks:
            return
        self._sharp_gen = getattr(self, '_sharp_gen', 0) + 1
        gen, blocks = self._sharp_gen, [list(b) for b in self.blocks]
        total = sum(len(b) for b in blocks)

        def work(sig, blocks):
            from concurrent.futures import ThreadPoolExecutor
            done = 0
            with ThreadPoolExecutor(4) as ex:
                for k, fs in enumerate(blocks):
                    if gen != self._sharp_gen:
                        return None
                    vals = []
                    for v in ex.map(chia_doan.sharpness, fs):
                        vals.append(v)
                        done += 1
                        if done % 10 == 0:
                            sig.progress.emit(done, '')
                    nb, nn, bad = chia_doan.blur_count(vals)
                    self.blk_sharp[k] = (nb, nn, [fs[i] for i in bad], len(fs))
                    sig.progress.emit(-1 - k, '')
                    if k % 5 == 4:                   # ghi bộ nhớ dần: tắt giữa chừng lần sau vẫn đỡ phải đo lại
                        bo_nho.save()
            bo_nho.save()
            return gen
        j = self.Job(work, blocks)
        self.busy.start('sharp', 'Đang đo độ nét từng ảnh', total)

        def prog(i, _):
            if gen != self._sharp_gen:
                return
            if i >= 0:
                self.busy.step('sharp', i)
            else:
                self._sharp_row(-1 - i)
        j.sig.progress.connect(prog)
        j.sig.done.connect(lambda g: (self.busy.stop('sharp'), g == self._sharp_gen and self._resort_blocks()))
        j.sig.fail.connect(lambda m: self.busy.stop('sharp'))
        self.pool.start(j)

    def _bad_frac(self, i):
        r = getattr(self, 'blk_sharp', {}).get(i)
        return (r[0] + r[1]) / max(1, r[3]) if r else 0.5

    def _resort_blocks(self):
        """Đo nét xong: video nét lên trên (xem trước, dựng trước), video out nhiều xuống dưới cùng."""
        from engine import chia_doan
        if not self.blocks:
            return
        warn = lambda i: bool(self.blk_sharp.get(i) and chia_doan.warn_level(*self.blk_sharp[i][:2], self.blk_sharp[i][3]))
        order = sorted(range(len(self.blocks)), key=lambda i: (warn(i), self._bad_frac(i), i))
        self._fill_blocks(order)
        nw = sum(warn(i) for i in order)
        self.blk_sum.setText(self.blk_sum.text().split(' · ')[0] + ' · ' +
                             tr('Đã xếp: video nét ở trên, video out nhiều ở dưới') +
                             (f' ({nw} ' + tr('video out nhiều') + ')' if nw else ''))

    def _sharp_row(self, k):
        r = getattr(self, 'blk_sharp', {}).get(k)
        if r is None or not (0 <= k < len(self._blk_rows)):
            return
        from engine import chia_doan
        cb, lab, row, base = self._blk_rows[k]
        nb, nn, bad, n = r
        if chia_doan.warn_level(nb, nn, n):
            msg = ('<br><span style="color:#ffb347">⚠ ' + tr('out nét') + f' {round(100 * (nb + nn) / max(1, n))}% · ' +
                   f'{nb + nn}/{n} ' + tr('ảnh out nét hoặc mất con vật, video có thể không đẹp') + '</span>')
        elif nb:
            msg = ' · <span style="color:#bbbbbb">' + f'{nb} ' + tr('ảnh out nét') + '</span>'
        else:
            msg = ' · <span style="color:#8fd46f">' + tr('nét đều') + '</span>'
        lab.setText(base + msg)
        it = getattr(self, '_blk_items', {}).get(k)
        if it is not None:
            it.setSizeHint(row.sizeHint())

    def _sharp_warning(self, files):
        """Chuỗi đang làm trùng một Video đã đo nét và có nhiều ảnh out nét -> câu cảnh báo, không thì ''."""
        from engine import chia_doan
        fset = set(files)
        for k, fs in enumerate(getattr(self, 'blocks', [])):
            r = getattr(self, 'blk_sharp', {}).get(k)
            if r and set(fs) == fset and chia_doan.warn_level(r[0], r[1], r[3]):
                return (f'Video {k + 1}: ' + tr('chuỗi có ') + f'{r[0] + r[1]}/{r[3]} ' +
                        tr('ảnh out nét hoặc mất con vật, video có thể không đẹp.'))
        return ''

    def _confirm_blur(self, lines):
        """Hỏi trước khi dựng khi có chuỗi nhiều ảnh out nét. True = vẫn làm."""
        if not lines:
            return True
        from PySide6.QtWidgets import QMessageBox
        m = QMessageBox(self)
        m.setWindowTitle('BeWe')
        m.setIcon(QMessageBox.Warning)
        m.setText('\n'.join(lines) + '\n\n' + tr('Vẫn tạo video?'))
        b_ok = m.addButton(tr('Vẫn tạo'), QMessageBox.AcceptRole)
        m.addButton(tr('Hủy'), QMessageBox.RejectRole)
        m.exec()
        return m.clickedButton() is b_ok

    def _blocks_count(self):
        n = sum(r[0].isChecked() for r in self._blk_rows if r)
        self.b_batch.setText(tr('▶ Tạo các video đã chọn') + f' ({n})')
        self.b_batch.setEnabled(n > 0)

    def _check_all(self, on):
        for r in self._blk_rows:
            if r:
                r[0].setChecked(on)

    def _block_clicked(self, k):
        """Bấm vào chữ một dòng: chọn đúng các ảnh của video đó trong danh sách ảnh (Dò thử, Xem trước, Tạo timelapse
        làm trên đoạn này) và nhảy tới ảnh đầu. Dòng đang mở được tô sáng."""
        from PySide6.QtCore import QItemSelection, QItemSelectionModel
        if not (0 <= k < len(self.blocks)):
            return
        for j, r in enumerate(self._blk_rows):
            if r:
                r[2].setStyleSheet(self._row_css('#34452c' if j == k else '#262626'))
        rows = sorted(self.files.index(f) for f in self.blocks[k] if f in self.files)
        if not rows:
            return
        self.list.blockSignals(True)
        self.list.setCurrentRow(rows[0])
        self.list.blockSignals(False)
        sm = self.list.selectionModel()
        sel = QItemSelection()
        # gom các hàng liền nhau thành khoảng (chọn nhanh với đoạn dài)
        start = prev = rows[0]
        for r in rows[1:] + [None]:
            if r is not None and r == prev + 1:
                prev = r
                continue
            sel.select(self.list.model().index(start, 0), self.list.model().index(prev, 0))
            if r is not None:
                start = prev = r
        sm.select(sel, QItemSelectionModel.ClearAndSelect)
        self.select(rows[0])
        self.list.scrollToItem(self.list.item(rows[0]))
        self.track_sum.hide()
        self.status.setText(f'Video {k + 1}: {len(rows)} ' + tr('ảnh') + ' · ' +
                            tr('Dò thử, Xem trước, Tạo timelapse sẽ làm trên đoạn này.'))
        w = self._sharp_warning(self.blocks[k])
        if w:
            self.status.setText('⚠ ' + w)
        self.preload()

    def make_batch(self):
        """Dựng lần lượt các video đã tick, mỗi video một lượt build (dùng chung tuỳ chọn bên dưới)."""
        if getattr(self, '_review', None):           # đang duyệt dở: không mở lượt duyệt thứ hai
            return
        self.save_history()
        order = getattr(self, '_blk_order', range(len(self._blk_rows)))
        todo = [(i, self.blocks[i]) for i in order                       # video nét trước, out nhiều sau
                if i < len(self._blk_rows) and self._blk_rows[i] and self._blk_rows[i][0].isChecked()]
        if not todo:
            return
        if not ffm.available():
            self.status.setText(tr('Không tìm thấy ffmpeg để ghi video.'))
            return
        if not (self.k_h.isChecked() or self.k_v.isChecked()):
            self.status.setText(tr('Chọn ít nhất một bản: ngang hoặc dọc.'))
            return
        from engine import timelapse
        bad = [(i, self._bad_frac(i)) for i, fs in todo if self._sharp_warning(fs)]
        if bad:
            ans = self._ask_blurry(bad)
            if ans is None:
                return
            if ans == 'skip':
                todo = [(i, fs) for i, fs in todo if i not in dict(bad)]
                if not todo:
                    return
        todo = [(i, self._drop_bad(fs)) for i, fs in todo]
        # cửa sổ Duyệt các video: danh sách bên trái, xem trước + cỡ khung bên phải; duyệt xong mới dựng
        from apps.duyet_video import DuyetVideo
        items = []
        for i, fs in todo:
            html = self._blk_rows[i][1].text() if i < len(self._blk_rows) else f'Video {i + 1}'
            items.append((i, sorted(fs, key=lambda f: os.path.basename(f).lower()), html))
        opts = dict(nout=int(self.k_h.isChecked()) + int(self.k_v.isChecked()), interp=self.k_interp.isChecked(),
                    lock=self.k_lock.isChecked(), per_sec=PER_SEC[self.per.currentIndex()],
                    want_h=self.k_h.isChecked(), want_v=self.k_v.isChecked(),
                    zoom_pct=self.sliders['tl_zoom'].value(), zoom_auto=self.zoom_auto, fixed=self.k_fixed.isChecked())
        self._review = True
        d = DuyetVideo(self, items, self._plan_job, opts)
        ok = d.exec()
        plans = d.result_plans() if ok else {}
        self._review = None
        if not ok:
            self.status.setText(tr('Đã hủy, chưa dựng video nào.'))
            return
        todo = [(i, fs) for i, fs in todo if i in plans]
        cut = []                                      # chặn đầu / cuối trong cửa sổ duyệt: chỉ dựng đoạn giữa hai mốc
        for i, fs in todo:
            t = plans[i].get('trim')
            fs = sorted(fs, key=lambda f: os.path.basename(f).lower())
            cut.append((i, fs[t[0]:t[1] + 1] if t else fs))
        self._run_batch(cut, plans)

    def _ask_blurry(self, bad):
        """Các video out nhiều đã tick: báo tỉ lệ out từng video, hỏi dựng cả hay bỏ. Trả 'all', 'skip' hoặc None."""
        from PySide6.QtWidgets import QMessageBox
        m = QMessageBox(self)
        m.setWindowTitle('BeWe')
        m.setIcon(QMessageBox.Warning)
        lines = [f'Video {i + 1}: ' + tr('out nét') + f' {round(100 * f)}%' for i, f in bad]
        m.setText(tr('Các video này có nhiều ảnh out nét hoặc mất con vật, video có thể không đẹp:') + '\n\n' +
                  '\n'.join(lines) + '\n\n' + tr('Bạn có muốn dựng các video này không?') + '\n' +
                  tr('(Video nét được dựng trước, video out nhiều dựng sau cùng.)'))
        b_all = m.addButton(tr('Dựng cả'), QMessageBox.AcceptRole)
        b_skip = m.addButton(tr('Bỏ các video out nhiều'), QMessageBox.DestructiveRole)
        m.addButton(tr('Hủy'), QMessageBox.RejectRole)
        m.exec()
        c = m.clickedButton()
        return 'all' if c is b_all else 'skip' if c is b_skip else None

    def _drop_bad(self, files):
        """Tự bỏ ảnh out nét / mất con vật (đã đo) khỏi video, nếu còn lại ít nhất một nửa và 12 ảnh."""
        if not self.k_drop.isChecked():
            return list(files)
        bad = set()
        for r in getattr(self, 'blk_sharp', {}).values():
            bad.update(r[2])
        keep = [f for f in files if f not in bad or f in self.anchors]     # ảnh khách chấm mắt luôn giữ
        return keep if len(keep) >= max(12, len(files) / 2) and len(keep) < len(files) else list(files)

    def _plan_job(self, files, done, fail):
        """Dò mắt một đoạn ảnh chạy nền (cho cửa sổ Duyệt các video). done((eye, lost, small, z, B)), fail(msg)."""
        from engine import timelapse
        lock = self.k_lock.isChecked()
        anc = {p: xy for p, xy in self.anchors.items() if p in set(files)} if lock else {}

        def work(sig, files, anchors):
            dets = {}                                # khung con vật riêng của đoạn này (không lẫn đoạn khác)
            dets.update({f: self._dets[f] for f in files if f in self._dets})
            eye, lost, small, anc2 = timelapse.plan(files, anchors, cache={}, auto=lock, det_cache=dets)
            if small is None:
                raise RuntimeError(tr('Không đọc được ảnh'))
            for f in files:
                if f in dets:
                    self._dets[f] = dets[f]
            B = dets.get('_khung_con_vat') if lock else None
            src_w = timelapse.src_width(files[0], small[0].shape)
            z = timelapse.suggest_zoom(small, eye, sorted(anc2), B, src_w, self.k_h.isChecked(),
                                       self.k_v.isChecked()) if (lock and anc2) else None
            return eye, lost, small, z, B, src_w
        j = self.Job(work, files, anc)
        self.busy.start('prev', 'Đang dò ảnh', 0)
        j.sig.done.connect(lambda r: (self.busy.stop('prev'), done(r)))
        j.sig.fail.connect(lambda m: (self.busy.stop('prev'), fail(m)))
        self.pool.start(j)

    # ---------- hàng chờ dựng (chạy nền, tắt phần mềm thì lần sau dựng tiếp) ----------
    QUEUE = __import__('engine.he_may', fromlist=['data_dir']).data_dir('bewe_hang_cho.json')

    def _save_queue(self):
        try:
            items = [dict(i=it['i'], files=it['files'], plan=it['plan'], anchors=it['anchors'],
                          kw={k: v for k, v in kw.items() if k != 'edit'}) for it, kw in list(self._queue)]
            if not items:
                if os.path.exists(self.QUEUE):
                    os.remove(self.QUEUE)
                return
            os.makedirs(os.path.dirname(self.QUEUE), exist_ok=True)
            with open(self.QUEUE + '.tmp', 'w', encoding='utf-8') as fo:
                json.dump(items, fo, ensure_ascii=False)
            os.replace(self.QUEUE + '.tmp', self.QUEUE)
        except Exception:
            pass

    def resume_queue(self):
        """Mở phần mềm: lần trước còn video trong hàng chờ chưa dựng xong thì hỏi dựng tiếp."""
        from PySide6.QtWidgets import QMessageBox
        try:
            with open(self.QUEUE, encoding='utf-8') as fi:
                items = [x for x in json.load(fi) if x.get('files') and all(os.path.isfile(f) for f in x['files'])]
        except Exception:
            return
        last = {}                                     # cùng một video xếp nhiều lần: giữ lần bấm sau cùng
        for x in items:
            last[(x['i'], x['files'][0])] = x
        items = list(last.values())
        if not items:
            return
        m = QMessageBox(self)
        m.setWindowTitle('BeWe')
        m.setText(tr('Lần trước còn ') + f'{len(items)} ' + tr('video trong hàng chờ chưa dựng xong.') + '\n' +
                  tr('Dựng tiếp không?'))
        b_yes = m.addButton(tr('Dựng tiếp'), QMessageBox.AcceptRole)
        m.addButton(tr('Bỏ hàng chờ'), QMessageBox.RejectRole)
        m.exec()
        if m.clickedButton() is not b_yes:
            self._queue = []
            self._save_queue()
            return
        self._queue = [(dict(i=x['i'], files=x['files'], plan=x.get('plan', {}),
                             anchors={p: tuple(v) for p, v in x.get('anchors', {}).items()}),
                        dict(x['kw'], edit=None)) for x in items]
        self._start_queue()

    def _run_batch(self, todo, plans):
        kw = self._video_kw()
        lock = self.k_lock.isChecked()
        anchors = dict(self.anchors) if lock else {}
        new = [(dict(i=i, files=list(fs), plan=plans.get(i, {}),
                     anchors={p: list(xy) for p, xy in anchors.items() if p in set(fs)}), kw) for i, fs in todo]
        if not hasattr(self, '_queue'):
            self._queue = []
        busy = 1 if getattr(self, '_queue_on', False) else 0       # video đầu hàng chờ đang dựng: không đụng
        for it, k in new:                             # bấm dựng lại cùng video: thay bản đang chờ, không dựng hai lần
            same = [j for j in range(busy, len(self._queue)) if self._queue[j][0]['i'] == it['i'] and
                    self._queue[j][0]['files'][:1] == it['files'][:1]]
            if same:
                self._queue[same[0]] = (it, k)
            else:
                self._queue.append((it, k))
        self._save_queue()
        if getattr(self, '_queue_on', False):        # đang dựng: thêm vào hàng chờ, làm sau
            self.status.setText(tr('Đã thêm ') + f'{len(new)} ' + tr('video vào hàng chờ') +
                                f' · ' + tr('còn') + f' {len(self._queue)} ' + tr('video chờ dựng'))
            return
        self._start_queue()

    def _start_queue(self):
        from engine import timelapse
        self._cancel = False
        self._queue_on = True
        self._queue_done = 0
        for b in (self.b_video, self.b_prev):
            b.setEnabled(False)
        self.b_stop.setEnabled(True)

        def work(sig):
            outs = []
            while self._queue and not self._cancel:
                it, kw = self._queue[0]
                fs = sorted(it['files'], key=lambda f: os.path.basename(f).lower())
                first = os.path.splitext(os.path.basename(fs[0]))[0]
                last = os.path.splitext(os.path.basename(fs[-1]))[0]
                d = os.path.join(os.path.dirname(fs[0]), 'BeWe')
                os.makedirs(d, exist_ok=True)
                head = f'Video {it["i"] + 1} (' + tr('còn') + f' {len(self._queue)}) · '
                kwi = dict(kw, **{k: v for k, v in it['plan'].items() if k in ('zoom', 'fixed', 'edge')})           # cỡ khung, giữ cỡ cố định đã duyệt cho riêng video này
                o, _ = timelapse.build(fs, {p: tuple(v) for p, v in it['anchors'].items()},
                                       os.path.join(d, f'{first}_den_{last}'),
                                       progress=lambda j, s: sig.progress.emit(j, head + tr(s)),
                                       cancel=lambda: self._cancel, cache={}, det_cache=self._dets, **kwi)
                if self._cancel:
                    break
                outs += o
                if self._queue:
                    self._queue.pop(0)
                self._save_queue()
                sig.progress.emit(-1, head + tr('xong'))
            return outs
        j = self.Job(work)
        self.busy.start('video', 'Đang dựng timelapse', 0)
        j.sig.progress.connect(lambda i, s: (self.busy.step('video', 0, s, 0), self.status.setText(s)))
        j.sig.done.connect(self._batch_done)
        j.sig.fail.connect(self._video_fail)
        self.pool.start(j)

    def _batch_done(self, outs):
        self.busy.stop('video')
        self._queue_on = False
        for b in (self.b_video, self.b_batch, self.b_prev):
            b.setEnabled(True)
        self.b_stop.setEnabled(False)
        if not outs:
            self.status.setText(tr('Đã dừng.'))
            return
        self.status.setText(tr('Đã tạo ') + f'{len(outs)} ' + tr('file video') + tr(' (thư mục BeWe)') +
                            (' · ' + tr('đã dừng giữa chừng') if self._cancel else ''))
        self._open_result(outs[0])

    def _zoom_by_hand(self):
        self.zoom_auto = False
        if self._zoom_sug:
            self.zoom_hint.setText(tr('Đang tự chọn · đề xuất ') + f'{self._zoom_sug}%' + tr(' (bấm đúp tên thanh)'))

    def _zoom_back(self):
        self.zoom_auto = True
        if self._zoom_sug:
            self.sliders['tl_zoom'].set(self._zoom_sug)
            self._show_sug()

    def _show_sug(self):
        self.zoom_hint.setText(tr('Đề xuất ') + f'{self._zoom_sug}%' + tr(' · nhỏ hơn: cận, lớn hơn: rộng'))

    def set_suggest(self, z):
        self._zoom_sug = int(round(z * 100))
        if self.zoom_auto:
            self.sliders['tl_zoom'].set(self._zoom_sug)
            self._show_sug()
        else:
            self._zoom_by_hand()

    def preload(self):
        """Đọc sẵn ảnh nhỏ cho timelapse ở chế độ nền, để Dò thử / Tạo timelapse không phải đọc lại."""
        from engine import timelapse
        pool = self.files
        if len(pool) > BIG:                          # vài nghìn ảnh: chỉ đọc sẵn đoạn đang chọn
            sel = self.selected_files()
            pool = sel if 2 <= len(sel) <= BIG else []
            keep = set(pool)
            for f in [f for f in self._smalls if f not in keep]:
                del self._smalls[f]                  # bỏ ảnh nhỏ của đoạn cũ cho nhẹ RAM
        files = [f for f in pool if f not in self._smalls]
        if not files or getattr(self, '_preloading', False):
            return
        self._preloading = True
        n = len(files)
        self.busy.start('pre', 'Chuẩn bị ảnh cho timelapse', n * 2)

        def work(sig, files):
            timelapse.load_small(files, progress=lambda i, s: sig.progress.emit(i, s), cache=self._smalls)
            from engine import subject
            if subject.available():                  # nhận diện sẵn con vật trong lúc anh xem ảnh
                for i, f in enumerate(files):
                    if f in self._smalls and f not in self._dets:
                        self._dets[f] = subject.detect(self._smalls[f])
                    sig.progress.emit(len(files) + i, '')
            return True

        def end(_=None):
            self._preloading = False
            self.busy.stop('pre')
        j = self.Job(work, files)
        j.sig.progress.connect(lambda i, s: self.busy.step('pre', i + 1))
        j.sig.done.connect(end)
        j.sig.fail.connect(end)
        self.pool.start(j)

    def try_track(self):
        if len(self.files) < 2:
            self.status.setText(tr('Cần ít nhất 2 ảnh trong danh sách để tạo timelapse.'))
            return
        if self._too_big():
            return
        if getattr(self, '_tracking', False):        # đang dò: dò lại sau khi xong lượt này
            self._track_again = True
            return
        self._tracking, self._track_again = True, False
        from engine import timelapse
        files = self._tl_files()

        def work(sig, files, anchors):
            eye, lost, small, anc = timelapse.plan(files, anchors, progress=lambda i, s: sig.progress.emit(i, s),
                                                   cache=self._smalls, det_cache=self._dets)
            z = timelapse.suggest_zoom(small, eye, sorted(anc), self._dets.get('_khung_con_vat'),
                                       timelapse.src_width(files[0], small[0].shape),
                                       self.k_h.isChecked(), self.k_v.isChecked()) if anc else None
            sh, sw = small[0].shape[:2]
            pts = {f: (float(eye[i][0] / sw), float(eye[i][1] / sh)) for i, f in enumerate(files)} if anc else {}
            return files, lost, z, pts
        j = self.Job(work, files, dict(self.anchors))
        n = len(files)
        self.busy.start('track', 'Đang dò ảnh', n)
        self._track_warn = self._sharp_warning(files)
        j.sig.progress.connect(lambda i, s: (self.busy.step('track', i + 1, s, n if ('dò ảnh' in s or 'con vật' in s or 'mắt chim' in s) else 0),
                                             self.status.setText(tr(s))))
        j.sig.done.connect(lambda r: (self.busy.stop('track'), self._tracked(r)))
        j.sig.fail.connect(lambda m: (self.busy.stop('track'), setattr(self, '_tracking', False),
                                      self.status.setText(tr('Dò mắt lỗi: ') + m.strip().splitlines()[-1])))
        self.pool.start(j)

    def _tracked(self, res):
        from engine import timelapse
        files, lost, z, pts = res
        self._tracking = False
        if self._track_again:
            self.try_track()
        if z:
            self.set_suggest(z)
        self.track_pts = pts
        self._mark()
        self.lost = [files[i] for i in lost]
        self.b_next.setEnabled(bool(lost))
        n, k = len(files), len(lost)
        box = 'border-radius:6px; padding:6px 8px; font-weight:600; color:#fff; background:%s'
        if not pts:
            self.track_sum.setText(tr('Chưa dò được ảnh nào: bấm vào mắt con vật trên một ảnh rồi Dò thử lại.'))
            self.track_sum.setStyleSheet(box % '#b8442f')
            self.status.setText(tr('Không tìm thấy mắt: hãy bấm vào mắt con vật trên một ảnh rồi Dò thử lại.'))
        elif not k:
            self.track_sum.setText('✓ ' + tr('Đã dò được ') + f'{n}/{n} ' + tr('ảnh. Bấm ▶ Tạo timelapse.'))
            self.track_sum.setStyleSheet(box % '#2e7d4f')
            self.status.setText(tr('Đã dò được ') + f'{n}/{n} ' + tr('ảnh'))
        else:
            self.track_sum.setText(tr('Đã dò được ') + f'{n - k}/{n} ' + tr('ảnh') + ' · ' + tr('còn ') + f'{k} ' +
                                   tr('ảnh máy không dò được, cần chấm tay: ') + timelapse.ranges(lost) + '\n' +
                                   tr('Bấm "→ Đến ảnh mất dấu" rồi bấm vào mắt con vật.'))
            self.track_sum.setStyleSheet(box % '#c27a12')
            self.status.setText(tr('Đã dò được ') + f'{n - k}/{n} ' + tr('ảnh · còn ') + f'{k} ' + tr('ảnh cần chấm tay'))
        w = getattr(self, '_track_warn', '')
        if w:
            self.track_sum.setText(self.track_sum.text() + '\n⚠ ' + w)
            self.status.setText('⚠ ' + w)
        self.track_sum.show()

    def preview_frames(self):
        """Dò mắt (dùng lại ảnh nhỏ + nhận diện đã có) rồi mở cửa sổ chạy thử khung cắt."""
        if len(self.files) < 2:
            self.status.setText(tr('Cần ít nhất 2 ảnh trong danh sách để tạo timelapse.'))
            return
        if getattr(self, '_previewing', False) or self._too_big():
            return
        self._previewing = True
        from engine import timelapse
        files = self._tl_files()
        lock = self.k_lock.isChecked()

        def work(sig, files, anchors):
            eye, lost, small, anc = timelapse.plan(files, anchors, progress=lambda i, s: sig.progress.emit(i, s),
                                                   cancel=None, cache=self._smalls, auto=lock, det_cache=self._dets)
            if small is None:
                raise RuntimeError(tr('Không đọc được ảnh'))
            src_w = timelapse.src_width(files[0], small[0].shape)
            z = timelapse.suggest_zoom(small, eye, sorted(anc), self._dets.get('_khung_con_vat'), src_w,
                                       self.k_h.isChecked(), self.k_v.isChecked()) if (lock and anc) else None
            return files, eye, lost, small, z, src_w
        j = self.Job(work, files, dict(self.anchors) if lock else {})
        n = len(files)
        self.busy.start('prev', 'Đang dò ảnh', n)
        j.sig.progress.connect(lambda i, s: (self.busy.step('prev', i + 1, s, n if ('dò ảnh' in s or 'con vật' in s or 'mắt chim' in s) else 0),
                                             self.status.setText(tr(s))))
        j.sig.done.connect(lambda r: (self.busy.stop('prev'), self._open_preview(r)))
        j.sig.fail.connect(lambda m: (self.busy.stop('prev'), setattr(self, '_previewing', False),
                                      self.status.setText(tr('Xem trước lỗi: ') + m.strip().splitlines()[-1])))
        self.pool.start(j)

    def _open_preview(self, res):
        from apps.xem_truoc import XemTruoc
        files, eye, lost, small, z, src_w = res
        self._previewing = False
        lock = self.k_lock.isChecked()
        if z:
            self.set_suggest(z)
        sug = int(round(z * 100)) if z else self._zoom_sug
        cur = self.sliders['tl_zoom'].value()
        B = self._dets.get('_khung_con_vat') if lock else None
        d = XemTruoc(self, small, eye, lost, B, lock, cur, sug, self.k_fixed.isChecked(),
                     PER_SEC[self.per.currentIndex()], self.k_h.isChecked(), self.k_v.isChecked(), src_w=src_w,
                     edge=getattr(self, '_edge', True))
        self.status.setText(tr('Xem trước: kéo cỡ khung, bấm ▶ để chạy thử, rồi bấm Dùng khung này.'))
        if d.exec():
            self.k_fixed.setChecked(d.fixed())
            self._edge = d.edge()
            if lock:
                self.sliders['tl_zoom'].set(d.zoom_pct())
                if sug and d.zoom_pct() == sug:
                    self.zoom_auto = True
                    self._show_sug()
                else:
                    self._zoom_by_hand()
            self.status.setText(tr('Đã chọn khung: ') + f'{d.zoom_pct()}%' +
                                (' · ' + tr('giữ cỡ khung cố định') if d.fixed() else '') + tr('. Bấm ▶ Tạo timelapse.'))

    def next_lost(self):
        if not self.lost:
            return
        cur = self.cur_path()
        files = self._tl_files()
        pos = files.index(cur) if cur in files else -1
        after = [p for p in self.lost if files.index(p) > pos]
        target = (after or self.lost)[0]
        if target in self.files:
            self.list.setCurrentRow(self.files.index(target))

    def make_video(self):
        self.save_history()
        if len(self.files) < 2:
            self.status.setText(tr('Cần ít nhất 2 ảnh trong danh sách để tạo timelapse.'))
            return
        if not ffm.available():
            self.status.setText(tr('Không tìm thấy ffmpeg để ghi video.'))
            return
        if not (self.k_h.isChecked() or self.k_v.isChecked()):
            self.status.setText(tr('Chọn ít nhất một bản: ngang hoặc dọc.'))
            return
        if self._too_big():
            return
        from engine import timelapse
        files = self._tl_files()
        w = self._sharp_warning(files)
        if not self._confirm_blur([w] if w else []):
            return
        n0 = len(files)
        files = self._drop_bad(files)
        first = os.path.splitext(os.path.basename(files[0]))[0]
        last = os.path.splitext(os.path.basename(files[-1]))[0]
        d = os.path.join(os.path.dirname(files[0]), 'BeWe')
        os.makedirs(d, exist_ok=True)
        base = os.path.join(d, f'{first}_den_{last}')
        lock = self.k_lock.isChecked()
        kw = self._video_kw()
        self._cancel = False
        self.b_video.setEnabled(False)
        self.b_stop.setEnabled(True)

        def work(sig, files, anchors, base, kw):
            return timelapse.build(files, anchors, base, progress=lambda i, s: sig.progress.emit(i, s),
                                   cancel=lambda: self._cancel, cache=self._smalls, det_cache=self._dets, **kw)
        j = self.Job(work, files, dict(self.anchors) if lock else {}, base, kw)
        n = len(files)
        self.busy.start('video', 'Đang dựng timelapse', n)
        est = timelapse.estimate(n, int(kw['want_h']) + int(kw['want_v']), kw['interp'])
        self.status.setText(tr('Ước tính dựng: ') + self.fmt_secs(est) +
                            (f' · ' + tr('đã bỏ') + f' {n0 - n} ' + tr('ảnh out nét / mất con vật') if n0 > n else ''))
        j.sig.progress.connect(lambda i, s: (self.busy.step('video', i + 1, s, 0 if 'mắt' in s and 'con vật' not in s and 'mắt chim' not in s else n),
                                             self.status.setText(tr(s))))
        j.sig.done.connect(self._video_done)
        j.sig.fail.connect(self._video_fail)
        self.pool.start(j)

    @staticmethod
    def fmt_secs(s):
        s = int(round(s))
        return (f'~{s // 60} ' + tr('phút') + f' {s % 60:02d} ' + tr('giây')) if s >= 60 else f'~{s} ' + tr('giây')

    def _video_kw(self):
        p = self.params()
        p['scale'] = 1
        edit = (lambda fr: self.process(fr, p, {}, full=True)) if self.k_edit.isChecked() else None
        zoom = None if self.zoom_auto else self.sliders['tl_zoom'].value() / 100
        return dict(per_sec=PER_SEC[self.per.currentIndex()], zoom=zoom, lock=self.k_lock.isChecked(),
                    want_h=self.k_h.isChecked(), want_v=self.k_v.isChecked(), denoise=self.k_dn.isChecked(),
                    sound=(self._shutters[self.snd.currentIndex()] if self._shutters else True) if self.k_snd.isChecked() else False,
                    edit=edit, overlay=self._overlay_opt(), fixed=self.k_fixed.isChecked(), edge=getattr(self, '_edge', True),
                    deflicker=self.k_flick.isChecked(), interp=self.k_interp.isChecked())

    def stop_video(self):
        self._cancel = True
        if getattr(self, '_queue', None):            # Dừng: bỏ cả hàng chờ
            self._queue.clear()
            self._save_queue()
        self.b_stop.setEnabled(False)
        self.busy.step('video', 0, 'Đang dừng…', 0)
        self.status.setText(tr('Đang dừng… (xong ảnh đang làm dở là dừng, vài giây)'))

    def _video_done(self, res):
        self.busy.stop('video')
        outs, lost = res
        self.b_video.setEnabled(True)
        self.b_stop.setEnabled(False)
        if not outs:
            self.status.setText(tr('Đã dừng.'))
            return
        msg = tr('Đã tạo: ') + ' · '.join(os.path.basename(o) for o in outs) + tr(' (thư mục BeWe)')
        if lost:
            from engine import timelapse
            msg += ' · ' + tr('mất dấu mắt ở ảnh ') + timelapse.ranges(lost) + tr(' (đã nội suy)')
        self.status.setText(msg)
        self._open_result(outs[0])

    def _open_result(self, path):
        """Video xong: mở thư mục và chọn sẵn file, kèm hộp báo đường dẫn (bấm Mở video để xem ngay)."""
        from PySide6.QtWidgets import QMessageBox
        from engine import he_may
        he_may.reveal(path)
        m = QMessageBox(self)
        m.setWindowTitle('BeWe')
        m.setText(tr('Đã tạo xong video timelapse.') + '\n\n' + os.path.dirname(os.path.normpath(path)))
        b_play = m.addButton(tr('Mở video'), QMessageBox.AcceptRole)
        b_dir = m.addButton('📂 ' + tr('Mở thư mục chứa video'), QMessageBox.ActionRole)
        m.addButton(tr('Đóng'), QMessageBox.RejectRole)
        m.exec()
        if m.clickedButton() is b_play:
            he_may.open_path(path)
        elif m.clickedButton() is b_dir:                 # mở thư mục BeWe, chọn sẵn file vừa xuất
            he_may.reveal(path)

    def _video_fail(self, m):
        self.busy.stop('video')
        self._queue_on = False
        for b in (self.b_video, self.b_batch, self.b_prev):
            b.setEnabled(True)
        self.b_stop.setEnabled(False)
        self.status.setText(tr('Tạo timelapse lỗi: ') + m.strip().splitlines()[-1])


def main():
    from PySide6.QtWidgets import QApplication
    import app
    qa = QApplication(sys.argv)
    app.style(qa, 'BeWe')
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('LuuThanhDat.BeWe')
    except Exception:
        pass
    from PySide6.QtGui import QIcon
    qa.setWindowIcon(QIcon(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'assets', 'logo_BeWe.png')))
    w = BeWeWindow()
    from apps.welcome import show_fit
    show_fit(w)
    from PySide6.QtCore import QTimer
    QTimer.singleShot(1200, w.resume_queue)          # lần trước còn video chờ dựng: hỏi dựng tiếp
    args = [a for a in sys.argv[1:] if os.path.exists(a)]
    if args:
        w.add_paths(args)
    else:
        w.load_history()                             # mở lại đúng lần trước: ảnh, chế độ, thông số, điểm mắt
    from engine.he_may import on_file_open
    on_file_open(qa, w.add_paths)
    sys.exit(qa.exec())


if __name__ == '__main__':
    main()
