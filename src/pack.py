"""Pack a reviewed agent directory into a new .agentfile archive."""

import argparse
import io
import json
from pathlib import Path
import re
from xml.etree import ElementTree
from zlib import crc32
from zipfile import ZIP_DEFLATED, ZipFile


AVATARS = {"avatar.png", "avatar.svg"}
RESERVED_ROOT_FILES = {"manifest.json", "soul.md", "LICENSE"}
RESERVED_ROOT_DIRS = {"skills", "conversations", "memory"}
RESERVED_ROOT = {name.lower(): name for name in RESERVED_ROOT_FILES | RESERVED_ROOT_DIRS | AVATARS}
SKILL_NAME_RE = re.compile(r"^[a-z0-9](?:[a-z0-9]|-(?!-)){0,62}[a-z0-9]$|^[a-z0-9]$")
LINE_BREAK_RE = re.compile(r"[\r\n\u2028\u2029]")


def check_png(data):
    """Check the PNG envelope and chunk integrity without decoding pixels."""
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("Invalid PNG signature")
    offset = 8
    has_pixels = False
    while offset + 12 <= len(data):
        size = int.from_bytes(data[offset:offset + 4], "big")
        kind = data[offset + 4:offset + 8]
        end = offset + 8 + size
        if end + 4 > len(data):
            raise ValueError("Truncated PNG chunk")
        if crc32(data[offset + 4:end]) != int.from_bytes(data[end:end + 4], "big"):
            raise ValueError("Invalid PNG checksum")
        if offset == 8 and (kind != b"IHDR" or size != 13):
            raise ValueError("Missing PNG header")
        offset = end + 4
        if kind == b"IDAT" and size:
            has_pixels = True
        if kind == b"IEND":
            if size == 0 and has_pixels and offset == len(data):
                return
            break
    raise ValueError("Invalid PNG image data or ending")


def check_svg(content):
    if "<!DOCTYPE" in content:
        raise ValueError("SVG document types are unsupported")
    try:
        root = ElementTree.fromstring(content)
    except ElementTree.ParseError as exc:
        raise ValueError(f"Invalid avatar.svg: {exc}") from exc
    if root.tag != "{http://www.w3.org/2000/svg}svg":
        raise ValueError("Expected an SVG root with the SVG namespace")


def _no_duplicate_keys(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"Duplicate manifest key: {key}")
        obj[key] = value
    return obj


def check_manifest(data, content):
    if data.startswith(b"\xef\xbb\xbf"):
        raise ValueError("manifest.json must not contain a UTF-8 BOM")
    try:
        manifest = json.loads(content, object_pairs_hook=_no_duplicate_keys)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid manifest.json: {exc}") from exc
    if not isinstance(manifest, dict):
        raise ValueError("manifest.json must be a JSON object")
    if manifest.get("specVersion") != "0.1":
        raise ValueError("Expected a version 0.1 manifest")
    for field in ("name", "version"):
        value = manifest.get(field)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"manifest.json requires a nonblank {field}")
    if "description" in manifest:
        desc = manifest["description"]
        if not isinstance(desc, str) or not desc.strip() or LINE_BREAK_RE.search(desc):
            raise ValueError("manifest.json description must be a nonblank single-line string")
    if "requires" in manifest:
        req = manifest["requires"]
        if not isinstance(req, list) or any(not isinstance(item, str) or not item.strip() for item in req):
            raise ValueError("manifest.json requires must be an array of nonblank strings")
        if len(set(req)) != len(req):
            raise ValueError("manifest.json requires must contain distinct identifiers")


def _parse_yaml_scalar(raw):
    raw = raw.strip()
    if not raw:
        return ""
    if raw[0] == '"' and raw[-1] == '"' and len(raw) >= 2:
        try:
            return json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid double-quoted YAML scalar: {raw}") from exc
    if raw[0] == "'" and raw[-1] == "'" and len(raw) >= 2:
        return raw[1:-1].replace("''", "'")
    # Strip unquoted trailing comment preceded by whitespace.
    raw = re.sub(r"\s+#.*$", "", raw)
    return raw


