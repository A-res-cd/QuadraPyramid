from hmac import compare_digest
import json
from hashlib import pbkdf2_hmac
from pathlib import Path
from secrets import token_bytes

ACCOUNTS_FILE = (
    Path(__file__).resolve().parents[1] / "assets" / "accounts" / "accounts.json"
)

def save_account(name, learner_id, password):
    accounts = {}
    if ACCOUNTS_FILE.exists():
        accounts = json.loads(ACCOUNTS_FILE.read_text(encoding="utf-8"))

    if learner_id in accounts:
        return False

    salt = token_bytes(16)
    password_hash = pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 600_000)

    accounts[learner_id] = {
        "name": name,
        "salt": salt.hex(),
        "password_hash": password_hash.hex(),
    }

    ACCOUNTS_FILE.parent.mkdir(parents=True, exist_ok=True)
    temp_file = ACCOUNTS_FILE.with_suffix(".tmp")
    temp_file.write_text(json.dumps(accounts, indent=4), encoding="utf-8")
    temp_file.replace(ACCOUNTS_FILE)
    return True


def verify_account(name, learner_id, password):
    if not ACCOUNTS_FILE.exists():
        return False

    accounts = json.loads(ACCOUNTS_FILE.read_text(encoding="utf-8"))
    account = accounts.get(learner_id)

    if account is None or account["name"].casefold() != name.strip().casefold():
        return False

    salt = bytes.fromhex(account["salt"])
    password_hash = pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 600_000)
    return compare_digest(password_hash.hex(), account["password_hash"])

def load_progress(learner_id):
    accounts = json.loads(ACCOUNTS_FILE.read_text(encoding="utf-8"))
    account = accounts[learner_id]
    cleared_rooms = {
        int(level): set(rooms)
        for level, rooms in account.get("cleared_rooms", {}).items()
    }
    return account["name"], set(account.get("obtained_books", [])), account.get("checkpoint"), cleared_rooms

def save_progress(learner_id, obtained_books, checkpoint, cleared_rooms):
    accounts = json.loads(ACCOUNTS_FILE.read_text(encoding="utf-8"))
    account = accounts[learner_id]
    account["obtained_books"] = sorted(obtained_books)
    account["checkpoint"] = checkpoint
    account["cleared_rooms"] = {
        str(level): sorted(rooms) for level, rooms in cleared_rooms.items()
    }

    temp_file = ACCOUNTS_FILE.with_suffix(".tmp")
    temp_file.write_text(json.dumps(accounts, indent=4), encoding="utf-8")
    temp_file.replace(ACCOUNTS_FILE)
