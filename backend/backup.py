"""Back up everything Minet keeps: the database and every uploaded or generated file.

    python backup.py                 writes var/backups/minet-<date-time>/
    python backup.py --out D:\\backups

The folder holds database.sql, storage.zip (pictures, audio, videos, uploads) and MANIFEST.txt. Copy it to
another machine and use restore.py there. Needs the MySQL client programs: put mysqldump on the PATH, or set
MYSQL_BIN_DIR (for XAMPP: C:\\xampp\\mysql\\bin).
"""
import argparse
import os
import shutil
import subprocess
import sys
import zipfile
from datetime import datetime
from pathlib import Path

from app import config
from app.db import database_name

ROOT = Path(__file__).resolve().parent


def mysql_tool(name: str) -> str:
    """The path of a MySQL client program, or a clear error."""
    folders = [os.getenv("MYSQL_BIN_DIR"), r"C:\xampp\mysql\bin"]
    for folder in filter(None, folders):
        for suffix in (".exe", ""):
            candidate = Path(folder) / f"{name}{suffix}"
            if candidate.is_file():
                return str(candidate)
    found = shutil.which(name)
    if found:
        return found
    sys.exit(f"Cannot find {name}. Put the MySQL client programs on the PATH or set MYSQL_BIN_DIR.")


def connection_args() -> tuple[list[str], dict]:
    args = [f"--host={os.getenv('DB_HOST', '127.0.0.1')}", f"--port={os.getenv('DB_PORT', '3306')}",
            f"--user={os.getenv('DB_USER', 'root')}"]
    env = dict(os.environ, MYSQL_PWD=os.getenv("DB_PASSWORD", ""))     # not on the command line
    return args, env


def human(size: int) -> str:
    return f"{size / 1024 / 1024:.1f} MB"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, default=ROOT / "var" / "backups", help="where to put the backup folder")
    options = parser.parse_args()

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    folder = options.out / f"minet-{stamp}"
    folder.mkdir(parents=True)
    name = database_name()

    print(f"Database '{name}' ...")
    args, env = connection_args()
    dump = folder / "database.sql"
    subprocess.run([mysql_tool("mysqldump"), *args, "--single-transaction", "--routines",
                    "--default-character-set=utf8mb4", f"--result-file={dump}", name],
                   env=env, check=True)
    print(f"  {human(dump.stat().st_size)}")

    storage = Path(config.STORAGE_ROOT)
    print(f"Files in {storage} ...")
    count = 0
    with zipfile.ZipFile(folder / "storage.zip", "w", zipfile.ZIP_STORED, allowZip64=True) as archive:
        for path in sorted(storage.rglob("*")) if storage.is_dir() else []:
            if path.is_file():
                archive.write(path, path.relative_to(storage).as_posix())
                count += 1
    print(f"  {count} files, {human((folder / 'storage.zip').stat().st_size)}")

    head = "unknown"
    try:
        from sqlalchemy import text
        from app.db import engine
        with engine.connect() as conn:
            head = conn.execute(text("SELECT version_num FROM alembic_version")).scalar() or head
    except Exception:  # noqa: BLE001  (informational only)
        pass
    (folder / "MANIFEST.txt").write_text(
        f"Minet backup {stamp}\ndatabase: {name}\nschema version: {head}\nfiles: {count}\n", encoding="utf-8")
    print(f"\nBackup written to {folder}")


if __name__ == "__main__":
    main()
