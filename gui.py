# FILE: gui.py
import os, subprocess, configparser, json, shutil
from pathlib import Path
from PyQt6.QtWidgets import (QMainWindow, QPushButton, QVBoxLayout, QHBoxLayout,   
                             QWidget, QFileDialog, QTextEdit, QLabel, QLineEdit,   
                             QProgressBar, QGroupBox, QComboBox, QTabWidget, QSplitter,  
                             QSlider, QCheckBox, QInputDialog, QMessageBox, QScrollArea,
                             QFrame, QPlainTextEdit)
from PyQt6.QtCore import Qt, QTimer, QProcess 
from PyQt6.QtGui import QPainter, QColor, QPen, QFont, QTextCursor, QTextBlockFormat
from worker import PipelineWorker
import utils
import profiles
import steps
from core import (PathManager, get_system_stats, get_cpu_count, get_recommended_threads,
               K_PINHOLE, K_THREADS, K_DENSIFY_RES, K_REMOVE_SPURS, K_CLOSE_HOLE,
               K_DECIMATE_RECON, K_ROI_ENABLED, K_ROI_VALUE, K_FUSION_VIEWS,
                K_REFINE_STEPS, K_REFINE_SCALE, K_DECIMATE_FINAL, generate_serpro_tag)

def _win_to_docker_path(p):
    """Converteer naar container-intern pad (/mnt/c/...). Gebruikt voor
       -v destination, -w, LD_LIBRARY_PATH, en binary paden in Docker."""
    if os.name != 'nt':
        return p
    p = Path(p).resolve()
    if not p.drive:
        p = Path(os.path.splitdrive(os.getcwd())[0] + str(p))
    return f"/mnt/{p.drive[0].lower()}/{p.as_posix()[3:]}"

def _win_docker_source(p):
    """Converteer naar Windows-pad voor -v source op Docker Desktop."""
    if os.name != 'nt':
        return p.replace('\\', '/')
    p = Path(p).resolve()
    if not p.drive:
        p = Path(os.path.splitdrive(os.getcwd())[0] + str(p))
    return p.as_posix()

# Import viewer components
try:
    from viewer import Viewer
    VIEWER_AVAILABLE = True
except ImportError:
    VIEWER_AVAILABLE = False
    Viewer = None

