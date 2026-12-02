"""Put a backup made by backup.py onto this machine (the database and the files).

    python restore.py var/backups/minet-20261202-120000 --yes

This REPLACES the data in the database named in .env and unpacks the files into STORAGE_ROOT. Stop the API and
the worker first. Afterwards it brings the database up to the latest schema (alembic upgrade head).
Needs the MySQL client programs (see backup.py).
"""
import argparse
import subprocess
import sys
import zipfile
from pathlib import Path

from app import config
from app.db import database_name
from backup import connection_args, mysql_tool


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("backup", type=Path, help="a folder made by backup.py")
    parser.add_argument("--yes", action="store_true", help="confirm that the existing data may be replaced")
    options = parser.parse_args()

    dump, files = options.backup / "database.sql", options.backup / "storage.zip"
    if not dump.is_file() or not files.is_file():
        sys.exit(f"{options.backup} is not a Minet backup (database.sql and storage.zip are missing).")
    name, storage = database_name(), Path(config.STORAGE_ROOT)
    if not options.yes:
        sys.exit(f"This replaces the database '{name}' and the files in {storage}. Run again with --yes to go ahead.")

    args, env = connection_args()
    print(f"Database '{name}' ...")
    subprocess.run([mysql_tool("mysql"), *args, "-e",
                    f"CREATE DATABASE IF NOT EXISTS `{name}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"],
                   env=env, check=True)
    with open(dump, "rb") as handle:
        subprocess.run([mysql_tool("mysql"), *args, "--default-character-set=utf8mb4", name],
                       stdin=handle, env=env, check=True)

    print(f"Files into {storage} ...")
    storage.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(files) as archive:
        root = storage.resolve()
        for member in archive.infolist():
            target = (storage / member.filename).resolve()
            if root not in target.parents and target != root:      # never write outside the storage folder
                sys.exit(f"Refusing an unsafe path in the backup: {member.filename}")
        archive.extractall(storage)
    print(f"  {len(archive.infolist())} files")

    print("Updating the database to the latest version ...")
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True,
                   cwd=Path(__file__).resolve().parent)
    print("\nRestored. Start the API and the worker.")


if __name__ == "__main__":
    main()
