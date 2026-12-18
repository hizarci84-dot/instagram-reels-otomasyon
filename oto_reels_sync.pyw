# -*- coding: utf-8 -*-
"""
Instagram Reels Otomatik Arka Plan Klasör İzleyici ve GitHub Senkronizasyon Servisi
Masaüstündeki 'Wox Tarzı Reels (9x16)' klasörüne yeni bir video düştüğünde:
1. Dosya yazımının tamamlanmasını bekler ve REELS_VIDEOLARI klasörüne kopyalar.
2. Varsa altyazı (.ass / .srt) dosyasından konunun özetini çıkarıp reels_katalogu.json'a ekler.
3. Otomatik olarak GitHub'a (hizarci84-dot/instagram-reels-otomasyon) commit ve push yapar.
4. Saat 18:00 TSİ sonrasında GitHub Actions çalışmıyorsa ve günün paylaşımı henüz yapılmadıysa
   yerel güvenlik ağı olarak güvenli şekilde paylaşımı tamamlar.
"""

import os
import sys
import re
import time
import json
import shutil
import subprocess
import urllib.request

PROJECT_DIR = r"C:\Users\hizar\OneDrive\Desktop\projeler\INSTAGRAM REELS OTOMASYON"
SOURCE_REELS_DIR = r"C:\Users\hizar\OneDrive\Desktop\Wox Tarzı Reels (9x16)"
WOX_SUBS_DIR = r"C:\Users\hizar\OneDrive\Desktop\projeler\wox tarzı animasyon\videolar"
DEST_VIDEOS_DIR = os.path.join(PROJECT_DIR, "REELS_VIDEOLARI")
CATALOG_FILE = os.path.join(PROJECT_DIR, "reels_katalogu.json")
TRACKER_FILE = os.path.join(PROJECT_DIR, "yuklenenler.json")
LOCK_FILE = os.path.join(PROJECT_DIR, ".sync_once.lock")
GITHUB_REPO = "hizarci84-dot/instagram-reels-otomasyon"

SKIP_FILES = {
    "bolunebilme_3_9_neural.mp4",
    "dogum_gunu_paradoksu_final.mp4",
    "thales_teoremi_final.mp4",
    "pascal_fraktal_final.mp4",
    "final_ders_videosu.mp4",
    "ari_petegi_altigen_final.mp4",
    "ari_petegi_altigen_kadin.mp4",
    "ari_petegi_altigen_atakan.mp4",
}

CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0


def run_git(args):
    return subprocess.run(
        ["git"] + args,
        cwd=PROJECT_DIR,
        capture_output=True,
        text=True,
        encoding="utf-8",
        creationflags=CREATE_NO_WINDOW,
    )


def recover_stuck_rebase():
    """Sıkışmış bir git rebase durumu varsa temizleyip depoyu güvenli hale getirir."""
    rebase_merge = os.path.join(PROJECT_DIR, ".git", "rebase-merge")
    rebase_apply = os.path.join(PROJECT_DIR, ".git", "rebase-apply")
    if os.path.exists(rebase_merge) or os.path.exists(rebase_apply):
        run_git(["rebase", "--abort"])
        for p in (rebase_merge, rebase_apply):
            if os.path.exists(p):
                shutil.rmtree(p, ignore_errors=True)
        run_git(["fetch", "origin"])
        run_git(["reset", "--hard", "origin/main"])


def safe_git_pull() -> bool:
    """GitHub'dan güvenli çekme yapar; çakışma olursa rebase'i iptal edip depoyu bozmadan çıkar."""
    recover_stuck_rebase()
    res = run_git(["pull", "--rebase", "origin", "main"])
    if res.returncode != 0:
        run_git(["rebase", "--abort"])
        return False
    return True


def is_valid_json_file(path: str) -> bool:
    if not os.path.exists(path):
        return False
    try:
        with open(path, "r", encoding="utf-8") as f:
            json.load(f)
        return True
    except Exception:
        return False


def is_github_actions_running() -> bool:
    """GitHub Actions üzerinde şu an aktif/sırada bekleyen bir Reels paylaşım işi var mı kontrol eder."""
    try:
        url = f"https://api.github.com/repos/{GITHUB_REPO}/actions/runs?per_page=5"
        req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json", "User-Agent": "mufithoca-sync"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        for run in data.get("workflow_runs", []):
            if run.get("status") in ("in_progress", "queued", "requested", "waiting", "pending"):
                return True
    except Exception:
        pass
    return False


