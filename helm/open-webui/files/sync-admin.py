"""Administratorpasswort vor dem WebUI-Start mit dem Secret abgleichen."""
import os
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path


def sync_admin():
    # Input: SQLite-Datenbank und Zugangsdaten aus dem Secret.
    path = Path('/app/backend/data/webui.db')
    email = os.environ['WEBUI_ADMIN_EMAIL'].strip().lower()
    password = os.environ['WEBUI_ADMIN_PASSWORD']
    if not email or not password:
        raise RuntimeError('Administrator-Zugangsdaten fehlen.')
    if not path.is_file() or not path.stat().st_size:
        print('[INFO] Neue Datenbank: Open WebUI erstellt den Administrator.', flush=True)
        return
    with closing(sqlite3.connect(path, timeout=30)) as db:
        tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not ({'user', 'auth'} & tables):
            print('[INFO] Neue Datenbank: Open WebUI erstellt den Administrator.', flush=True)
            return
        if not {'user', 'auth'} <= tables:
            raise RuntimeError('Unvollstaendige Benutzer-Datenbank; keine Aenderung.')
        if db.execute('SELECT COUNT(*) FROM user').fetchone()[0] == 0:
            print('[INFO] Keine Benutzer: Open WebUI erstellt den Administrator.', flush=True)
            return
        # Je nach WebUI-Datenbankschema ist auth.active vorhanden oder nicht.
        auth_columns = {column[1] for column in db.execute('PRAGMA table_info(auth)')}
        query = """SELECT a.id, a.password FROM auth a JOIN user u ON u.id=a.id
            WHERE lower(a.email)=? AND lower(u.email)=? AND u.role='admin'"""
        if 'active' in auth_columns:
            query += ' AND a.active=1'
        rows = db.execute(query, (email, email)).fetchall()
        if len(rows) != 1:
            raise RuntimeError('Konfigurierter aktiver Administrator nicht eindeutig vorhanden; keine Aenderung.')
        user_id, old_hash = rows[0]
        # Verfahren: Passwort pruefen. Nur bei Abweichung den Hash ersetzen.
        import bcrypt
        if old_hash.startswith(('$2a$', '$2b$', '$2y$')):
            if bcrypt.checkpw(password.encode(), old_hash.encode()):
                print('[OK] Administratorpasswort stimmt mit Secret ueberein.', flush=True)
                return
        elif old_hash.startswith('$argon2'):
            from argon2 import PasswordHasher
            from argon2.exceptions import VerifyMismatchError
            try:
                PasswordHasher().verify(old_hash, password)
                print('[OK] Administratorpasswort stimmt mit Secret ueberein.', flush=True)
                return
            except VerifyMismatchError:
                pass
        else:
            raise RuntimeError('Unbekanntes Passwort-Hashformat; keine Aenderung.')
        if len(password.encode()) > 72:
            raise RuntimeError('Administratorpasswort ist zu lang fuer bcrypt.')
        new_hash = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
        # Output: Sicherung und aktualisierter Hash des konfigurierten Administrators.
        fd, backup_path = tempfile.mkstemp(prefix='webui-admin-', suffix='.db', dir=path.parent)
        os.close(fd)
        with closing(sqlite3.connect(backup_path)) as backup:
            db.backup(backup)
        with db:
            result = db.execute('UPDATE auth SET password=? WHERE id=? AND password=?',
                                (new_hash, user_id, old_hash))
            if result.rowcount != 1:
                raise RuntimeError('Administratorpasswort wurde zwischenzeitlich geaendert.')
        print('[OK] Administratorpasswort mit Secret synchronisiert.', flush=True)


if __name__ == '__main__':
    sync_admin()
