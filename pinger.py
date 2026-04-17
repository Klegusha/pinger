import sys
import subprocess
import re
import os
import random
import math

from PyQt5.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout,
    QLineEdit, QPushButton, QLabel, QTextEdit, QSizePolicy
)
from PyQt5.QtCore import QThread, pyqtSignal, Qt, QTimer, QUrl
from PyQt5.QtGui import QFont, QMovie, QPainter, QColor
from PyQt5.QtMultimedia import QMediaPlayer, QMediaContent


# ----------- WALIDACJA IP -----------
def is_valid_ip(ip):
    pattern = r"^(\d{1,3}\.){3}\d{1,3}$"
    if not re.match(pattern, ip):
        return False
    parts = ip.split(".")
    return all(0 <= int(p) <= 255 for p in parts)


# ----------- WĄTEK PING -----------
class PingThread(QThread):
    status_signal = pyqtSignal(str)

    def __init__(self, ip):
        super().__init__()
        self.ip = ip
        self.running = True

    def run(self):
        count_arg = "-n" if sys.platform.startswith("win") else "-c"
        while self.running:
            try:
                result = subprocess.run(
                    ["ping", count_arg, "1", self.ip],
                    capture_output=True,
                    text=True,
                    timeout=2
                )
            except subprocess.TimeoutExpired:
                self.status_signal.emit("BRAK")
                if not self.running:
                    break
                self.msleep(1000)
                continue

            output = result.stdout.lower()

            if result.returncode == 0:
                self.status_signal.emit("OK")
            else:
                self.status_signal.emit("BRAK")

            self.msleep(1000)

    def stop(self):
        self.running = False


