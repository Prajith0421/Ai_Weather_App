"""
Desktop launcher — opens the weather app in a native window (no browser needed).
"""
import socket
import sys
import threading
import time
import urllib.error
import urllib.request

from PySide6.QtCore import QUrl
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineSettings
from PySide6.QtWidgets import QApplication, QMainWindow
from PySide6.QtWebEngineWidgets import QWebEngineView

from app import app

HOST = "127.0.0.1"


def _free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((HOST, 0))
        return sock.getsockname()[1]


def _wait_for_server(url, timeout=15):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1):
                return True
        except (urllib.error.URLError, TimeoutError):
            time.sleep(0.15)
    return False


def _run_flask(port):
    app.run(host=HOST, port=port, debug=False, use_reloader=False, threaded=True)


class WeatherAppWindow(QMainWindow):
    def __init__(self, url):
        super().__init__()
        self.setWindowTitle("Weather App")
        self.resize(1400, 900)
        self.setMinimumSize(960, 640)

        profile = QWebEngineProfile.defaultProfile()
        settings = profile.settings()
        settings.setAttribute(
            QWebEngineSettings.WebAttribute.Accelerated2dCanvasEnabled, True
        )
        settings.setAttribute(QWebEngineSettings.WebAttribute.WebGLEnabled, False)
        settings.setAttribute(
            QWebEngineSettings.WebAttribute.ScrollAnimatorEnabled, False
        )

        page = QWebEnginePage(profile, self)
        page.featurePermissionRequested.connect(self._on_permission_requested)

        browser = QWebEngineView()
        browser.setPage(page)
        browser.setUrl(QUrl(url))
        self.setCentralWidget(browser)

    def _on_permission_requested(self, security_origin, feature):
        page = self.sender()
        if feature == QWebEnginePage.Feature.Geolocation:
            page.setFeaturePermission(
                security_origin,
                feature,
                QWebEnginePage.PermissionPolicy.PermissionGrantedByUser,
            )


def main():
    port = _free_port()
    url = f"http://{HOST}:{port}/"

    server = threading.Thread(target=_run_flask, args=(port,), daemon=True)
    server.start()

    if not _wait_for_server(url):
        raise RuntimeError("Could not start the weather app server.")

    qt_app = QApplication(sys.argv)
    window = WeatherAppWindow(url)
    window.show()
    sys.exit(qt_app.exec())


if __name__ == "__main__":
    main()
