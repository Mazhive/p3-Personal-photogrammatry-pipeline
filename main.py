# FILE: main.py
import sys
import os

# --- DYNAMISCHE PLATFORM SELECTIE ---
if os.name != 'nt':  # Alleen op Linux/WSL forceer je xcb
    os.environ["QT_QPA_PLATFORM"] = "xcb"
    os.environ["QT_XCB_GL_INTEGRATION"] = "xcb_egl"
    os.environ["__GL_GSYNC_ALLOWED"] = "0"
# Op Windows (os.name == 'nt') laten we de omgeving met rust 
# zodat hij de 'windows' plugin gebruikt die start.py heeft meegegeven.
# ----------------------------------

from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui import QSurfaceFormat
from gui import PhotogrammetryApp

def main():
    # Stel het OpenGL profiel in
    fmt = QSurfaceFormat()
    fmt.setDepthBufferSize(24)
    fmt.setVersion(3, 3)
    fmt.setProfile(QSurfaceFormat.OpenGLContextProfile.CoreProfile)
    fmt.setSwapBehavior(QSurfaceFormat.SwapBehavior.DoubleBuffer)
    QSurfaceFormat.setDefaultFormat(fmt)

    app = QApplication(sys.argv)
    window = PhotogrammetryApp()
    window.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()