# ---------------------------------------------------------
# HELPER CLASSES
# ---------------------------------------------------------
class HelpFrame(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedWidth(250)
        self._pinned = False
        self.label = QLabel("Hover over or click a setting for details.")
        self.label.setWordWrap(True)
        self.label.setStyleSheet("padding: 10px; background-color: #2a2a2a; color: #ccc; border: 1px solid #444;")
        layout = QVBoxLayout(self)
        layout.addWidget(self.label)
        layout.addStretch()
    def show_temp(self, text):
        if not self._pinned: self.label.setText(text)
    def pin(self, text):
        self._pinned = True; self.label.setText(text)
    def clear_if_not_pinned(self):
        if not self._pinned: self.label.setText("Hover over or click a setting for details.")
    def unpin(self):
        self._pinned = False; self.label.setText("Hover over or click a setting for details.")

class MemoryGraph(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(100); self.setMaximumHeight(120)
        self.ram_history = []; self.swap_history = []
        self.max_points = 300
    def add_point(self, ram_pct, swap_pct):
        self.ram_history.append(ram_pct); self.swap_history.append(swap_pct)
        if len(self.ram_history) > self.max_points:
            self.ram_history.pop(0); self.swap_history.pop(0)
        self.update()
    def clear(self):
        self.ram_history = []; self.swap_history = []
        self.update()
    def paintEvent(self, event):
        painter = QPainter(self); painter.fillRect(self.rect(), QColor(30, 30, 30))
        w, h = self.width(), self.height()
        if not self.ram_history: return
        pen = QPen(QColor(50, 50, 50)); painter.setPen(pen)
        for y in [0.25, 0.5, 0.75]: painter.drawLine(0, int(h * y), w, int(h * y))
        for data, color in [(self.ram_history, QColor(255, 0, 0)), (self.swap_history, QColor(0, 255, 255))]:
            pen = QPen(color, 2); painter.setPen(pen)
            for i in range(1, len(data)):
                x1 = int((i-1) / self.max_points * w); y1 = int((1 - data[i-1]/100) * h)
                x2 = int(i / self.max_points * w); y2 = int((1 - data[i]/100) * h)
                painter.drawLine(x1, y1, x2, y2)

class ViewerWidget(QWidget):
    def __init__(self, main_app=None, parent=None):
        super().__init__(parent)
        self.main_app = main_app
        self.viewer = None
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(0, 0, 0, 0)
        if VIEWER_AVAILABLE:
            self.viewer = Viewer()
            self.layout.addWidget(self.viewer)
            QTimer.singleShot(100, self._load_initial_view)
        else:
            self.layout.addWidget(QLabel("Viewer not Available"))
    def _load_initial_view(self):
        if not self.viewer: return
        if not self.viewer.isValid():
            QTimer.singleShot(100, self._load_initial_view); return
        template = os.path.join(self.main_app.base_dir, "template", "model_template.ply")
        if os.path.exists(template):
            try: self.viewer.load(template)
            except: pass
    def refresh_viewer(self):
        if not self.viewer or not self.main_app: return
        proj = self.main_app.project_name_input.text().strip()
        path = os.path.join(self.main_app.base_dir, "projects", proj, "model_dense_mesh.ply")
        if os.path.exists(path):
            try: self.viewer.load(path)
            except: pass

class PhotogrammetryApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.path_manager = PathManager()
        self.total_threads = get_cpu_count(logical=True)
        self.default_threads = get_recommended_threads(0.85)
        # Officiele naamswijziging
        self.setWindowTitle("P3: Personal Photogrammetry Pipeline - V1")
        self.resize(1650, 1050)
        
        self.base_dir = self.path_manager.base_dir
        self.config_file = os.path.join(self.base_dir, "config.ini")
        self.profiles_data = profiles.load_all_profiles()
        self.worker = None
        
        # Helpteksten laden
        self.help_texts = {}
        help_path = os.path.join(self.base_dir, "help.json")
        if os.path.exists(help_path):
            try:
                with open(help_path, 'r') as f: self.help_texts = json.load(f)
            except: pass
        
        self.spinner_chars = ["|", "/", "-", "\\"]
        self.spinner_idx = 0
        self._spinner_in_log = False
        self.spinner_timer = QTimer()
        self.spinner_timer.timeout.connect(self.update_spinner)
        
        self.docker_process = QProcess()
        self.docker_process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.docker_process.readyRead.connect(self._read_docker_output)
        
        self.init_ui()
        self.load_settings()
        self.update_serpro_preview()
        self.refresh_docker_images()
        
        self.stats_timer = QTimer()
        self.stats_timer.timeout.connect(self.update_system_stats)
        self.stats_timer.start(1000)

    def _attach_help(self, widget, key):
        """Bindt hover en klik events aan de help-frame."""
        if not key: return
        widget.enterEvent = lambda e: self.help_frame.show_temp(self.help_texts.get(key, "Geen help beschikbaar."))
        widget.leaveEvent = lambda e: self.help_frame.clear_if_not_pinned()
        orig_press = widget.mousePressEvent
        def press_handler(event):
            self.help_frame.pin(self.help_texts.get(key, "Geen help beschikbaar."))
            if orig_press: orig_press(event)
        widget.mousePressEvent = press_handler

    def init_ui(self):
        cw = QWidget(); self.setCentralWidget(cw)
        main_layout = QHBoxLayout(cw)
        self.help_frame = HelpFrame(); main_layout.addWidget(self.help_frame)
        
        self.main_splitter = QSplitter(Qt.Orientation.Horizontal); main_layout.addWidget(self.main_splitter)
        
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setMinimumWidth(550) 
        self.scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        # Scrollbar naar links voor sidebar
        self.scroll_area.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        
        sidebar_widget = QWidget()
        sidebar_widget.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        sidebar = QVBoxLayout(sidebar_widget); sidebar.setSpacing(15)
        self.scroll_area.setWidget(sidebar_widget); self.main_splitter.addWidget(self.scroll_area)
        
        self.tabs = QTabWidget(); self.tabs.setMinimumHeight(330); sidebar.addWidget(self.tabs)
        
        # TAB 1: Setup
        t1 = QWidget(); l1 = QVBoxLayout(t1); self.tabs.addTab(t1, "Setup")
        l1.addWidget(QLabel("Hardware Profile:"))
        self.profile_selector = QComboBox()
        self.profile_selector.addItems(self.profiles_data.keys())
        self.profile_selector.currentIndexChanged.connect(self.apply_profile)
        l1.addWidget(self.profile_selector)
        h_prof_btns = QHBoxLayout()
        self.btn_save_profile = QPushButton("💾 Save Global"); self.btn_save_profile.clicked.connect(self.save_current_as_profile)
        self.btn_import_profile = QPushButton("📥 Import"); self.btn_import_profile.clicked.connect(self.import_external_profile)
        h_prof_btns.addWidget(self.btn_save_profile); h_prof_btns.addWidget(self.btn_import_profile); l1.addLayout(h_prof_btns)
        
        l1.addWidget(QLabel("Docker Image:"))
        h_docker = QHBoxLayout(); self.image_selector = QComboBox(); h_docker.addWidget(self.image_selector, 2)
        self.btn_build = QPushButton("🛠 Build"); self.btn_build.clicked.connect(self.build_docker_image); h_docker.addWidget(self.btn_build, 1)
        self.btn_import = QPushButton("📥 Import"); self.btn_import.clicked.connect(self.import_premade_image); h_docker.addWidget(self.btn_import, 1)
        l1.addLayout(h_docker)
        
        self.project_name_input = QLineEdit("projectname"); l1.addWidget(QLabel("Project Name:")); l1.addWidget(self.project_name_input)
        self.photo_input = self.create_path_row(l1, "Photos:")
        self.mesh_project_input = self.create_path_row(l1, "Cache:")
        self.mvs_bin_input = self.create_path_row(l1, "MVS Bin:")
        self.av_bin_input = self.create_path_row(l1, "AV Bin:"); self.av_lib_input = self.create_path_row(l1, "AV Lib:")
        l1.addStretch()
        
        # TAB 2: Tuning
        t2 = QWidget(); l2 = QVBoxLayout(t2); self.tabs.addTab(t2, "Tuning")
        self.thread_slider = self.create_slider_row(l2, "Threads:", 1, self.total_threads, self.default_threads, "thread_slider")
        self.roi_off_check = QCheckBox("ROI OFF"); self.roi_off_check.setChecked(True); l2.addWidget(self.roi_off_check)
        self._attach_help(self.roi_off_check, "roi_off_check")
        self.roi_off_check.toggled.connect(self.update_serpro_preview)
        
        # ROI Border fix: alleen 1 slider/label
        self.roi_border_slider = self.create_slider_row(l2, "ROI Border:", 0, 10, 6, "roi_border_slider")
        
        self.fusion_slider = self.create_slider_row(l2, "Fusion Views:", 2, 12, 3, "fusion_slider")
        self.cam_mode_selector = QComboBox(); self.cam_mode_selector.addItems(["PINHOLE", "Original"]); self.cam_mode_selector.setCurrentIndex(0)
        self._attach_help(self.cam_mode_selector, "pinhole")
        self.cam_mode_selector.currentTextChanged.connect(self.update_serpro_preview)
        l2.addWidget(QLabel("Cam Mode:")); l2.addWidget(self.cam_mode_selector)
        self.btn_scan = QPushButton("🔍 Scan Cache"); self.btn_scan.clicked.connect(self.scan_meshroom_project); l2.addWidget(self.btn_scan)
        self.sfm_selector = QComboBox(); l2.addWidget(self.sfm_selector); l2.addStretch()

        # TAB 3: Mesh
        t3 = QWidget(); l3 = QVBoxLayout(t3); self.tabs.addTab(t3, "Mesh")
        self.res_slider = self.create_slider_row(l3, "Densify Res:", 0, 3, 2, "res_slider")
        self.spur_slider = self.create_slider_row(l3, "Remove Spurious:", 0, 10, 1, "spur_slider")
        self.hole_slider = self.create_slider_row(l3, "Close Holes:", 0, 100, 20, "hole_slider")
        self.dec_recon_slider = self.create_slider_row(l3, "Decimate Recon %:", 1, 100, 70, "dec_recon_slider")
        self.ref_check = QCheckBox("Enable Refine"); self.ref_check.setChecked(True); l3.addWidget(self.ref_check)
        self._attach_help(self.ref_check, "ref_check")
        self.ref_scales_slider = self.create_slider_row(l3, "Refine Scales:", 1, 3, 1, "ref_scales_slider")
        self.dec_refine_slider = self.create_slider_row(l3, "Decimate Refine %:", 1, 100, 50, "dec_refine_slider")
        l3.addStretch()

        self.viewer_widget = ViewerWidget(main_app=self); self.viewer_widget.setMinimumHeight(320); sidebar.addWidget(self.viewer_widget)
        
        monitor_group = QGroupBox("Status & Controls"); monitor_layout = QVBoxLayout(monitor_group)
        monitor_layout.addWidget(QLabel("Pipeline Progress:")); self.pipe_progress = QProgressBar(); monitor_layout.addWidget(self.pipe_progress)
        self.status_label = QLabel("System Status: Idle"); self.status_label.setStyleSheet("color: #aaa; font-weight: bold;"); monitor_layout.addWidget(self.status_label)
        monitor_layout.addWidget(QLabel("CPU Usage:")); self.cpu_bar = QProgressBar(); monitor_layout.addWidget(self.cpu_bar)
        monitor_layout.addWidget(QLabel("RAM/SWAP Usage Monitor:")); self.mem_graph = MemoryGraph(); monitor_layout.addWidget(self.mem_graph)
        ind_l = QHBoxLayout(); self.ram_label = QLabel("RAM: 0/0 GB"); self.swap_label = QLabel("SWAP: 0/0 GB")
        ind_l.addWidget(self.ram_label); ind_l.addWidget(self.swap_label); ind_l.addStretch(); monitor_layout.addLayout(ind_l)
        self.serpro_preview = QLabel("..."); self.serpro_preview.setStyleSheet("padding: 8px; background-color: #1a1a1a; color: #0f0; font-family: monospace;"); self.serpro_preview.setWordWrap(True); monitor_layout.addWidget(self.serpro_preview)
        btn_l = QHBoxLayout(); self.btn_run = QPushButton("🚀 RUN"); self.btn_run.setFixedHeight(50); self.btn_run.clicked.connect(self.run_full_pipeline); btn_l.addWidget(self.btn_run)
        self.btn_stop = QPushButton("🛑 STOP"); self.btn_stop.setEnabled(False); self.btn_stop.clicked.connect(self.stop_pipeline); btn_l.addWidget(self.btn_stop)
        monitor_layout.addLayout(btn_l); sidebar.addWidget(monitor_group)
        
        # --- CONSOLE SECTION (Scrollbars Links, Tekst Links) ---
        self.c_splitter = QSplitter(Qt.Orientation.Vertical)
        
        self.log_output = QPlainTextEdit(); self.log_output.setReadOnly(True)
        self.log_output.setLayoutDirection(Qt.LayoutDirection.RightToLeft) # Scrollbar links
        self.log_output.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.log_output.setStyleSheet("background-color:#1e1e1e; color:#00FF41; font-family: monospace; text-align: left;")
        
        self.docker_output = QPlainTextEdit(); self.docker_output.setReadOnly(True)
        self.docker_output.setLayoutDirection(Qt.LayoutDirection.RightToLeft) # Scrollbar links
        self.docker_output.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.docker_output.setMaximumBlockCount(2000)
        self.docker_output.setStyleSheet("background-color:#000; color:#aaa; font-family: monospace; text-align: left;")
        
        self.c_splitter.addWidget(self.log_output); self.c_splitter.addWidget(self.docker_output)
        self.main_splitter.addWidget(self.c_splitter)
        # Forceer indeling: 550 sidebar, rest logs
        self.main_splitter.setSizes([550, 1100])

    # --- METHODS ---
    def update_spinner(self):
        """Draaiende indicator voor visuele feedback tijdens zware taken."""
        char = self.spinner_chars[self.spinner_idx % 4]
        self.status_label.setText(f"System Status: Working [ {char} ]")
        if self._spinner_in_log:
            cursor = self.log_output.textCursor(); cursor.movePosition(QTextCursor.MoveOperation.End)
            text = cursor.block().text()
            if "Generating Colmap files..." in text:
                cursor.movePosition(QTextCursor.MoveOperation.StartOfLine, QTextCursor.MoveMode.KeepAnchor)
                cursor.insertText(f"Generating Colmap files... [ {char} ]")
        self.spinner_idx += 1

    def log(self, t): 
        if "Generating Colmap files..." in t: self._spinner_in_log = True
        elif "✅ Cameras.txt" in t: self._spinner_in_log = False
        # Geforceerde links-uitlijning behouden
        self.log_output.appendPlainText(t)
        cursor = self.log_output.textCursor(); cursor.movePosition(QTextCursor.MoveOperation.End)
        fmt = QTextBlockFormat(); fmt.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        cursor.setBlockFormat(fmt)

    def dlog(self, t): 
        self.docker_output.appendPlainText(t)
        cursor = self.docker_output.textCursor(); cursor.movePosition(QTextCursor.MoveOperation.End)
        fmt = QTextBlockFormat(); fmt.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        cursor.setBlockFormat(fmt); self.docker_output.ensureCursorVisible()

    def _read_docker_output(self): 
        data = self.docker_process.readAll().data().decode(errors='replace')
        if data:
            for line in data.strip().split('\n'): self.dlog(line)
    def update_serpro_preview(self): self.serpro_preview.setText(generate_serpro_tag(self.get_current_ui_settings()))
    def get_current_ui_settings(self):
        return { K_PINHOLE: self.cam_mode_selector.currentText() == "PINHOLE", K_THREADS: self.thread_slider.value(), K_DENSIFY_RES: self.res_slider.value(), K_REMOVE_SPURS: self.spur_slider.value(), K_CLOSE_HOLE: self.hole_slider.value(), K_DECIMATE_RECON: self.dec_recon_slider.value(), K_ROI_ENABLED: not self.roi_off_check.isChecked(), K_ROI_VALUE: self.roi_border_slider.value(), K_FUSION_VIEWS: self.fusion_slider.value(), K_REFINE_STEPS: self.ref_check.isChecked(), K_REFINE_SCALE: self.ref_scales_slider.value(), K_DECIMATE_FINAL: self.dec_refine_slider.value() }
    def apply_profile(self, i):
        p = self.profiles_data.get(self.profile_selector.itemText(i))
        if p and "settings" in p:
            s = p["settings"]; self.cam_mode_selector.setCurrentText("PINHOLE" if s.get(K_PINHOLE, True) else "Original")
            self.thread_slider.setValue(s.get(K_THREADS, self.default_threads)); self.res_slider.setValue(s.get(K_DENSIFY_RES, 2)); self.spur_slider.setValue(s.get(K_REMOVE_SPURS, 1)); self.hole_slider.setValue(s.get(K_CLOSE_HOLE, 20)); self.dec_recon_slider.setValue(s.get(K_DECIMATE_RECON, 70)); self.roi_off_check.setChecked(not s.get(K_ROI_ENABLED, True)); self.roi_border_slider.setValue(s.get(K_ROI_VALUE, 6)); self.fusion_slider.setValue(s.get(K_FUSION_VIEWS, 3)); self.ref_check.setChecked(s.get(K_REFINE_STEPS, True)); self.ref_scales_slider.setValue(s.get(K_REFINE_SCALE, 1)); self.dec_refine_slider.setValue(s.get(K_DECIMATE_FINAL, 50)); self.update_serpro_preview()
    def _check_docker_daemon(self):
        """Controleer of Docker daemon draait. Toon melding als niet."""
        try:
            result = subprocess.run(["docker", "info"], capture_output=True, text=True, timeout=10)
            if result.returncode == 0:
                return True
            error = result.stderr.lower()
        except FileNotFoundError:
            error = "docker not found"
        except Exception as e:
            error = str(e).lower()

        msg = ("Docker Desktop is niet actief.\n\n"
               "Start Docker Desktop op en wacht tot het klaar is.\n"
               "Klik dan op 'Controleren' om verder te gaan.")
        if "access is denied" in error:
            msg = ("Toegang tot Docker geweigerd.\n\n"
                   "Start Docker Desktop als administrator of\n"
                   "voeg je gebruiker toe aan de 'docker-users' groep.")
        elif "connection refused" in error or "cannot connect" in error or "pipe" in error:
            msg = ("Docker Desktop is niet gestart.\n\n"
                   "1. Start Docker Desktop vanuit het Startmenu\n"
                   "2. Wacht tot de status 'Running' is\n"
                   "3. Klik op 'Controleren'")

        reply = QMessageBox.question(self, "Docker niet beschikbaar", msg,
                                     QMessageBox.StandardButton.Ok | QMessageBox.StandardButton.Retry,
                                     QMessageBox.StandardButton.Retry)
        if reply == QMessageBox.StandardButton.Retry:
            return self._check_docker_daemon()
        return False

    def import_premade_image(self):
        if not self._check_docker_daemon():
            return
        pre_dir = os.path.join(self.base_dir, "premade.dockercontainer"); img_f = None
        if os.path.exists(pre_dir):
            fs = [f for f in os.listdir(pre_dir) if f.endswith(('.tar', '.tar.gz', '.tgz'))]
            if fs: img_f = os.path.join(pre_dir, fs[0]); self.log(f"📦 Premade gevonden: {fs[0]}")
        if not img_f:
            f_p, _ = QFileDialog.getOpenFileName(self, "Select Image", "", "Docker Images (*.tar *.tar.gz *.tgz)")
            if f_p: img_f = f_p
        if img_f:
            self.docker_output.clear(); self.log(f"📥 Laden: {os.path.basename(img_f)}..."); self.btn_build.setEnabled(False)
            try: self.docker_process.finished.disconnect()
            except: pass
            self.docker_process.finished.connect(lambda: self._on_docker_finished("Import voltooid")); self.docker_process.start("docker", ["load", "-i", img_f])
    def build_docker_image(self):
        if not self._check_docker_daemon():
            return
        self.docker_output.clear(); self.log("🛠 Docker Build gestart..."); self.btn_build.setEnabled(False)
        try: self.docker_process.finished.disconnect()
        except: pass
        self.docker_process.finished.connect(lambda: self._on_docker_finished("Build voltooid", "p3-personal-photogrammatry-pipeline:latest")); self.docker_process.start("docker", ["build", "-t", "p3-personal-photogrammatry-pipeline:latest", self.base_dir])
    def _on_docker_finished(self, msg, select_tag=None): self.btn_build.setEnabled(True); self.refresh_docker_images(select_tag); self.log(f"✅ Docker: {msg}")
    def refresh_docker_images(self, sel=None):
        try:
            res = subprocess.run(["docker", "images", "--format", "{{.Repository}}:{{.Tag}}"], capture_output=True, text=True); self.image_selector.clear()
            imgs = res.stdout.strip().split('\n')
            for img in imgs:
                if img: self.image_selector.addItem(img)
            if sel and sel in imgs: self.image_selector.setCurrentText(sel)
        except: pass
    def create_path_row(self, l, txt):
        r = QHBoxLayout(); e = QLineEdit(); b = QPushButton("📁")
        b.clicked.connect(lambda: e.setText(QFileDialog.getExistingDirectory(self, "Select") or e.text()))
        r.addWidget(QLabel(txt)); r.addWidget(e); r.addWidget(b); l.addLayout(r); return e
    def create_slider_row(self, l, txt, mi, ma, de, help_key=None):
        r = QHBoxLayout(); lbl = QLabel(f"{txt} {de}"); s = QSlider(Qt.Orientation.Horizontal); s.setRange(mi, ma); s.setValue(de)
        s.valueChanged.connect(lambda v: lbl.setText(f"{txt} {v}")); s.valueChanged.connect(self.update_serpro_preview)
        if help_key: self._attach_help(s, help_key)
        r.addWidget(lbl); r.addWidget(s); l.addLayout(r); return s
    def save_current_as_profile(self):
        name, ok = QInputDialog.getText(self, "Save Global", "Naam:")
        if ok and name: profiles.save_global_profile(name, self.get_current_ui_settings()); self.refresh_profile_list(name); self.log(f"✅ Profile '{name}' opgeslagen.")
    def refresh_profile_list(self, n=None):
        self.profiles_data = profiles.load_all_profiles(); self.profile_selector.clear(); self.profile_selector.addItems(self.profiles_data.keys())
        if n: self.profile_selector.setCurrentText(n)
    def load_settings(self):
        if os.path.exists(self.config_file):
            c = configparser.ConfigParser(); c.read(self.config_file)
            if 'PATHS' in c:
                p = c['PATHS']; self.mvs_bin_input.setText(p.get('mvs','')); self.mesh_project_input.setText(p.get('p','')); self.photo_input.setText(p.get('ph','')); self.av_bin_input.setText(p.get('av_b','')); self.av_lib_input.setText(p.get('av_l',''))
    def save_settings(self):
        c = configparser.ConfigParser(); c['PATHS'] = {'mvs': self.mvs_bin_input.text(), 'p': self.mesh_project_input.text(), 'ph': self.photo_input.text(), 'av_b': self.av_bin_input.text(), 'av_l': self.av_lib_input.text()}
        c['LAST_SETTINGS'] = {str(k): str(v) for k, v in self.get_current_ui_settings().items()}
        with open(self.config_file, 'w') as f: c.write(f)
    def update_system_stats(self):
        stats = get_system_stats(); self.cpu_bar.setValue(int(stats["cpu_percent"])); m, s = stats["ram"], stats["swap"]; self.ram_label.setText(f"RAM: {m.used/(1024**3):.1f} / {m.total/(1024**3):.1f} GB"); self.swap_label.setText(f"SWAP: {s.used/(1024**3):.1f} / {s.total/(1024**3):.1f} GB")
        if not self.btn_run.isEnabled(): self.mem_graph.add_point(m.percent, s.percent)
    def run_full_pipeline(self):
        if not self._check_docker_daemon():
            return
        self.save_settings(); self.docker_output.clear(); self._proj_name = self.project_name_input.text().strip(); ph = str(Path(self.photo_input.text()).resolve()).replace('\\', '/')
        if not self._proj_name or not os.path.isdir(ph) or not self.sfm_selector.currentData() or not self.image_selector.currentText():
            self.log("❌ Fout: Controleer inputs/Docker/Scan Cache"); return
        self.spinner_timer.start(250); self.btn_run.setEnabled(False); self.btn_stop.setEnabled(True); self.set_inputs_enabled(False); self.mem_graph.clear(); self._work_dir = self.path_manager.get_project_path(self._proj_name); thr = self.thread_slider.value(); roi_val = "1.1" if not self.roi_off_check.isChecked() else "0"; border_val = self.roi_border_slider.value() / 10.0
        # Dynamische --shm-size op basis van beschikbaar RAM
        _mem = get_system_stats()["ram"]; _avail_gb = _mem.available / (1024**3); _shm_gb = max(4, min(30, int(_avail_gb * 0.5)))
        if _avail_gb < 8:
            self.log(f"⚠️  Weinig RAM beschikbaar: {_avail_gb:.0f} GB — overweeg swap / sluit andere programma's")
        self.log(f"💾 RAM beschikbaar: {_avail_gb:.0f} GB  →  Docker --shm-size={_shm_gb}g")
        ph_docker = _win_to_docker_path(ph)
        wd_docker = _win_to_docker_path(self._work_dir)
        bd_docker = _win_to_docker_path(self.base_dir)
        # Source paden voor -v mounts (Windows: native pad, Linux: zelfde als docker pad)
        ph_src = _win_docker_source(ph)
        wd_src = _win_docker_source(self._work_dir)
        bd_src = _win_docker_source(self.base_dir)
        mvs_raw = self.mvs_bin_input.text()
        mvs_dir = f"{bd_docker}/{mvs_raw.strip('./\\ ')}"
        user_flag = f"-u {os.getuid()}:{os.getgid()}" if os.name != 'nt' else ""
        d_base = (f"docker run --rm --name vv_engine {user_flag} --cpus={thr} --shm-size={_shm_gb}g -e LD_LIBRARY_PATH={mvs_dir} -e OMP_NUM_THREADS={thr} -v \"{bd_src}\":\"{bd_docker}\" -v \"{wd_src}\":\"{wd_docker}\" -v \"{ph_src}\":\"{ph_docker}\":ro -w \"{wd_docker}\" {self.image_selector.currentText()}")
        self.log("="*60)
        self.log("📋 Debug: Pipeline variabelen")
        self.log(f"   mvs_dir   = {mvs_dir}    <- OpenMVS binaries (bd_docker + mvs_bin_input)")
        self.log(f"   wd_docker = {wd_docker}   <- project werkdirectory in Docker")
        self.log(f"   bd_docker = {bd_docker}   <- base directory (app root) in Docker")
        self.log(f"   ph_docker = {ph_docker}   <- foto directory in Docker")
        self.log(f"   user_flag = {user_flag or '(leeg op Windows)'}")
        self.log(f"   d_base:")
        self.log(f"      {d_base}")
        self.log("="*60)
        # Zelfde debug info naar log bestand
        _log_path = os.path.join(self._work_dir, "pipeline_debug.log")
        os.makedirs(self._work_dir, exist_ok=True)
        with open(_log_path, 'a', encoding='utf-8') as _lf:
            _lf.write("\n[GUI] ============================================================\n")
            _lf.write("[GUI] 📋 Debug: Pipeline variabelen\n")
            _lf.write(f"[GUI]    RAM beschikbaar = {_avail_gb:.0f} GB  →  --shm-size={_shm_gb}g\n")
            _lf.write(f"[GUI]    mvs_dir   = {mvs_dir}    <- OpenMVS binaries (bd_docker + mvs_bin_input)\n")
            _lf.write(f"[GUI]    wd_docker = {wd_docker}   <- project werkdirectory in Docker\n")
            _lf.write(f"[GUI]    bd_docker = {bd_docker}   <- base directory (app root) in Docker\n")
            _lf.write(f"[GUI]    ph_docker = {ph_docker}   <- foto directory in Docker\n")
            _lf.write(f"[GUI]    user_flag = {user_flag or '(leeg op Windows)'}\n")
            _lf.write(f"[GUI]    d_base:\n")
            _lf.write(f"[GUI]       {d_base}\n")
            _lf.write("[GUI] ============================================================\n")
        pipeline_steps = [
            ("Export", utils.run_av_export_task, {'bin_dir': self.av_bin_input.text(), 'lib_dir': self.av_lib_input.text(), 'work_dir': self._work_dir, 'sfm_file': self.sfm_selector.currentData(), 'photo_dir': ph}),
            ("Camera Fix", _force_camera_fix, {"work_dir": self._work_dir}),
            steps.interface_step(d_base, mvs_dir, self._work_dir),
            steps.densify_step(d_base, mvs_dir, self._work_dir, roi_val, border_val, self.res_slider.value(), self.fusion_slider.value(), thr),
            steps.reconstruct_step(d_base, mvs_dir, self._work_dir, self.spur_slider.value(), self.dec_recon_slider.value()/100.0, self.hole_slider.value()),
        ]
        if self.ref_check.isChecked():
            pipeline_steps.append(steps.refine_step(d_base, mvs_dir, self._work_dir, self.ref_scales_slider.value(), self.dec_refine_slider.value()/100.0))
            fm = "model_refined.ply"
        else:
            fm = "model_dense_mesh.ply"
        self._final_ply = os.path.join(self._work_dir, fm)
        pipeline_steps.append(steps.texture_step(d_base, mvs_dir, self._work_dir, fm))
        log_file = os.path.join(self._work_dir, "pipeline_debug.log")
        self.worker = PipelineWorker(pipeline_steps, log_file)
        self.worker.log_signal.connect(self.log)
        self.worker.docker_signal.connect(self.dlog)
        self.worker.progress_signal.connect(lambda v: self.pipe_progress.setValue(v))
        self.worker.finished_signal.connect(self.handle_finish)
        self.worker.start()
    def handle_finish(self, c):
        self.spinner_timer.stop(); self.status_label.setText("System Status: Completed" if c == 0 else f"System Status: Stopped ({c})"); self._spinner_in_log = False
        self.btn_run.setEnabled(True); self.btn_stop.setEnabled(False); self.set_inputs_enabled(True); self.log("🔓 UI ontgrendeld")
        if c == 0:
            self.log("✅ Voltooid"); v = utils.extract_vertex_count(self._final_ply) if os.path.exists(self._final_ply) else 0
            profiles.save_project_snapshot(self._proj_name, self.get_current_ui_settings(), self.base_dir, v); self.viewer_widget.refresh_viewer()
        elif c == 139: QMessageBox.critical(self, "OOM Error", "Pipeline gestopt wegens RAM gebrek.\n\nTip: verlaag resolutie of sluit andere programma's.")
        else: self.log(steps.analyze_code(c))
        self._cleanup_resources()
    def _cleanup_resources(self):
        self.log("🧹 Resources opruimen...")
        try:
            subprocess.run(["docker", "rm", "-f", "vv_engine"], capture_output=True, timeout=5)
        except: pass
        try:
            subprocess.run(["docker", "container", "prune", "-f"], capture_output=True, timeout=10)
        except: pass
        self.docker_output.clear()
        self.log_output.clear()
        import gc; gc.collect()
        self.log("🧹 RAM vrijgemaakt — klaar voor volgende run")
    def set_inputs_enabled(self, e):
        for w in [self.profile_selector, self.btn_save_profile, self.btn_import_profile, self.image_selector, self.btn_build, self.btn_import, self.project_name_input, self.photo_input, self.mesh_project_input, self.mvs_bin_input, self.av_bin_input, self.av_lib_input, self.thread_slider, self.roi_off_check, self.roi_border_slider, self.fusion_slider, self.cam_mode_selector, self.res_slider, self.spur_slider, self.hole_slider, self.dec_recon_slider, self.ref_check, self.ref_scales_slider, self.dec_refine_slider]: w.setEnabled(e)
    def scan_meshroom_project(self):
        self.sfm_selector.clear()
        for l, p in utils.scan_sfm_files(self.mesh_project_input.text()): self.sfm_selector.addItem(l, p)
    def import_external_profile(self):
        f_p, _ = QFileDialog.getOpenFileName(self, "Import", "", "JSON (*.json)")
        if f_p: shutil.copy(f_p, os.path.join(profiles.PROFILE_DIR, os.path.basename(f_p))); self.refresh_profile_list(os.path.basename(f_p).replace(".json", ""))
    def stop_pipeline(self):
        if self.worker: self.worker.stop()

def _force_camera_fix(p, log): utils.fix_colmap_texts(os.path.join(p["work_dir"], "sparse"), p["work_dir"], log, "PINHOLE"); return 0

if __name__ == "__main__":
    import sys; from PyQt6.QtWidgets import QApplication
    app = QApplication(sys.argv); window = PhotogrammetryApp(); window.show(); sys.exit(app.exec())
