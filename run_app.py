"""
Backend lokal untuk shell desktop Electron di folder desktop/.
Electron memilih port kosong lalu menjalankan berkas ini dengan port tersebut sebagai argumen.
Bisa juga dijalankan manual: python run_app.py 8000
"""
import os
import subprocess
import sys
import threading

import uvicorn

HOST = "127.0.0.1"


def exit_when_parent_dies(server: uvicorn.Server):
    """
    Electron memberi stdin berupa pipe yang tidak pernah ditulis. Pipe itu baru tertutup saat
    Electron mati, termasuk dibunuh paksa, jadi baca sampai EOF lalu matikan server dengan rapi.
    """
    stdin = sys.stdin or open(0, closefd=False)
    stdin.read()
    server.should_exit = True


def hide_child_consoles():
    """Exe backend tidak punya konsol, jadi Windows membuka jendela hitam untuk tiap program konsol seperti claude.exe."""
    original = subprocess.Popen.__init__

    # Pustaka asinkron mengirim creationflags=0 secara eksplisit, jadi nilainya ditambah, bukan sekadar diberi bawaan
    def init(self, *args, **kwargs):
        kwargs["creationflags"] = kwargs.get("creationflags", 0) | subprocess.CREATE_NO_WINDOW
        original(self, *args, **kwargs)

    subprocess.Popen.__init__ = init


def main():
    args = sys.argv[1:]
    watch_parent = "--exit-with-parent" in args
    ports = [a for a in args if a.isdigit()]
    port = int(ports[0]) if ports else 8000

    # Exe backend tidak punya jendela. Dibuka langsung dari Explorer cuma jadi server hantu, jadi tolak.
    if getattr(sys, "frozen", False) and not watch_parent:
        sys.exit("Buka aplikasi lewat AsistenTugasCitra.exe, bukan exe backend.")

    # Mode skrip: pindah ke folder proyek supaya .env dan berkas lokal kebaca.
    # Mode exe: Electron sudah mengatur cwd ke %LOCALAPPDATA%\AsistenTugasCitra tempat .env disimpan.
    if not getattr(sys, "frozen", False):
        os.chdir(os.path.dirname(os.path.abspath(__file__)))
    else:
        hide_child_consoles()

    # Import setelah chdir supaya load_dotenv baca .env dari folder yang benar
    from api.main import app

    # log_config=None wajib: di mode tanpa console sys.stdout itu None dan formatter bawaan uvicorn bakal crash.
    # Batas 5 detik supaya request Gemini yang masih jalan tidak menahan backend setelah jendela mati.
    server = uvicorn.Server(uvicorn.Config(app, host=HOST, port=port, log_config=None, timeout_graceful_shutdown=5))
    if watch_parent:
        threading.Thread(target=exit_when_parent_dies, args=(server,), daemon=True).start()
    server.run()


if __name__ == "__main__":
    main()
