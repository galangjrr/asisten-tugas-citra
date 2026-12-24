import os
import json
from typing import Dict, Any, List, Optional

from tools.errors import log_error
from tools.paths import STORAGE_DIR
TASKS_DIR = os.path.join(STORAGE_DIR, "tasks")


def get_tasks_dir() -> str:
    """Mengembalikan direktori penyimpanan berkas JSON tugas dan memastikan foldernya ada."""
    os.makedirs(TASKS_DIR, exist_ok=True)
    return TASKS_DIR


import re


def sanitize_task_id(task_id: str) -> str:
    """Membersihkan ID tugas dari karakter berbahaya untuk mencegah celah path traversal."""
    return re.sub(r"[^a-zA-Z0-9_\-]", "", str(task_id or "")).strip()


def save_task_to_disk(task_id: str, task: Dict[str, Any]) -> str:
    """
    Menyimpan data tugas lengkap ke berkas JSON lokal secara atomik.
    Membuat draf tugas tetap utuh dan tahan terhadap interupsi listrik atau crash mendadak.
    """
    clean_id = sanitize_task_id(task_id)
    if not clean_id or not isinstance(task, dict):
        return ""

    target_dir = get_tasks_dir()
    filepath = os.path.join(target_dir, f"{clean_id}.json")
    temp_filepath = os.path.join(target_dir, f"{clean_id}.tmp")

    try:
        # Tulis ke berkas sementara terlebih dahulu
        with open(temp_filepath, "w", encoding="utf-8") as f:
            json.dump(task, f, ensure_ascii=False, indent=2)
        # Ganti berkas target secara atomik agar tidak ada kondisi berkas setengah tertulis
        os.replace(temp_filepath, filepath)
        return filepath
    except Exception as e:
        log_error(f"simpan naskah {clean_id}", e)
        if os.path.exists(temp_filepath):
            try:
                os.remove(temp_filepath)
            except OSError:
                pass
        return ""


def load_task_from_disk(task_id: str) -> Optional[Dict[str, Any]]:
    """
    Membaca data tugas dari berkas JSON lokal jika tidak ada di memori RAM.
    """
    clean_id = sanitize_task_id(task_id)
    if not clean_id:
        return None

    filepath = os.path.join(TASKS_DIR, f"{clean_id}.json")
    if not os.path.exists(filepath):
        return None

    try:
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, dict):
                return data
    except Exception as e:
        print(f"Peringatan: Gagal membaca berkas tugas {filepath}: {e}")

    return None


def delete_task_from_disk(task_id: str) -> bool:
    """Menghapus berkas tugas. False kalau berkasnya memang tidak ada."""
    clean_id = sanitize_task_id(task_id)
    filepath = os.path.join(TASKS_DIR, f"{clean_id}.json")
    if not clean_id or not os.path.exists(filepath):
        return False
    os.remove(filepath)
    return True


def list_saved_tasks(limit: int = 500) -> List[Dict[str, Any]]:
    """Mengambil tugas tersimpan, yang terakhir disimpan paling atas. Berkas rusak dilewati."""
    # shortcut: tiap berkas dibaca utuh dan hanya 500 terbaru yang tampil, buat indeks terpisah kalau daftar mulai lambat
    with os.scandir(get_tasks_dir()) as entries:
        files = [(e.stat().st_mtime, e.name[:-5]) for e in entries if e.name.endswith(".json")]
    files.sort(reverse=True)
    saved = []
    for saved_at, task_id in files:
        if len(saved) == limit:
            break
        task = load_task_from_disk(task_id)
        if task and task.get("title") and task.get("sections"):
            saved.append({**task, "task_id": task_id, "saved_at": saved_at})
    return saved