def _parse_front_matter(lines, path_label):
    """Parse YAML front matter mapping with duplicate-key detection."""
    result = {}
    i = 0
    n = len(lines)
    while i < n:
        line = lines[i]
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            i += 1
            continue
        if line[0].isspace():
            raise ValueError(f"{path_label}: unexpected indentation in front matter")
        if ":" not in line:
            raise ValueError(f"{path_label}: front matter must be a key-value mapping")
        key_raw, rest = line.split(":", 1)
        key = _parse_yaml_scalar(key_raw)
        if not key:
            raise ValueError(f"{path_label}: empty front matter key")
        if key in result:
            raise ValueError(f"{path_label}: duplicate front matter key '{key}'")
        value_raw = rest.strip()
        i += 1

        # Block scalar (|, >, |-, >-, |+, >+)
        if value_raw in ("|", ">", "|-", ">-", "|+", ">+"):
            block_lines = []
            block_indent = None
            while i < n:
                nxt = lines[i]
                if not nxt.strip():
                    block_lines.append("")
                    i += 1
                    continue
                indent = len(nxt) - len(nxt.lstrip(" "))
                if indent == 0:
                    break
                if block_indent is None:
                    block_indent = indent
                block_lines.append(nxt[min(indent, block_indent):])
                i += 1
            joiner = "\n" if value_raw.startswith("|") else " "
            result[key] = joiner.join(block_lines).strip()
            continue

        # Nested block (mapping or sequence)
        if not value_raw:
            nested_lines = []
            while i < n:
                nxt = lines[i]
                if not nxt.strip() or nxt.lstrip(" ").startswith("#"):
                    i += 1
                    continue
                if not nxt[0].isspace():
                    break
                nested_lines.append(nxt)
                i += 1
            if not nested_lines:
                result[key] = ""
                continue
            if nested_lines[0].lstrip(" ").startswith("-"):
                result[key] = [item.lstrip(" ")[1:].strip() for item in nested_lines]
            else:
                nested_map = {}
                for nline in nested_lines:
                    if ":" not in nline:
                        raise ValueError(f"{path_label}: invalid nested entry under '{key}'")
                    nk_raw, nv_raw = nline.split(":", 1)
                    nk = _parse_yaml_scalar(nk_raw)
                    if nk in nested_map:
                        raise ValueError(f"{path_label}: duplicate key '{nk}' under '{key}'")
                    nested_map[nk] = _parse_yaml_scalar(nv_raw)
                result[key] = nested_map
            continue

        result[key] = _parse_yaml_scalar(value_raw)
    return result


def check_skill_md(skill_name, content):
    path_label = f"skills/{skill_name}/SKILL.md"
    lines = re.split(r"\r?\n", content)
    if not lines or lines[0] != "---":
        raise ValueError(f"{path_label}: must begin with YAML front matter")
    try:
        end_idx = lines.index("---", 1)
    except ValueError as exc:
        raise ValueError(f"{path_label}: missing closing front matter delimiter") from exc

    front_matter = _parse_front_matter(lines[1:end_idx], path_label)
    if front_matter.get("name") != skill_name:
        raise ValueError(f"{path_label}: front matter name must equal '{skill_name}'")
    desc = front_matter.get("description")
    if not isinstance(desc, str) or not desc.strip() or len(desc) > 1024:
        raise ValueError(f"{path_label}: description must be a nonblank string of at most 1024 characters")
    if "compatibility" in front_matter and not isinstance(front_matter["compatibility"], str):
        raise ValueError(f"{path_label}: compatibility must be a string")
    if "metadata" in front_matter:
        meta = front_matter["metadata"]
        if not isinstance(meta, dict) or any(
            not isinstance(k, str) or not isinstance(v, str) for k, v in meta.items()
        ):
            raise ValueError(f"{path_label}: metadata must be a string-to-string mapping")


