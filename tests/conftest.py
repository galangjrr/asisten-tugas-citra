import os
import tempfile

from tools import paths

# Diganti sebelum modul lain mengimpor STORAGE_DIR, supaya naskah contoh dari tes tidak muncul di Riwayat asli
_storage = tempfile.TemporaryDirectory(prefix="atc-test-", ignore_cleanup_errors=True)
paths.STORAGE_DIR = os.path.join(_storage.name, "storage")
