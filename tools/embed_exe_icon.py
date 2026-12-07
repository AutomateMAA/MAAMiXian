"""Replace a Windows executable's icon groups with the packaged ICO."""

import ctypes as ct
from ctypes import wintypes as wt
from pathlib import Path
import struct
import sys


RT_ICON = 3
RT_GROUP_ICON = 14
LOAD_LIBRARY_AS_DATAFILE = 2
ICO_HEADER = struct.Struct("<HHH")
ICO_ENTRY = struct.Struct("<BBBBHHII")
GROUP_ENTRY = struct.Struct("<BBBBHHIH")

kernel32 = ct.WinDLL("kernel32", use_last_error=True)
NAME_CALLBACK = ct.WINFUNCTYPE(wt.BOOL, wt.HMODULE, ct.c_void_p, ct.c_void_p, ct.c_ssize_t)
LANG_CALLBACK = ct.WINFUNCTYPE(
    wt.BOOL, wt.HMODULE, ct.c_void_p, ct.c_void_p, wt.WORD, ct.c_ssize_t
)


def bind(name, result, *args):
    function = getattr(kernel32, name)
    function.restype = result
    function.argtypes = args
    return function


load_module = bind("LoadLibraryExW", wt.HMODULE, wt.LPCWSTR, wt.HANDLE, wt.DWORD)
free_module = bind("FreeLibrary", wt.BOOL, wt.HMODULE)
enum_names = bind("EnumResourceNamesW", wt.BOOL, wt.HMODULE, ct.c_void_p, NAME_CALLBACK, ct.c_ssize_t)
enum_languages = bind(
    "EnumResourceLanguagesW", wt.BOOL, wt.HMODULE, ct.c_void_p, ct.c_void_p, LANG_CALLBACK, ct.c_ssize_t
)
begin_update = bind("BeginUpdateResourceW", wt.HANDLE, wt.LPCWSTR, wt.BOOL)
update = bind(
    "UpdateResourceW", wt.BOOL, wt.HANDLE, ct.c_void_p, ct.c_void_p, wt.WORD, ct.c_char_p, wt.DWORD
)
end_update = bind("EndUpdateResourceW", wt.BOOL, wt.HANDLE, wt.BOOL)


def check(result):
    if not result:
        raise ct.WinError(ct.get_last_error())
    return result


def resource_pointer(name):
    if isinstance(name, str):
        return ct.cast(ct.c_wchar_p(name), ct.c_void_p)
    return name


def resources(exe, kind):
    found = []
    module = check(load_module(str(exe), None, LOAD_LIBRARY_AS_DATAFILE))

    @NAME_CALLBACK
    def collect_name(_module, _kind, name, _parameter):
        found.append((name if name <= 0xFFFF else ct.wstring_at(name), []))
        return True

    try:
        check(enum_names(module, kind, collect_name, 0))
        for name, languages in found:
            @LANG_CALLBACK
            def collect_language(_module, _kind, _name, language, _parameter):
                languages.append(language)
                return True

            check(enum_languages(module, kind, resource_pointer(name), collect_language, 0))
    finally:
        free_module(module)
    return found


def read_icon(path):
    data = path.read_bytes()
    reserved, kind, count = ICO_HEADER.unpack_from(data)
    directory_end = ICO_HEADER.size + count * ICO_ENTRY.size
    if reserved or kind != 1 or not count or directory_end > len(data):
        raise ValueError(f"Invalid ICO directory: {path}")
    images = []
    for index in range(count):
        *fields, size, offset = ICO_ENTRY.unpack_from(data, ICO_HEADER.size + index * ICO_ENTRY.size)
        if not size or offset < directory_end or offset + size > len(data):
            raise ValueError(f"Invalid ICO image {index + 1}: {path}")
        images.append((fields, data[offset:offset + size]))
    return images


def embed_icon(exe, icon):
    images = read_icon(icon)
    groups = resources(exe, RT_GROUP_ICON)
    used_ids = {resource_id for resource_id, _ in resources(exe, RT_ICON)}
    free_ids = (number for number in range(1, 0x10000) if number not in used_ids)
    image_ids = [next(free_ids) for _ in images]
    group = ICO_HEADER.pack(0, 1, len(images)) + b"".join(
        GROUP_ENTRY.pack(*fields, len(image), image_id)
        for image_id, (fields, image) in zip(image_ids, images, strict=True)
    )

    transaction = check(begin_update(str(exe), False))
    try:
        for language in {language for _, languages in groups for language in languages}:
            for image_id, (_, image) in zip(image_ids, images, strict=True):
                check(update(transaction, RT_ICON, image_id, language, image, len(image)))
        for name, languages in groups:
            for language in languages:
                check(update(transaction, RT_GROUP_ICON, resource_pointer(name), language, group, len(group)))
    except BaseException:
        end_update(transaction, True)
        raise
    check(end_update(transaction, False))


if __name__ == "__main__":
    executable, icon_file = map(Path, sys.argv[1:])
    embed_icon(executable.resolve(strict=True), icon_file)