def check_root_and_skills(root):
    root_entries = list(root.iterdir())
    root_names = set()
    avatars = []

    for entry in root_entries:
        if entry.is_symlink():
            raise ValueError(f"Conflicting path or link: {entry.name}")
        lower = entry.name.lower()
        if lower in RESERVED_ROOT:
            canonical = RESERVED_ROOT[lower]
            if entry.name != canonical:
                raise ValueError(f"Reserved root name must use exact spelling: {canonical}")
            if canonical in RESERVED_ROOT_DIRS:
                if not entry.is_dir():
                    raise ValueError(f"{canonical} must be a directory")
            elif canonical in AVATARS:
                if not entry.is_file():
                    raise ValueError(f"{canonical} must be a regular file")
                avatars.append(entry)
            else:
                if not entry.is_file():
                    raise ValueError(f"{canonical} must be a regular file")
        root_names.add(entry.name)

    for required in ("manifest.json", "soul.md"):
        if required not in root_names:
            raise ValueError(f"Missing {required}")
    if len(avatars) > 1:
        raise ValueError("Include only one profile picture")

    skills_dir = root / "skills"
    if skills_dir.exists():
        for child in sorted(skills_dir.iterdir()):
            if child.is_symlink() or not child.is_dir():
                raise ValueError(f"Each entry under skills/ must be a directory: skills/{child.name}")
            if not SKILL_NAME_RE.fullmatch(child.name):
                raise ValueError(f"Invalid skill directory name: skills/{child.name}")
            skill_mds = [p for p in child.iterdir() if p.name.lower() == "skill.md"]
            if len(skill_mds) != 1 or skill_mds[0].name != "SKILL.md" or skill_mds[0].is_symlink() or not skill_mds[0].is_file():
                raise ValueError(f"Skill directory must contain a regular SKILL.md file: skills/{child.name}")


def pack(root, output):
    root = root.resolve(strict=True)
    output_resolved = output.resolve()
    if output.suffix != ".agentfile" or output_resolved == root or root in output_resolved.parents:
        raise ValueError("Choose an .agentfile output outside the staging directory")

    check_root_and_skills(root)

    seen = set()
    buffer = io.BytesIO()
    with ZipFile(buffer, "w", ZIP_DEFLATED) as archive:
        for path in sorted(root.rglob("*")):
            rel = path.relative_to(root)
            name = rel.as_posix()
            part = path.name
            reserved = re.fullmatch(r"con|prn|aux|nul|com[1-9]|lpt[1-9]", part.split(".")[0], re.I)
            if reserved or part.endswith(".") or not re.fullmatch(r"[a-zA-Z0-9._-]+", part):
                raise ValueError(f"Invalid path: {name}")
            if name.lower() in seen or path.is_symlink():
                raise ValueError(f"Conflicting path or link: {name}")
            seen.add(name.lower())
            if path.is_dir():
                continue
            if not path.is_file():
                raise ValueError(f"Expected regular file: {name}")
            data = path.read_bytes()
            if name == "avatar.png":
                check_png(data)
                archive.writestr(name, data)
                continue
            try:
                content = data.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise ValueError(f"Invalid UTF-8 content: {name}") from exc
            if "\x00" in content:
                raise ValueError(f"Binary content: {name}")
            if name == "avatar.svg":
                check_svg(content)
            elif name == "manifest.json":
                check_manifest(data, content)
            elif name in ("soul.md", "LICENSE"):
                if not content.strip():
                    raise ValueError(f"Empty {name}")
            elif len(rel.parts) == 3 and rel.parts[0] == "skills" and rel.parts[2] == "SKILL.md":
                check_skill_md(rel.parts[1], content)
            archive.writestr(name, data)

    with output.open("xb") as target:
        target.write(buffer.getbuffer())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        pack(args.directory, args.output)
    except (ValueError, OSError) as exc:
        parser.exit(1, f"Packing failed: {exc}\n")
