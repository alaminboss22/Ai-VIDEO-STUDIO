"""Safe SKILL.md extraction. Archives are inspected in memory and never extracted."""
from pathlib import PurePosixPath
import io
import re
import stat
import zipfile

MAX_MARKDOWN_BYTES = 200_000
MAX_ARCHIVE_BYTES = 5 * 1024 * 1024
MAX_ENTRIES = 100
MAX_UNCOMPRESSED_BYTES = 2 * 1024 * 1024
MAX_COMPRESSION_RATIO = 100

def _slug(value: str) -> str:
    value = value.lower().strip()
    value = re.sub(r"[^a-z0-9]+", "-", value).strip("-")
    return value[:120].strip("-") or "uploaded-skill"

def _decode_markdown(data: bytes) -> str:
    if len(data) > MAX_MARKDOWN_BYTES:
        raise ValueError("SKILL.md exceeds the 200 KB limit")
    try:
        content = data.decode("utf-8-sig").strip()
    except UnicodeDecodeError as exc:
        raise ValueError("SKILL.md must be UTF-8 text") from exc
    if not content:
        raise ValueError("SKILL.md is empty")
    return content

def import_skill_file(filename: str, data: bytes) -> tuple[str, str, str]:
    """Return (slug, display_name, markdown) for .md or .zip input."""
    if len(data) > MAX_ARCHIVE_BYTES:
        raise ValueError("Skill upload exceeds the 5 MB limit")
    suffix = PurePosixPath(filename.replace("\\\\", "/")).suffix.lower()
    if suffix == ".md":
        markdown = _decode_markdown(data)
    elif suffix == ".zip":
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                infos = archive.infolist()
                if len(infos) > MAX_ENTRIES:
                    raise ValueError("Skill archive contains too many files")
                total = 0
                candidates = []
                for info in infos:
                    name = info.filename
                    if "\\\\" in name:
                        raise ValueError("Skill archive contains an unsafe path")
                    path = PurePosixPath(name)
                    if path.is_absolute() or ".." in path.parts:
                        raise ValueError("Skill archive contains an unsafe path")
                    mode = info.external_attr >> 16
                    if stat.S_ISLNK(mode):
                        raise ValueError("Symbolic links are not allowed in Skill archives")
                    if info.is_dir():
                        continue
                    total += info.file_size
                    if total > MAX_UNCOMPRESSED_BYTES:
                        raise ValueError("Skill archive expands beyond the 2 MB limit")
                    if info.file_size and info.compress_size == 0:
                        raise ValueError("Skill archive has an invalid compression ratio")
                    if info.compress_size and info.file_size / info.compress_size > MAX_COMPRESSION_RATIO:
                        raise ValueError("Skill archive compression ratio is too high")
                    if path.name.lower() == "skill.md":
                        candidates.append(info)
                if len(candidates) != 1:
                    raise ValueError("ZIP must contain exactly one SKILL.md file")
                with archive.open(candidates[0]) as handle:
                    markdown = _decode_markdown(handle.read(MAX_MARKDOWN_BYTES + 1))
        except zipfile.BadZipFile as exc:
            raise ValueError("Uploaded ZIP archive is invalid") from exc
    else:
        raise ValueError("Only .md and .zip Skill files are supported")

    slug = _slug(PurePosixPath(filename).stem)
    name = slug.replace("-", " ").title()
    match = re.search(r"(?im)^name:\\s*(.{2,160})\\s*$", markdown)
    if match:
        name = match.group(1).strip().strip('"\\'')
    return slug, name[:160], markdown
