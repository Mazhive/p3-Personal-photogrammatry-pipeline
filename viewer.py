# FILE: viewer.py
import sys, struct, os
import numpy as np
from PyQt6.QtWidgets import QApplication, QMainWindow
from PyQt6.QtOpenGLWidgets import QOpenGLWidget
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QPainter, QSurfaceFormat
from OpenGL.GL import *
from OpenGL.GL import shaders
import ctypes

class Ply:
    def __init__(self):
        self.vertices = np.array([], dtype=np.float32)
        self.indices = np.array([], dtype=np.uint32)
        self.normals = np.array([], dtype=np.float32)

    def load(self, path):
        if not os.path.exists(path): return
        try:
            with open(path, "rb") as f:
                header = ""
                num_verts = num_faces = 0
                while "end_header" not in header:
                    line = f.readline().decode("ascii", "ignore")
                    header += line
                    if "element vertex" in line: num_verts = int(line.split()[-1])
                    if "element face" in line: num_faces = int(line.split()[-1])

                # Gebruik .copy() en forceer C-order voor binaire stabiliteit
                self.vertices = np.frombuffer(f.read(num_verts * 12), dtype=np.float32).reshape(-1, 3).copy(order='C')
                
                indices = []
                for _ in range(num_faces):
                    count = struct.unpack("B", f.read(1))[0]
                    idx = struct.unpack(f"<{count}I", f.read(count * 4))
                    indices.extend(idx)
                self.indices = np.array(indices, dtype=np.uint32).copy(order='C')
                self.compute_normals()
        except Exception as e:
            print(f"❌ PLY Fout: {e}")

    def compute_normals(self):
        if self.vertices.size == 0 or self.indices.size == 0: return
        v, f = self.vertices, self.indices.reshape(-1, 3)
        n = np.zeros_like(v)
        v0, v1, v2 = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]
        face_normals = np.cross(v1 - v0, v2 - v0)
        for i in range(3):
            np.add.at(n, f[:, i], face_normals)
        lens = np.linalg.norm(n, axis=1)
        lens[lens == 0] = 1
        self.normals = (n.T / lens).T.copy(order='C')

