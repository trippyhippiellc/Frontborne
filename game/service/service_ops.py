"""Operations helpers for the Frontborne service: structured logging, redaction,
backup and restore. Standard library only.

Log lines never include session tokens, passwords, admin tokens or signing seeds.
The redact() helper is the last line of defence for messages that might carry them.
"""

import json
import logging
import logging.handlers
import os
import re
import shutil
import time
import zipfile
from pathlib import Path

REDACT_PATTERNS = (
    (re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._~+/=-]+"), r"\1[redacted]"),
    (re.compile(r"(?i)(\"?(?:password|new_password|old|token|admin_token|seed|pubkey)\"?\s*[:=]\s*\"?)[^\",\s}]+"), r"\1[redacted]"),
    (re.compile(r"(?i)(x-admin-token\s*[:=]\s*)[^\s,}]+"), r"\1[redacted]"),
)

BACKUP_FILES = ("frontborne.json", "frontborne.json.bak", "signing_key.json",
                "server_nonces.json", "admin_token.txt")


def redact(text):
    value = str(text)
    for pattern, replacement in REDACT_PATTERNS:
        value = pattern.sub(replacement, value)
    return value


class JsonFormatter(logging.Formatter):
    def format(self, record):
        entry = {
            "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(record.created)),
            "level": record.levelname,
            "logger": record.name,
            "message": redact(record.getMessage()),
        }
        for key in ("client", "method", "path", "status", "duration_ms"):
            value = getattr(record, key, None)
            if value is not None:
                entry[key] = value
        if record.exc_info:
            entry["error"] = redact(self.formatException(record.exc_info))
        return json.dumps(entry, ensure_ascii=True)


def setup_logging(log_file="", verbose=True):
    """Configure the 'frontborne' logger. A log file rotates at 5 MB and keeps 5 old files."""
    logger = logging.getLogger("frontborne")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        try:
            handler.close()
        except Exception:
            pass
    if log_file:
        path = Path(log_file)
        path.parent.mkdir(parents=True, exist_ok=True)
        handler = logging.handlers.RotatingFileHandler(str(path), maxBytes=5 * 1024 * 1024, backupCount=5, encoding="utf-8")
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)
    if verbose or not log_file:
        stream = logging.StreamHandler()
        stream.setFormatter(JsonFormatter())
        logger.addHandler(stream)
    return logger


def backup_data(data_dir, out_path):
    """Zip the database, backup copy, signing key, nonce list and admin token into out_path."""
    data = Path(data_dir)
    db_file = data / "frontborne.json"
    if not db_file.is_file():
        return False, "No frontborne.json in that data folder."
    try:
        json.loads(db_file.read_text(encoding="utf-8"))
    except Exception:
        return False, "The database is not valid JSON; fix or restore it before taking a backup."
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    temp = out.with_name(".%s.tmp" % out.name)
    try:
        with zipfile.ZipFile(str(temp), "w", zipfile.ZIP_DEFLATED) as archive:
            for name in BACKUP_FILES:
                source = data / name
                if source.is_file():
                    archive.write(str(source), arcname=name)
        os.replace(str(temp), str(out))
        try:
            os.chmod(str(out), 0o600)
        except OSError:
            pass
    except OSError as exc:
        try:
            temp.unlink()
        except OSError:
            pass
        return False, "Backup failed: %s" % exc
    return True, "Backup written to %s." % out


def restore_data(data_dir, backup_path):
    """Restore frontborne.json from a backup zip after validating it. Never deletes live data.

    The current database is kept as frontborne.pre-restore.json (plus a timestamped backup).
    A missing signing key in the data folder is restored from the zip; an existing key is kept.
    """
    source = Path(backup_path)
    if not source.is_file():
        return False, "Backup file not found: %s" % source
    data = Path(data_dir)
    data.mkdir(parents=True, exist_ok=True)
    try:
        with zipfile.ZipFile(str(source), "r") as archive:
            names = set(archive.namelist())
            if "frontborne.json" not in names:
                return False, "That zip has no frontborne.json."
            raw = archive.read("frontborne.json")
            try:
                db = json.loads(raw.decode("utf-8"))
            except Exception:
                return False, "The backup database is not valid JSON."
            if not isinstance(db, dict) or not isinstance(db.get("accounts"), dict):
                return False, "The backup database has no accounts table."
            stamp = time.strftime("%Y%m%d-%H%M%S", time.gmtime())
            current = data / "frontborne.json"
            if current.is_file():
                keep = data / ("frontborne.pre-restore-%s.json" % stamp)
                shutil.copy2(str(current), str(keep))
                shutil.copy2(str(current), str(data / "frontborne.pre-restore.json"))
            temp = data / (".restore.%d.tmp" % os.getpid())
            try:
                with open(str(temp), "wb") as handle:
                    handle.write(raw)
                    handle.flush()
                    os.fsync(handle.fileno())
                os.replace(str(temp), str(current))
            finally:
                if temp.exists():
                    try:
                        temp.unlink()
                    except OSError:
                        pass
            key_file = data / "signing_key.json"
            if not key_file.is_file() and "signing_key.json" in names:
                key_bytes = archive.read("signing_key.json")
                json.loads(key_bytes.decode("utf-8"))
                key_file.write_bytes(key_bytes)
                try:
                    os.chmod(str(key_file), 0o600)
                except OSError:
                    pass
    except (OSError, zipfile.BadZipFile) as exc:
        return False, "Restore failed: %s" % exc
    accounts = len(db.get("accounts", {}))
    return True, "Restored %d accounts from %s. Signing key was kept if one already existed." % (accounts, source)