def wait_for_file_ready(filepath: str, timeout: int = 60) -> bool:
    """Dosyanın yazılmasının/kopyalanmasının tamamlanmasını bekler."""
    start = time.time()
    last_size = -1
    stable = 0
    while time.time() - start < timeout:
        if not os.path.exists(filepath):
            time.sleep(1)
            continue
        try:
            sz = os.path.getsize(filepath)
            if sz > 100 * 1024 and sz == last_size:
                stable += 1
                if stable >= 2:
                    return True
            else:
                stable = 0
            last_size = sz
        except Exception:
            stable = 0
        time.sleep(1.5)
    return False


def clean_title_from_filename(filename: str) -> str:
    name, _ = os.path.splitext(filename)
    clean = re.sub(r"^\d+[\s\-_.]*", "", name)
    clean = re.sub(r"_final(_raw)?$", "", clean, flags=re.IGNORECASE)
    clean = clean.replace("_", " ").strip()
    return re.sub(r"\s+", " ", clean).title()


def extract_summary_from_subtitles(filename: str) -> str:
    """Eğer wox tarzı animasyon klasöründe .ass altyazısı varsa ilk cümlelerinden özet çıkarır."""
    base, _ = os.path.splitext(filename)
    ass_path = os.path.join(WOX_SUBS_DIR, f"{base}.ass")
    if os.path.exists(ass_path):
        try:
            lines = []
            with open(ass_path, "r", encoding="utf-8") as f:
                for line in f:
                    if line.startswith("Dialogue:"):
                        parts = line.split(",", 9)
                        if len(parts) == 10:
                            txt = parts[9].replace("\\N", " ").replace("\\n", " ").strip()
                            txt = re.sub(r"\{[^}]*\}", "", txt).strip()
                            if txt:
                                lines.append(txt)
            if lines:
                summary = " ".join(lines[:3])
                if len(summary) > 240:
                    summary = summary[:237].rsplit(" ", 1)[0] + "..."
                return summary
        except Exception:
            pass
    return ""


def add_to_catalog_if_missing(filename: str):
    """Yeni videoyu otomatik açıklama, etkileşim sorusu ve Antalya konumuyla reels_katalogu.json'a ekler."""
    if not is_valid_json_file(CATALOG_FILE):
        return
    with open(CATALOG_FILE, "r", encoding="utf-8") as f:
        cat_data = json.load(f)

    videos = cat_data.setdefault("videos", [])
    for v in videos:
        if v.get("filename") == filename:
            return

    max_order = max((v.get("order", 0) for v in videos), default=0)
    clean_title = clean_title_from_filename(filename)
    sub_summary = extract_summary_from_subtitles(filename)
    if not sub_summary:
        sub_summary = (
            f"{clean_title} konusunun formüllerini ezberlemek yerine, "
            f"arkasındaki geometrik ve matematiksel mantığı görsel animasyonla adım adım keşfediyoruz."
        )

    new_entry = {
        "order": max_order + 1,
        "filename": filename,
        "title": f"{clean_title} | Görsel Matematik İspatı",
        "topic": "Matematik ve Geometri",
        "summary": sub_summary,
        "question": f"{clean_title} konusunda sizin aklınıza ilk hangi kural veya yöntem geliyor? Yorumlarda buluşalım! 👇",
        "hashtags": "#matematik #geometri #tytmatematik #aytmatematik #yksmatematik #lgsmatematik #görselispat #mufithocailematematik #antalya",
    }
    videos.append(new_entry)

    with open(CATALOG_FILE, "w", encoding="utf-8") as f:
        json.dump(cat_data, f, indent=2, ensure_ascii=False)


def acquire_lock() -> bool:
    """Aynı anda birden fazla senkronizasyon/paylaşım çalışmasını önler."""
    if os.path.exists(LOCK_FILE):
        try:
            age = time.time() - os.path.getmtime(LOCK_FILE)
            if age < 300:
                return False
        except Exception:
            pass
    try:
        with open(LOCK_FILE, "w", encoding="utf-8") as f:
            f.write(str(os.getpid()))
        return True
    except Exception:
        return False


def release_lock():
    try:
        if os.path.exists(LOCK_FILE):
            os.remove(LOCK_FILE)
    except Exception:
        pass