# ----------- PARTICLE OVERLAY -----------
class ParticleOverlay(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.particles = []
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setStyleSheet("background: transparent;")
        
        self.particle_colors = [
            QColor(255, 0, 0),      # Red
            QColor(0, 255, 0),      # Green
            QColor(0, 0, 255),      # Blue
            QColor(255, 255, 0),    # Yellow
            QColor(255, 0, 255),    # Magenta
            QColor(0, 255, 255),    # Cyan
            QColor(255, 165, 0),    # Orange
            QColor(255, 192, 203),  # Pink
        ]
        
        self.particle_timer = QTimer(self)
        self.particle_timer.timeout.connect(self.update_particles)
    
    def spawn_particles(self, center_x, center_y):
        """Spawn particles from center"""
        self.particles = []
        for _ in range(150):
            angle = random.uniform(0, 2 * math.pi)
            speed = random.uniform(5, 12)
            vx = speed * math.cos(angle)
            vy = speed * math.sin(angle)
            
            particle = {
                'x': center_x,
                'y': center_y,
                'vx': vx,
                'vy': vy,
                'color': random.choice(self.particle_colors),
                'size': random.randint(4, 12),
                'life': 4000,
                'max_life': 4000
            }
            self.particles.append(particle)
        
        self.particle_timer.start(16)  # ~60 FPS
        QTimer.singleShot(4000, self.stop_particles)
    
    def stop_particles(self):
        """Stop particle animation"""
        self.particle_timer.stop()
        self.particles = []
        self.update()
    
    def update_particles(self):
        """Update particle positions and lifetimes"""
        for particle in self.particles[:]:
            particle['x'] += particle['vx']
            particle['y'] += particle['vy']
            particle['vy'] += 0.2  # gravity
            particle['life'] -= 16
            
            if particle['life'] <= 0:
                self.particles.remove(particle)
        
        self.update()
    
    def paintEvent(self, event):
        """Paint particles on the overlay"""
        if not self.particles:
            return
        
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        
        for particle in self.particles:
            opacity = particle['life'] / particle['max_life']
            color = QColor(particle['color'])
            color.setAlpha(int(255 * opacity))
            
            painter.setBrush(color)
            painter.setPen(Qt.NoPen)
            
            painter.drawEllipse(
                int(particle['x']),
                int(particle['y']),
                particle['size'],
                particle['size']
            )
        
        painter.end()
    
    def resizeEvent(self, event):
        """Resize overlay when parent resizes"""
        super().resizeEvent(event)
        self.setGeometry(self.parent().rect())
        self.raise_()


# ----------- GUI -----------
class App(QWidget):
    def __init__(self):
        super().__init__()

        self.setWindowTitle("Tester RJ45 🔌")
        self.showMaximized()

        layout = QVBoxLayout()
        layout.setContentsMargins(20, 20, 20, 20)

        # ----------- TYTUŁ -----------
        self.title = QLabel("🔌 Tester RJ45")
        self.title.setFont(QFont("Arial", 40, QFont.Bold))
        self.title.setAlignment(Qt.AlignCenter)
        self.title.setStyleSheet("color: #00d1ff;")

        # ----------- INPUT -----------
        self.ip_input = QLineEdit()
        self.ip_input.setPlaceholderText("np. 192.168.0.1")
        self.ip_input.setText("192.168.10.1")
        self.ip_input.setFont(QFont("Arial", 20))
        self.ip_input.setFixedWidth(300)
        self.ip_input.textChanged.connect(self.validate_ip)

        # ----------- STATUS -----------
        self.status = QLabel("")
        self.status.setFont(QFont("Arial", 20))
        self.status.setAlignment(Qt.AlignCenter)

        # ----------- KONSOLA -----------
        self.console = QTextEdit()
        self.console.setReadOnly(True)
        self.console.setFont(QFont("Consolas", 12))

        # ----------- GIF PANEL -----------
        self.gif_label = QLabel()
        self.gif_label.setAlignment(Qt.AlignCenter)
        self.gif_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.gif_label.setScaledContents(True)

        self.working_dir = "working"
        self.not_working_dir = "not_working"

        self.not_working_gifs = self.load_gif_paths(self.not_working_dir)
        self.working_gifs = self.load_gif_paths(self.working_dir)

        self.pair_target_working = None
        self.current_state = None
        self.current_movie = None

        # show default initial GIF for no ping (if available)
        self.set_status_gif("no")

        # ----------- PRZYCISKI -----------
        self.start_btn = QPushButton("START")
        self.stop_btn = QPushButton("STOP")

        self.start_btn.setMinimumHeight(60)
        self.stop_btn.setMinimumHeight(60)

        self.start_btn.clicked.connect(self.start_ping)
        self.stop_btn.clicked.connect(self.stop_ping)

        self.start_btn.setStyleSheet("""
            QPushButton {
                background-color: #2ecc71;
                color: white;
                border-radius: 12px;
                font-size: 18px;
            }
            QPushButton:hover {
                background-color: #27ae60;
            }
            QPushButton:disabled {
                background-color: #6d6d6d;
                color: #cccccc;
            }
        """)

        self.stop_btn.setStyleSheet("""
            QPushButton {
                background-color: #e74c3c;
                color: white;
                border-radius: 12px;
                font-size: 18px;
            }
            QPushButton:hover {
                background-color: #c0392b;
            }
            QPushButton:disabled {
                background-color: #6d6d6d;
                color: #cccccc;
            }
        """)

        self.player = QMediaPlayer()

        # ----------- SOUND PLAYLIST -----------
        self.sound_dir = "sounds"
        self.sound_files = []
        for i in range(1, 9):
            sound_path = os.path.join(self.sound_dir, f"sound_{i}.mp3")
            if os.path.exists(sound_path):
                self.sound_files.append(sound_path)

        # ----------- LAYOUT -----------
        layout.addWidget(self.title)
        layout.addSpacing(20)

        layout.addWidget(self.ip_input, alignment=Qt.AlignCenter)
        layout.addSpacing(10)

        layout.addWidget(self.status)

        main_layout = QHBoxLayout()
        main_layout.addWidget(self.console, stretch=1)
        main_layout.addWidget(self.gif_label, stretch=1)

        layout.addLayout(main_layout, stretch=3)

        btn_layout = QHBoxLayout()
        btn_layout.addWidget(self.start_btn)
        btn_layout.addWidget(self.stop_btn)

        layout.addLayout(btn_layout)

        self.setLayout(layout)

        # ----------- PARTICLE SYSTEM (OVERLAY) -----------
        self.particle_overlay = ParticleOverlay(self)
        self.particle_overlay.resize(self.size())
        self.particle_overlay.move(0, 0)
        self.particle_overlay.raise_()
        self.particle_overlay.show()

        self.thread = None
        self.connected_once = False
        self.ping_history = []
        self.current_state = None
        self.current_movie = None

        self.setStyleSheet(self.get_styles())
        self.validate_ip()  # make sure START is correct at init

    # ----------- STYLE -----------
    def get_styles(self):
        return """
        QWidget {
            background-color: #121212;
            color: white;
        }

        QLineEdit {
            background-color: #1e1e1e;
            border: 2px solid #444;
            padding: 10px;
            border-radius: 8px;
        }

        QTextEdit {
            background-color: black;
            color: #00ff88;
            border: 2px solid #333;
        }
        """

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, 'particle_overlay'):
            self.particle_overlay.setGeometry(self.rect())
            self.particle_overlay.raise_()

    def load_gif_paths(self, folder):
        gifs = []
        for i in range(1, 7):
            path = os.path.join(folder, f"gif_{i}.gif")
            if os.path.exists(path):
                gifs.append((i, path))
        return gifs

    def set_status_gif(self, state):
        if state == "no":
            if self.current_state == "no":
                return
            if not self.not_working_gifs:
                return

            idx, path = random.choice(self.not_working_gifs)
            if idx == 5:
                self.pair_target_working = 4
            elif idx == 1:
                self.pair_target_working = 3
            else:
                self.pair_target_working = None

            self.current_state = "no"
            self.current_movie = QMovie(path)
            self.gif_label.setMovie(self.current_movie)
            self.current_movie.start()

        elif state == "ok":
            if self.current_state == "ok":
                return
            if not self.working_gifs:
                return

            if self.pair_target_working is not None:
                matches = [p for p in self.working_gifs if p[0] == self.pair_target_working]
                if matches:
                    idx, path = matches[0]
                else:
                    idx, path = random.choice(self.working_gifs)
            else:
                idx, path = random.choice(self.working_gifs)

            self.pair_target_working = None
            self.current_state = "ok"
            self.current_movie = QMovie(path)
            self.gif_label.setMovie(self.current_movie)
            self.current_movie.start()

    # ----------- LOG -----------
    def log(self, text, success=None):
        if success is True:
            color = "#1f8f3a"
        elif success is False:
            color = "#a83232"
        else:
            color = "#ffffff"

        self.console.append(
            f'<span style="background-color:{color}; padding:3px;">{text}</span>'
        )


    # ----------- WALIDACJA -----------
    def validate_ip(self):
        ip = self.ip_input.text()
        if is_valid_ip(ip):
            self.status.setText("✅ Poprawny adres IP")
            self.start_btn.setEnabled(True)
        else:
            self.status.setText("❌ Niepoprawny adres IP")
            self.start_btn.setEnabled(False)

    # ----------- START -----------
    def start_ping(self):
        ip = self.ip_input.text()

        if not is_valid_ip(ip):
            self.status.setText("❌ Zły IP!")
            return

        self.console.clear()
        self.log(f"Pingowanie {ip}...")

        self.ip_input.setDisabled(True)
        self.connected_once = False
        self.ping_history = []
        self.particle_overlay.stop_particles()

        self.set_status_gif("no")

        self.thread = PingThread(ip)
        self.thread.status_signal.connect(self.update_status)
        self.thread.start()

    # ----------- STOP -----------
    def stop_ping(self):
        if self.thread:
            self.thread.stop()
            self.thread.quit()
            self.thread.wait(250)

        self.ip_input.setDisabled(False)
        self.status.setText("⏹️ Zatrzymano")
        self.log("=== STOP ===")
        self.set_status_gif("no")
        self.particle_overlay.stop_particles()

    # ----------- STATUS -----------
    def update_status(self, status):
        self.ping_history.append(status)
        if len(self.ping_history) > 2:
            self.ping_history.pop(0)

        if len(self.ping_history) == 2:
            if self.ping_history == ["OK", "OK"]:
                # Połączenie jest
                self.log("✅ Odpowiedź z hosta", success=True)
                self.status.setText("🟢 POŁĄCZONO!")
                self.set_status_gif("ok")
                if not self.connected_once:
                    self.connected_once = True
                    self.celebration()
            elif self.ping_history == ["BRAK", "BRAK"]:
                # Brak połączenia
                self.log("❌ Brak odpowiedzi", success=False)
                self.status.setText("🔴 Brak odpowiedzi...")
                self.set_status_gif("no")
                self.connected_once = False
            else:
                # Mieszane - brak połączenia
                self.status.setText("🔴 Brak odpowiedzi...")
                self.set_status_gif("no")
                self.connected_once = False
    


    # ----------- MUZYKA -----------
    def play_sound(self):
        if self.sound_files:
            sound_path = random.choice(self.sound_files)
            url = QUrl.fromLocalFile(os.path.abspath(sound_path))
            self.player.setMedia(QMediaContent(url))
            self.player.setVolume(100)
            self.player.play()
            return

        if os.path.exists("trumpet.wav"):
            url = QUrl.fromLocalFile(os.path.abspath("trumpet.wav"))
            self.player.setMedia(QMediaContent(url))
            self.player.setVolume(100)
            self.player.play()


    # ----------- EFEKT -----------
    def celebration(self):
        self.status.setText("🎉 DZIAŁA! 🎉")
        self.play_sound()
        self.start_particles()

    def start_particles(self):
        """Start particle animation from center"""
        center_x = self.width() // 2
        center_y = self.height() // 2
        self.particle_overlay.spawn_particles(center_x, center_y)


# ----------- START -----------
if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = App()
    window.showMaximized()
    sys.exit(app.exec_())