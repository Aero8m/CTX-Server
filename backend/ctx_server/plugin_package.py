"""Read plugin archives as data. Qt still performs its full install-time validation."""

import io
import json
import posixpath
import re
import stat
import struct
import unicodedata
import zipfile
import zlib
from urllib.parse import urlsplit

from PIL import Image, ImageOps

from .errors import APIError

MAX_PACKAGE = 32 * 1024 * 1024
MAX_CONTENT = 16 * 1024 * 1024
MAX_ENTRIES = 512
MAX_ICON_BYTES = 1024 * 1024
MAX_ICON_DIMENSION = 2048
ICON_OUTPUT_MAX = 256
ICON_FORMATS = {"PNG", "JPEG", "ICO", "BMP", "WEBP"}
ICON_NAME = re.compile(r"[A-Za-z][A-Za-z0-9]{0,127}")
PLUGIN_ID = r"[a-z][a-z0-9-]*(?:\.[a-z][a-z0-9-]*)+"
VERSION = r"[0-9]+\.[0-9]+\.[0-9]+(?:-[a-zA-Z0-9.-]+)?"
RESERVED = re.compile(r"CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|COM[0-9¹²³]|LPT[0-9¹²³]", re.I)
PERMISSIONS = {
    "courses": ("read",),
    "profiles": ("read-current", "write-current"),
    "settings": ("read", "write", "read-config", "write-config"),
    "restrictedSettings": ("read", "write"),
}


def invalid(message):
    return APIError("invalid_plugin_package", message, 422)


def path_parts(path):
    parts = path.split("/")
    if (
        len(path.encode("utf-16-le")) > 8192
        or re.search(r'[<>:"\\|?*\x00-\x1f]', path)
        or any(
            not part
            or len(part.encode("utf-16-le")) > 510
            or part.endswith((".", " "))
            or RESERVED.fullmatch(part.split(".", 1)[0].strip())
            for part in parts
        )
    ):
        raise invalid("插件包包含无效路径")
    return parts


def zip64_extra(extra):
    while extra:
        if len(extra) < 4:
            return True
        kind, size = struct.unpack_from("<HH", extra)
        if kind == 1 or size > len(extra) - 4:
            return True
        extra = extra[4 + size :]
    return False


def entry_data(package, info, name, central):
    offset = info.header_offset
    if not 0 <= offset <= central - 30:
        raise invalid("插件包 ZIP 条目偏移无效")
    fields = struct.unpack_from("<4s5H3I2H", package, offset)
    signature, _, flags, method, _, _, crc, compressed, size, name_size, extra_size = fields
    name_start = offset + 30
    extra_start = name_start + name_size
    start = extra_start + extra_size
    end = start + info.compress_size
    if (
        signature != b"PK\x03\x04"
        or flags != info.flag_bits
        or method != info.compress_type
        or end > central
        or package[name_start:extra_start] != name.encode("utf-8")
        or zip64_extra(package[extra_start:start])
    ):
        raise invalid("插件包 ZIP 本地条目无效")
    expected = (info.CRC, info.compress_size, info.file_size)
    declared = (crc, compressed, size)
    if flags & 8:
        if any(value not in (0, target) for value, target in zip(declared, expected, strict=True)):
            raise invalid("插件包 ZIP 条目大小或 CRC 不一致")
        descriptors = (end + 4, end) if package[end : end + 4] == b"PK\x07\x08" else (end,)
        for descriptor in descriptors:
            if descriptor + 12 <= central and struct.unpack_from("<3I", package, descriptor) == expected:
                return start, end, descriptor + 12
        raise invalid("插件包 ZIP 数据描述无效")
    if declared != expected:
        raise invalid("插件包 ZIP 条目大小或 CRC 不一致")
    return start, end, end