def sync_once() -> bool:
    """Masaüstündeki Wox Tarzı Reels (9x16) klasörünü tarar, yeni videoları kopyalayıp GitHub'a gönderir."""
    if not os.path.exists(SOURCE_REELS_DIR):
        return False
    if not acquire_lock():
        return False

    try:
        os.makedirs(DEST_VIDEOS_DIR, exist_ok=True)
        os.chdir(PROJECT_DIR)

        # 1. Önce GitHub'daki son durumu güvenli şekilde çek; bozuksa işlem yapma
        if not safe_git_pull():
            return False

        added_any = False
        for fname in sorted(os.listdir(SOURCE_REELS_DIR)):
            if not fname.lower().endswith(".mp4"):
                continue
            if fname in SKIP_FILES or fname.endswith(".tmp.mp4") or fname.endswith("_raw.mp4"):
                continue

            src_path = os.path.join(SOURCE_REELS_DIR, fname)
            dst_path = os.path.join(DEST_VIDEOS_DIR, fname)

            need_copy = False
            if not os.path.exists(dst_path):
                need_copy = True
            else:
                try:
                    if abs(os.path.getsize(src_path) - os.path.getsize(dst_path)) > 1024 and os.path.getmtime(src_path) > os.path.getmtime(dst_path):
                        need_copy = True
                except Exception:
                    pass

            if need_copy and wait_for_file_ready(src_path):
                shutil.copy2(src_path, dst_path)
                add_to_catalog_if_missing(fname)
                added_any = True

        # 2. Git'te yeni video değişikliği varsa commit ve push yap
        status_res = run_git(["status", "--porcelain", "REELS_VIDEOLARI", "reels_katalogu.json"])
        if status_res.stdout.strip():
            run_git(["add", "REELS_VIDEOLARI", "reels_katalogu.json"])
            run_git(["commit", "-m", "Otomatik: Yeni uretilen Wox 9x16 Reels videosu eklendi"])
            push_res = run_git(["push", "origin", "main"])
            if push_res.returncode != 0:
                if safe_git_pull():
                    run_git(["push", "origin", "main"])
            added_any = True

        # 3. Saat 18:00 TSİ sonrasında GitHub Actions aktif değilse ve günün paylaşımı yoksa yerel güvenlik ağı olarak paylaş
        try:
            from datetime import datetime, timezone, timedelta
            trt_now = datetime.now(timezone(timedelta(hours=3)))
            if trt_now.hour >= 18 or trt_now.hour < 5:
                # Önce GitHub Actions'ın şu an paylaşım yapıp yapmadığını kontrol et (çakışmayı önler)
                if is_github_actions_running():
                    return added_any
                # Son bir kez güncel yuklenenler.json çek ve geçerliliğini doğrula
                if not safe_git_pull() or not is_valid_json_file(TRACKER_FILE):
                    return added_any

                from upload_reels import is_already_uploaded_today
                done_today, _ = is_already_uploaded_today(TRACKER_FILE)
                if not done_today:
                    up_res = subprocess.run(
                        [sys.executable, os.path.join(PROJECT_DIR, "upload_reels.py")],
                        cwd=PROJECT_DIR,
                        capture_output=True,
                        creationflags=CREATE_NO_WINDOW,
                    )
                    if up_res.returncode == 0 and is_valid_json_file(TRACKER_FILE):
                        run_git(["add", "yuklenenler.json"])
                        st = run_git(["diff", "--staged", "--quiet"])
                        if st.returncode != 0:
                            run_git(["commit", "-m", "Otomatik Reels Paylasimi (Yerel 18:00 Guvenlik Agi)"])
                            push_res = run_git(["push", "origin", "main"])
                            if push_res.returncode != 0:
                                # Uzakta eşzamanlı güncelleme olduysa rebase çakışmasına düşme, temiz eşitle
                                recover_stuck_rebase()
                                run_git(["fetch", "origin"])
                                run_git(["reset", "--hard", "origin/main"])
        except Exception:
            pass

        return added_any
    finally:
        release_lock()


if __name__ == "__main__":
    if "--once" in sys.argv:
        sync_once()
        sys.exit(0)

    # Her döngüde güncel disk sürümünü (--once ile) çalıştırır;
    # böylece SKIP_FILES veya kod güncellendiğinde eski bellek sürümü çakışma yaratmaz.
    script_path = os.path.abspath(__file__)
    while True:
        try:
            subprocess.run(
                [sys.executable, script_path, "--once"],
                cwd=PROJECT_DIR,
                capture_output=True,
                creationflags=CREATE_NO_WINDOW,
            )
        except Exception:
            pass
        time.sleep(600)
