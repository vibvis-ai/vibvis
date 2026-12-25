from hashlib import file_digest
from pathlib import Path

from vibvis.models import Record


def sha256_file(path: Path) -> str:
    with path.open("rb") as file:
        return file_digest(file, "sha256").hexdigest()


def write_json(path: Path, record: Record) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as file:
        file.write(record.model_dump_json(indent=2) + "\n")
