"""Read Sims 3 package files and decompress EA RefPack resources.

Sims 3 ``.package`` files use Database Packaged File (DBPF) 2.0.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass
from pathlib import Path

NMAP_TYPE = 0x0166038C  # name map: instance id → readable name
COMPRESSED = 0xFFFF  # index entry's compression field for RefPack


@dataclass(frozen=True)
class ResourceKey:
    """Identify a resource by its type, group, and instance IDs."""

    type: int
    group: int
    instance: int


@dataclass(frozen=True)
class IndexEntry:
    """Locate a resource and describe its stored and decoded sizes."""

    offset: int
    size: int  # stored (possibly compressed) size
    mem_size: int  # size after decompression
    compressed: bool


def read_package_index(path: Path) -> dict[ResourceKey, IndexEntry]:
    """Read the DBPF 2.0 resource index of one package."""
    with path.open("rb") as f:
        header = f.read(96)
        is_dbpf = header[:4] == b"DBPF"
        if not is_dbpf or struct.unpack_from("<I", header, 4)[0] != 2:
            raise ValueError(f"{path} is not a Sims 3 (DBPF 2.0) package")
        count = struct.unpack_from("<I", header, 36)[0]
        size = struct.unpack_from("<I", header, 44)[0]
        position = struct.unpack_from("<I", header, 64)[0]
        f.seek(position)
        data = f.read(size)

    # A set bit indicates a field shared by all entries and stored once.
    flags = struct.unpack_from("<I", data, 0)[0]
    pos = 4
    constant: list[int | None] = []
    for bit in range(8):
        if flags >> bit & 1:
            constant.append(struct.unpack_from("<I", data, pos)[0])
            pos += 4
        else:
            constant.append(None)

    index = {}
    for _ in range(count):
        fields = []
        for value in constant:
            if value is None:
                value = struct.unpack_from("<I", data, pos)[0]
                pos += 4
            fields.append(value)
        type_, group, inst_hi, inst_lo, offset, size, mem_size, comp = fields
        key = ResourceKey(type_, group, inst_hi << 32 | inst_lo)
        index[key] = IndexEntry(
            offset,
            size & 0x7FFFFFFF,
            mem_size,
            comp & 0xFFFF == COMPRESSED,
        )
    return index


def refpack_decompress(src: bytes) -> bytes:
    """Decompress data in EA's RefPack (QFS) format."""
    flags = src[0]
    if src[1] != 0xFB:
        raise ValueError("Not RefPack data")
    width = 4 if flags & 0x80 else 3
    size = int.from_bytes(src[2 : 2 + width], "big")
    i = 2 + width
    if flags & 0x01:  # a second size field we don't need
        i += width

    out = bytearray()
    while i < len(src):
        b0 = src[i]
        if b0 < 0x80:
            b1 = src[i + 1]
            i += 2
            literal = b0 & 3
            count = ((b0 & 0x1C) >> 2) + 3
            distance = ((b0 & 0x60) << 3) + b1 + 1
        elif b0 < 0xC0:
            b1, b2 = src[i + 1], src[i + 2]
            i += 3
            literal = b1 >> 6
            count = (b0 & 0x3F) + 4
            distance = ((b1 & 0x3F) << 8) + b2 + 1
        elif b0 < 0xE0:
            b1, b2, b3 = src[i + 1], src[i + 2], src[i + 3]
            i += 4
            literal = b0 & 3
            count = ((b0 & 0x0C) << 6) + b3 + 5
            distance = ((b0 & 0x10) << 12) + (b1 << 8) + b2 + 1
        elif b0 < 0xFC:  # literal run only
            literal = ((b0 & 0x1F) << 2) + 4
            out += src[i + 1 : i + 1 + literal]
            i += 1 + literal
            continue
        else:  # end of stream, with up to 3 trailing literals
            literal = b0 & 3
            out += src[i + 1 : i + 1 + literal]
            break
        out += src[i : i + literal]
        i += literal
        # Copies can overlap their source, so copy one byte at a time.
        for _ in range(count):
            out.append(out[-distance])

    if len(out) != size:
        raise ValueError(
            f"RefPack size mismatch: got {len(out)}, expected {size}",
        )
    return bytes(out)


def read_resource(path: Path, entry: IndexEntry) -> bytes:
    """Read the indexed resource and decompress it when needed."""
    with path.open("rb") as f:
        f.seek(entry.offset)
        data = f.read(entry.size)
    return refpack_decompress(data) if entry.compressed else data


def parse_nmap(data: bytes) -> dict[int, str]:
    """Map instance IDs to names."""
    count = struct.unpack_from("<I", data, 4)[0]
    pos, names = 8, {}
    for _ in range(count):
        instance, length = struct.unpack_from("<QI", data, pos)
        name_bytes = data[pos + 12 : pos + 12 + length]
        names[instance] = name_bytes.decode("utf-8", "replace")
        pos += 12 + length
    return names


class PackageSet:
    """Read several packages as one, preferring later packages.

    This allows DeltaBuild patches to override base-game resources.
    """

    def __init__(self, paths: list[Path]):
        """Index packages in order and collect resource names."""
        self._where: dict[ResourceKey, tuple[Path, IndexEntry]] = {}
        self.names: dict[int, str] = {}
        for path in paths:
            index = read_package_index(path)
            for key, entry in index.items():
                self._where[key] = (path, entry)
                if key.type == NMAP_TYPE:
                    self.names.update(parse_nmap(read_resource(path, entry)))
        self._by_name: dict[tuple[int, str], ResourceKey] = {}
        for key in self._where:
            name = self.names.get(key.instance)
            if name is not None:
                self._by_name.setdefault((key.type, name), key)

    def __contains__(self, key: ResourceKey) -> bool:
        """Return whether the packages contain the resource key."""
        return key in self._where

    def get(self, key: ResourceKey) -> bytes:
        """Read the bytes of the resource identified by the key."""
        path, entry = self._where[key]
        return read_resource(path, entry)

    def keys(self, type_: int) -> list[ResourceKey]:
        """Return the resource keys of the requested type."""
        return [k for k in self._where if k.type == type_]

    def name(self, key: ResourceKey) -> str | None:
        """Return the name for a resource or None if it is unnamed."""
        return self.names.get(key.instance)

    def find(self, type_: int, name: str) -> ResourceKey:
        """Look up a resource key by type and name."""
        try:
            return self._by_name[(type_, name)]
        except KeyError:
            raise KeyError(
                f"No resource of type {type_:#010x} named {name!r}",
            ) from None