def archive_files(archive, package):
    entries = archive.infolist()
    end = package.rfind(b"PK\x05\x06", max(0, len(package) - 65557))
    if end < 0 or len(package) - end < 22:
        raise invalid("插件包 ZIP 结束记录无效")
    disk, start_disk, local_count, count, central_size, central, comment = struct.unpack_from(
        "<4H2IH", package, end + 4
    )
    if (
        disk
        or start_disk
        or count != local_count
        or count != len(entries)
        or central + central_size != end
        or end + 22 + comment != len(package)
        or not 1 <= count <= MAX_ENTRIES
    ):
        raise invalid("插件包 ZIP 目录无效或超过 512 项")
    files, paths, intervals = {}, {}, []
    total = 0
    for entry in entries:
        name = entry.orig_filename
        if not entry.flag_bits & 0x800:
            name = name.encode("cp437").decode("utf-8")
        directory = name.endswith("/")
        mode = stat.S_IFMT(entry.external_attr >> 16)
        flag_mask = 0x808 | (6 if entry.compress_type == zipfile.ZIP_DEFLATED else 0)
        if (
            entry.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
            or entry.flag_bits & ~flag_mask
            or zip64_extra(entry.extra)
            or entry.external_attr & 0x400
            or (entry.external_attr & 0x10 and not directory)
            or mode not in (0, stat.S_IFDIR if directory else stat.S_IFREG)
            or (directory and entry.file_size)
        ):
            raise invalid("插件包包含链接、特殊文件、加密或不支持的 ZIP 条目")
        if entry.compress_type == zipfile.ZIP_STORED and entry.file_size != entry.compress_size:
            raise invalid("插件包 ZIP 大小无效")
        total += entry.file_size
        if total > MAX_CONTENT:
            raise invalid("插件包解压后超过 16 MiB")
        parts = path_parts(name.removesuffix("/"))
        for index in range(1, len(parts) + 1):
            path = "/".join(parts[:index])
            is_directory = index < len(parts) or directory
            key = unicodedata.normalize("NFC", path).casefold().upper()
            existing = paths.get(key)
            explicit = index == len(parts)
            if existing and (existing[:2] != (path, is_directory) or (existing[2] and explicit)):
                raise invalid("插件包路径重复或发生文件与目录冲突")
            paths[key] = (path, is_directory, explicit or (existing is not None and existing[2]))
        if len(paths) > MAX_ENTRIES:
            raise invalid("插件包超过 512 项")
        start, finish, interval_end = entry_data(package, entry, name, central)
        intervals.append((entry.header_offset, interval_end))
        compressed = memoryview(package)[start:finish]
        if entry.compress_type == zipfile.ZIP_DEFLATED:
            inflater = zlib.decompressobj(-zlib.MAX_WBITS)
            content = inflater.decompress(compressed, entry.file_size + 1)
            if not inflater.eof or inflater.unused_data or inflater.unconsumed_tail:
                raise invalid("插件包 ZIP 压缩数据无效或超出声明大小")
        else:
            content = compressed
        if len(content) != entry.file_size or zlib.crc32(content) != entry.CRC:
            raise invalid("插件包 ZIP 解压大小或 CRC 不符")
        if not directory:
            files[name] = (
                entry.file_size,
                bytes(content) if name.split("/")[-1] == "manifest.json" else None,
                entry,
            )
    previous_end = 0
    for start, finish in sorted(intervals):
        if start < previous_end:
            raise invalid("插件包 ZIP 条目重叠")
        previous_end = finish
    if "manifest.json" not in files:
        roots = {path.split("/", 1)[0] for path, _, _ in paths.values()}
        if len(roots) != 1:
            raise invalid("插件包必须只包含一个插件")
        wrapper = roots.pop()
        files = {name.removeprefix(wrapper + "/"): entry for name, entry in files.items()}
    return files


def validate_origin(value):
    if not isinstance(value, str):
        return False
    try:
        url = urlsplit(value)
        port = url.port
        return (
            url.scheme in ("http", "https")
            and bool(url.hostname)
            and url.username is None
            and url.password is None
            and not url.path
            and not url.query
            and not url.fragment
            and port != (443 if url.scheme == "https" else 80)
            and value == f"{url.scheme}://{url.netloc.lower()}"
            and not any(char.isspace() for char in value)
        )
    except ValueError:
        return False