class Viewer(QOpenGLWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.mesh = Ply()
        self.vao = None
        self.vbo = None
        self.ebo = None
        self.prog = None
        self.rx, self.ry = 20, 45
        self.dist = 2.5
        self.last = None

    def initializeGL(self):
        self.makeCurrent()
        glClearColor(0.1, 0.1, 0.12, 1.0)

    def setup_shaders(self):
        if self.prog: return
        try:
            vs = """#version 330
            layout(location=0) in vec3 pos;
            layout(location=1) in vec3 norm;
            uniform mat4 mvp;
            uniform mat4 model;
            out vec3 vnorm;
            void main(){
                vnorm = normalize(mat3(model) * norm);
                gl_Position = mvp * vec4(pos, 1.0);
            }"""
            fs = """#version 330
            in vec3 vnorm;
            out vec4 frag;
            void main(){
                vec3 light = normalize(vec3(0.5, 0.8, 0.6));
                float diff = max(dot(vnorm, light), 0.0);
                frag = vec4(vec3(0.7, 0.6, 0.5) * (0.2 + diff), 1.0);
            }"""
            self.prog = shaders.compileProgram(
                shaders.compileShader(vs, GL_VERTEX_SHADER),
                shaders.compileShader(fs, GL_FRAGMENT_SHADER)
            )
        except Exception as e:
            print(f"❌ Shader Fout: {e}")

    def load(self, path):
        self.mesh.load(path)
        if self.mesh.vertices.size == 0: return
        self.makeCurrent()
        self.setup_shaders()
        
        glEnable(GL_DEPTH_TEST)
        
        v = self.mesh.vertices
        v = v - np.mean(v, axis=0)
        scale = np.max(np.linalg.norm(v, axis=1))
        if scale > 0: v /= scale
        
        # Gecombineerde data voor VBO
        data = np.hstack([v, self.mesh.normals]).astype(np.float32).copy(order='C')
        
        # VAO / VBO / EBO beheer (voorkomt access violations)
        if self.vao: glDeleteVertexArrays(1, [self.vao])
        if self.vbo: glDeleteBuffers(1, [self.vbo])
        if self.ebo: glDeleteBuffers(1, [self.ebo])
        
        self.vao = glGenVertexArrays(1)
        glBindVertexArray(self.vao)
        
        self.vbo = glGenBuffers(1)
        glBindBuffer(GL_ARRAY_BUFFER, self.vbo)
        glBufferData(GL_ARRAY_BUFFER, data.nbytes, data, GL_STATIC_DRAW)
        
        glEnableVertexAttribArray(0)
        glVertexAttribPointer(0, 3, GL_FLOAT, False, 24, ctypes.c_void_p(0))
        glEnableVertexAttribArray(1)
        glVertexAttribPointer(1, 3, GL_FLOAT, False, 24, ctypes.c_void_p(12))
        
        self.ebo = glGenBuffers(1)
        glBindBuffer(GL_ELEMENT_ARRAY_BUFFER, self.ebo)
        glBufferData(GL_ELEMENT_ARRAY_BUFFER, self.mesh.indices.nbytes, self.mesh.indices, GL_STATIC_DRAW)
        
        glBindVertexArray(0)
        self.update()

    def paintGL(self):
        if not self.prog: self.setup_shaders()
        glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)
        glEnable(GL_DEPTH_TEST)
        
        if not self.vao or self.mesh.indices.size == 0: return
        
        glUseProgram(self.prog)
        proj = self.mat_perspective(45, self.width()/max(self.height(),1), 0.1, 100)
        view = self.mat_translate(0, 0, -self.dist) @ self.mat_rotate_x(self.rx) @ self.mat_rotate_y(self.ry)
        
        glUniformMatrix4fv(glGetUniformLocation(self.prog, "mvp"), 1, GL_TRUE, proj @ view)
        glUniformMatrix4fv(glGetUniformLocation(self.prog, "model"), 1, GL_TRUE, np.identity(4, dtype=np.float32))
        
        glBindVertexArray(self.vao)
        # Gebruik ctypes om expliciet aan te geven dat we geen offset in geheugen hebben
        glDrawElements(GL_TRIANGLES, self.mesh.indices.size, GL_UNSIGNED_INT, ctypes.c_void_p(0))
        glBindVertexArray(0)
        self.draw_hud()

    def draw_hud(self):
        painter = QPainter(self)
        painter.setPen(Qt.GlobalColor.green)
        info = f"V: {len(self.mesh.vertices):,} | F: {len(self.mesh.indices)//3:,}"
        painter.drawText(20, 30, info)
        painter.end()
        glEnable(GL_DEPTH_TEST)

    def mat_perspective(self, fov, aspect, near, far):
        f = 1.0 / np.tan(np.radians(fov)/2)
        return np.array([[f/aspect,0,0,0], [0,f,0,0], [0,0,(far+near)/(near-far),(2*far*near)/(near-far)], [0,0,-1,0]], dtype=np.float32)
    def mat_translate(self, x, y, z):
        m = np.identity(4, dtype=np.float32); m[0,3]=x; m[1,3]=y; m[2,3]=z; return m
    def mat_rotate_x(self, a):
        c, s = np.cos(np.radians(a)), np.sin(np.radians(a))
        return np.array([[1,0,0,0], [0,c,-s,0], [0,s,c,0], [0,0,0,1]], dtype=np.float32)
    def mat_rotate_y(self, a):
        c, s = np.cos(np.radians(a)), np.sin(np.radians(a))
        return np.array([[c,0,s,0], [0,1,0,0], [-s,0,c,0], [0,0,0,1]], dtype=np.float32)

    def mouseMoveEvent(self, e):
        if self.last:
            d = e.position() - self.last
            self.ry += d.x() * 0.5; self.rx += d.y() * 0.5
            self.last = e.position(); self.update()
    def mousePressEvent(self, e): self.last = e.position()
    def wheelEvent(self, e):
        self.dist *= 0.9 ** (e.angleDelta().y()/120); self.update()

def main():
    app = QApplication(sys.argv)
    fmt = QSurfaceFormat()
    fmt.setDepthBufferSize(24)
    fmt.setVersion(3, 3)
    fmt.setProfile(QSurfaceFormat.OpenGLContextProfile.CompatibilityProfile)
    QSurfaceFormat.setDefaultFormat(fmt)
    
    win = QMainWindow()
    v = Viewer()
    win.setCentralWidget(v)
    win.resize(1000, 700)
    win.show()
    
    app.processEvents()
    if len(sys.argv) > 1:
        QTimer.singleShot(500, lambda: v.load(sys.argv[1]))
    sys.exit(app.exec())

if __name__ == "__main__":
    main()