def validate_permissions(permissions):
    if not isinstance(permissions, dict):
        raise invalid("插件权限必须是对象")
    for key, value in permissions.items():
        if key in PERMISSIONS and value in PERMISSIONS[key]:
            continue
        if key == "notifications" and isinstance(value, bool):
            continue
        if key == "network" and isinstance(value, dict):
            origins = value.get("origins")
            if isinstance(origins, list) and len(origins) <= 32 and all(map(validate_origin, origins)):
                continue
        raise invalid("插件声明了未知或无效的权限")


def resource(files, path, limit):
    if not isinstance(path, str):
        return False
    info = files.get(posixpath.normpath(path))
    return info is not None and info[0] <= limit


def validate_contributions(contributions, files, permissions):
    if not isinstance(contributions, dict) or contributions.keys() - {
        "pages",
        "courseBarComponents",
        "actions",
        "mainPage",
    }:
        raise invalid("插件贡献声明无效")
    page_ids = set()
    for kind in ("pages", "courseBarComponents", "actions"):
        entries = contributions.get(kind, [])
        if not isinstance(entries, list) or len(entries) > 32:
            raise invalid("插件贡献列表无效")
        ids = set()
        for entry in entries:
            if not isinstance(entry, dict):
                raise invalid("插件贡献无效")
            entry_id, name = entry.get("id"), entry.get("name")
            if (
                not isinstance(entry_id, str)
                or not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_-]{0,63}", entry_id)
                or entry_id in ids
                or not isinstance(name, str)
                or not name.strip()
            ):
                raise invalid("插件贡献 ID 或名称无效")
            ids.add(entry_id)
            if kind == "actions":
                required = entry.get("requiredPermissions")
                description = entry.get("description")
                timeout = entry.get("timeoutMs", 1000)
                if (
                    not isinstance(description, str)
                    or not description.strip()
                    or not isinstance(required, list)
                    or any(not isinstance(key, str) or key not in permissions for key in required)
                    or type(timeout) not in (int, float)
                    or not 100 <= timeout <= 60000
                    or timeout % 1
                    or any(not isinstance(entry.get(key), dict) for key in ("inputSchema", "outputSchema"))
                ):
                    raise invalid("插件动作声明无效")
                continue
            if kind == "pages":
                page_ids.add(entry_id)
                purpose = entry.get("purpose")
                if purpose not in ("function", "settings"):
                    raise invalid("插件页面用途无效")
                layout = "settings" if purpose == "settings" else "content"
                if entry.get("layoutPreset", layout) != layout:
                    raise invalid("插件页面版式无效")
            elif "layoutPreset" in entry:
                raise invalid("插件组件版式无效")
            if "settingsLayoutPreset" in entry and (
                kind == "pages" or "settingsUi" not in entry or entry["settingsLayoutPreset"] != "settings"
            ):
                raise invalid("插件设置版式无效")
            if not resource(files, entry.get("ui"), 1024 * 1024) or (
                "settingsUi" in entry and not resource(files, entry["settingsUi"], 1024 * 1024)
            ):
                raise invalid("插件 UI 文件不存在或超过 1 MiB")
    main_page = contributions.get("mainPage")
    if (page_ids and (not isinstance(main_page, str) or main_page not in page_ids)) or (
        not page_ids and "mainPage" in contributions
    ):
        raise invalid("插件主页面声明无效")


def _resolve_icon(manifest, files, archive):
    if "sidebarIcon" in manifest:
        sidebar_icon = manifest.get("sidebarIcon")
        if not isinstance(sidebar_icon, str) or not ICON_NAME.fullmatch(sidebar_icon):
            raise invalid("插件侧栏图标名称无效")
    if "icon" not in manifest:
        return "PuzzlePiece", None
    icon = manifest.get("icon")
    if not isinstance(icon, str) or not icon.strip() or len(icon) > 256:
        raise invalid("插件图标无效")
    if ICON_NAME.fullmatch(icon):
        return ("PuzzlePiece" if icon == "None" else icon), None
    if (
        icon.startswith(("/", "\\"))
        or icon.endswith("/")
        or ":" in icon
        or "\\" in icon
        or re.search(r'[<>:"\\|?*\x00-\x1f]', icon)
    ):
        raise invalid("插件图标必须使用有效图标名称或包内相对图片路径")
    normalized = posixpath.normpath(icon)
    if normalized in ("", ".", "..") or normalized.startswith(("../", "/")) or ".." in normalized.split("/"):
        raise invalid("插件图标图片路径无效或越界")
    info = files.get(normalized)
    if info is None or not 0 < info[0] <= MAX_ICON_BYTES:
        raise invalid("插件图标文件不存在、为空或超过 1 MiB")
    raw_bytes = archive.read(info[2])
    if len(raw_bytes) != info[0]:
        raise invalid("插件图标读取失败")
    try:
        with Image.open(io.BytesIO(raw_bytes)) as image:
            if image.format not in ICON_FORMATS:
                raise invalid("插件图标仅支持 PNG、JPG、ICO、BMP 或 WebP 图片")
            width, height = image.size
            if not (0 < width <= MAX_ICON_DIMENSION and 0 < height <= MAX_ICON_DIMENSION):
                raise invalid("插件图标图片尺寸无效或超过 2048×2048")
            image.load()
            converted = ImageOps.exif_transpose(image).convert("RGBA")
            converted.thumbnail((ICON_OUTPUT_MAX, ICON_OUTPUT_MAX), Image.Resampling.LANCZOS)
            output = io.BytesIO()
            converted.save(output, format="PNG", optimize=True)
            return None, output.getvalue()
    except APIError:
        raise
    except Exception as error:
        raise invalid("插件图标图片无法解码或格式无效") from error


def package_metadata(package):
    if not 0 < len(package) <= MAX_PACKAGE:
        raise invalid("插件包为空或超过 32 MiB")
    try:
        with zipfile.ZipFile(io.BytesIO(package)) as archive:
            files = archive_files(archive, package)
            if "manifest.json" not in files or files["manifest.json"][0] > 64 * 1024:
                raise invalid("插件清单不存在或超过 64 KiB")
            manifest = json.loads(files["manifest.json"][1].decode("utf-8"))
            if (
                not isinstance(manifest, dict)
                or manifest.get("manifestVersion") != 3
                or manifest.get("apiVersion") != 2
            ):
                raise invalid("市场支持清单 v3 和插件 API v2")
            plugin_id, name, version = (manifest.get(key) for key in ("id", "name", "version"))
            if (
                not isinstance(plugin_id, str)
                or len(plugin_id) > 128
                or not re.fullmatch(PLUGIN_ID, plugin_id)
                or any(RESERVED.fullmatch(part) for part in plugin_id.split("."))
                or not isinstance(name, str)
                or not name.strip()
                or len(name.encode("utf-16-le", "surrogatepass")) > 256
                or not isinstance(version, str)
                or len(version) > 128
                or not re.fullmatch(VERSION, version)
            ):
                raise invalid("插件 ID、名称或版本无效")
            if not resource(files, manifest.get("entry"), 2 * 1024 * 1024):
                raise invalid("插件入口不存在、越界或超过 2 MiB")
            icon_name, icon_png = _resolve_icon(manifest, files, archive)
    except APIError:
        raise
    except (ValueError, RuntimeError, zipfile.BadZipFile, OSError, OverflowError, zlib.error) as error:
        raise invalid("插件包 ZIP 或 manifest.json 无效") from error
    permissions = manifest.get("permissions", {})
    validate_permissions(permissions)
    validate_contributions(manifest.get("contributions", {}), files, permissions)
    description = manifest.get("description")
    result = {
        "plugin_id": plugin_id,
        "name": name,
        "version": version,
        "description": description if isinstance(description, str) else "",
        "icon": icon_name,
        "icon_image": icon_png is not None,
        "permissions": permissions,
        "course_bar_components": [
            {
                "id": component["id"],
                "name": component["name"][:128],
                "preview_text": component.get("previewText", "")[:160]
                if isinstance(component.get("previewText"), str) else "",
            }
            for component in manifest.get("contributions", {}).get("courseBarComponents", [])
        ],
        "manifest_version": 3,
        "api_version": 2,
    }
    try:
        json.dumps(result, ensure_ascii=False, allow_nan=False).encode("utf-8")
    except (ValueError, UnicodeError) as error:
        raise invalid("插件清单包含无效字符或数值") from error
    return result, icon_png


def manifest_for(package):
    return package_metadata(package)[0]
