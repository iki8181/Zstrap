# -*- coding: utf-8 -*-
"""Read the FastFlag table out of a running Roblox client.

The client keeps its flag registry as a doubly linked list behind a small
static map object. The map is marked with the float 1.0 in its first eight
bytes, every node holds a std::string name and a descriptor pointer, and the
descriptor holds a pointer to the value. This module scans the client for the
map, validates the list structure, recovers the two descriptor field offsets
from a flag whose published value is known, and exports every value RVA in the
same shape as the text offsets file.

Read-only. No handle is kept longer than one dump, and nothing here writes to
the client.
"""
import bisect
import ctypes
import struct
import time
from ctypes import wintypes

from .config import log
from .flags import (
    FLAG_PREFIX_TYPE,
    MIN_VALID_FLAGS,
    clean_flag_name,
    load_prefix_map,
    resolve_full_flag,
    split_flag_prefix,
)
from .memory import (
    _IS_WIN,
    _k32,
    _module_info,
    _ntdll,
    running_build_string,
)
from .offsets import OffsetsStore, publish_offsets

MAP_MARKER = 0x3F800000
NODE_NEXT = 0x00
NODE_PREV = 0x08
NODE_NAME = 0x10
MAX_NODES = 1 << 17
CHUNK = 4 << 20
SMALL_REGION = 512 << 20
MIN_ADDR = 0x10000
MAX_ADDR = 0x7FFFFFFFFFFF
DEFAULT_LAYOUTS = ((0x30, 0x20), (0x28, 0x30), (0x20, 0x30), (0x38, 0x28))
GETTER_OFFSETS = tuple(range(0x20, 0x100, 8))
VALUE_OFFSETS = tuple(range(0x00, 0x300, 8))
# (clean name, type, published default). One match fixes the value pointer.
PROBES = (
    ("BatchThumbnailMinWaitMs", "int", 15),
    ("TaskSchedulerTargetFps", "int", 60),
    ("MaxClients", "int", 1023),
    ("VideoCaptureMaxLongSide", "int", 9999999),
)

_MEM_COMMIT = 0x1000
_PAGE_GUARD = 0x100
_PAGE_NOACCESS = 0x01
_WRITE_PROTECT = (0x04, 0x08, 0x40, 0x80)     # RW, WRITECOPY, EXEC_RW, EXEC_WRITECOPY


class _MBI(ctypes.Structure):
    if _IS_WIN:
        _fields_ = [("BaseAddress", ctypes.c_void_p), ("AllocationBase", ctypes.c_void_p),
                    ("AllocationProtect", wintypes.DWORD), ("PartitionId", wintypes.WORD),
                    ("RegionSize", ctypes.c_size_t), ("State", wintypes.DWORD),
                    ("Protect", wintypes.DWORD), ("Type", wintypes.DWORD)]


if _IS_WIN:
    _dk32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _dk32.VirtualQueryEx.argtypes = [wintypes.HANDLE, ctypes.c_void_p,
                                     ctypes.POINTER(_MBI), ctypes.c_size_t]
    _dk32.VirtualQueryEx.restype = ctypes.c_size_t
    _dk32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    _dk32.OpenProcess.restype = wintypes.HANDLE
    _dk32.CloseHandle.argtypes = [wintypes.HANDLE]
else:
    _dk32 = None


class ReadOnlyClient:
    """Minimal read-only view of RobloxPlayerBeta.exe."""

    def __init__(self, pid):
        self.pid = int(pid)
        self.h = None
        self.base = 0
        self.size = 0
        if not (_IS_WIN and _dk32 and _ntdll):
            return
        for access in (0x0410, 0x0010, 0x0008):        # QUERY_INFORMATION|VM_READ, VM_READ, QUERY
            h = _dk32.OpenProcess(access, False, self.pid)
            if h:
                self.h = h
                break
        self.base, self.size = _module_info(self.pid, "RobloxPlayerBeta.exe")

    def ok(self):
        return bool(self.h and self.base and self.size > 0x1000000)

    def close(self):
        if self.h and _dk32:
            _dk32.CloseHandle(self.h)
        self.h = None

    def region(self, addr):
        if not self.h:
            return None
        m = _MBI()
        if not _dk32.VirtualQueryEx(self.h, ctypes.c_void_p(addr), ctypes.byref(m), ctypes.sizeof(m)):
            return None
        return {"base": int(m.BaseAddress or 0), "size": int(m.RegionSize),
                "state": int(m.State), "protect": int(m.Protect), "type": int(m.Type)}

    def read(self, addr, size):
        if not self.h or size <= 0:
            return None
        buf = ctypes.create_string_buffer(size)
        got = ctypes.c_size_t(0)
        st = _ntdll.NtReadVirtualMemory(self.h, ctypes.c_void_p(addr), buf,
                                        ctypes.c_size_t(size), ctypes.byref(got))
        if st == 0 and got.value > 0:
            return buf.raw[:got.value]
        return None

    def regions(self):
        """Committed, readable regions inside the client image, in address order."""
        end = self.base + self.size
        addr = self.base
        out = []
        while addr < end:
            r = self.region(addr)
            if not r:
                break
            base, size = r["base"], r["size"]
            if size <= 0:
                break
            prot = r["protect"]
            if (r["state"] == _MEM_COMMIT and not (prot & _PAGE_GUARD)
                    and (prot & 0xFF) != _PAGE_NOACCESS):
                out.append(r)
            addr = base + size
        return out


def _q(buf, off):
    if buf is None or off + 8 > len(buf):
        return None
    return struct.unpack_from("<Q", buf, off)[0]


def _valid(addr):
    return addr is not None and MIN_ADDR <= addr <= MAX_ADDR


def _std_string(reader, addr):
    """Decode a std::string at addr: inline up to 15 bytes, otherwise a heap pointer."""
    head = reader.read(addr, 32)
    if not head or len(head) < 32:
        return None
    size = _q(head, 0x10)
    if size is None or size < 1 or size > 200:
        return None
    if size <= 15:
        raw = head[:size]
    else:
        ptr = _q(head, 0)
        if not _valid(ptr):
            return None
        raw = reader.read(ptr, size)
        if not raw or len(raw) < size:
            return None
    try:
        text = raw.decode("latin-1")
    except Exception:
        return None
    if not text or any(ord(c) < 0x20 for c in text):
        return None
    return text


def _ident(text):
    out = "".join(c if c.isalnum() and c.isascii() else "_" for c in text)
    if not out:
        return None
    if out[0].isdigit():
        out = "_" + out
    return out


def _readable_spans(reader):
    """Every committed, readable region in the process, sorted, for cheap pointer checks."""
    spans = []
    addr = MIN_ADDR
    for _ in range(400000):
        if addr > MAX_ADDR:
            break
        r = reader.region(addr)
        if not r:
            break
        base, size = r["base"] or addr, r["size"]
        if size <= 0:
            break
        prot = r["protect"]
        if (r["state"] == _MEM_COMMIT and not (prot & _PAGE_GUARD)
                and (prot & 0xFF) != _PAGE_NOACCESS):
            spans.append((base, base + size))
        addr = base + size
    spans.sort()
    return spans


def _in_spans(spans, addr, size=16):
    i = bisect.bisect_right(spans, addr, key=lambda s: s[0]) - 1
    if i < 0:
        return False
    start, end = spans[i]
    return start <= addr and addr + size <= end


def _walk_names(reader, head, limit=600):
    """Names from the list, with a strict prev-link check. None when malformed."""
    names = []
    seen = set()
    prev = head
    node = _q(reader.read(head, 16), 0)
    if not _valid(node):
        return None
    for _ in range(limit):
        if node == head:
            break
        if not _valid(node) or node in seen:
            return None
        seen.add(node)
        buf = reader.read(node, 0x60)
        if not buf or len(buf) < 0x40:
            return None
        nxt, prv = struct.unpack_from("<QQ", buf, 0)
        if prv != prev:
            return None
        name = _std_string(reader, node + NODE_NAME)
        if name:
            names.append(name)
        prev = node
        node = nxt
        if node is None:
            return None
    if not names:
        return None
    return names


def _known_names(prefix_map, old_flags):
    out = set(prefix_map or ())
    out.update((old_flags or {}).keys())
    return out


def _check_map(reader, addr, known, min_hits=6):
    """Validate a candidate map object. Returns (head, names) or None."""
    if _q(reader.read(addr, 8), 0) != MAP_MARKER:
        return None
    head = _q(reader.read(addr + 8, 8), 0)
    if not _valid(head):
        return None
    names = _walk_names(reader, head)
    if not names:
        return None
    hits = sum(1 for n in names[:400] if clean_flag_name(_ident(n) or "") in known)
    if hits < min_hits:
        return None
    return head, names


def _value_matches(reader, ptr, ftype, expected):
    raw = reader.read(ptr, 8)
    if not raw:
        return False
    if ftype == "int":
        return struct.unpack_from("<i", raw, 0)[0] == expected
    if ftype == "bool":
        return raw[0] in (0, 1) and bool(raw[0]) == bool(expected)
    if ftype == "float":
        return abs(struct.unpack_from("<f", raw, 0)[0] - float(expected)) < 1e-6
    return False


def _find_layout(reader, head, probe_map, limit=MAX_NODES):
    """Recover (getter_off, value_off) by matching a known flag's published value."""
    end = reader.base + reader.size
    prev = head
    node = _q(reader.read(head, 16), 0)
    for _ in range(limit):
        if node == head or not _valid(node):
            return None
        buf = reader.read(node, 0x110)
        if not buf or len(buf) < 0x110:
            return None
        nxt, prv = struct.unpack_from("<QQ", buf, 0)
        if prv != prev:
            return None
        raw = _std_string(reader, node + NODE_NAME)
        ident = _ident(raw) if raw else None
        clean = clean_flag_name(ident) if ident else ""
        probe = probe_map.get(clean)
        if probe:
            ftype, expected = probe
            for getter_off in GETTER_OFFSETS:
                getter = _q(buf, getter_off)
                if not _valid(getter):
                    continue
                window = reader.read(getter, 0x300)
                if not window:
                    continue
                for value_off in VALUE_OFFSETS:
                    ptr = _q(window, value_off)
                    if not (_valid(ptr) and reader.base <= ptr < end):
                        continue
                    if _value_matches(reader, ptr, ftype, expected):
                        return getter_off, value_off
        prev = node
        node = nxt
    return None


def _scan_order(reader, spans):
    """Module image first (small, usually holds the static map), then the rest."""
    lo, hi = reader.base, reader.base + reader.size
    module = [(s, e) for s, e in spans if s >= lo and e <= hi]
    other = [(s, e) for s, e in spans if not (s >= lo and e <= hi)]
    other.sort(key=lambda se: se[0] - se[1])            # larger blocks first
    return module + other


def _find_map(reader, known, deadline, progress, old_store=None):
    """Locate the flag map. Returns (map_addr, head, names, layout, slot_rva) or None."""
    spans = _readable_spans(reader)
    if not spans:
        return None
    probe_map = {name: (ftype, value) for name, ftype, value in PROBES}

    # 1) pointer slot remembered from an earlier dump of the same install
    if old_store is not None and int(old_store.structs.get("Pointer") or 0) > 0:
        slot = reader.base + int(old_store.structs["Pointer"])
        cand = _q(reader.read(slot, 8), 0)
        if _valid(cand) and _in_spans(spans, cand):
            got = _check_map(reader, cand, known)
            if got:
                layout = _find_layout(reader, got[0], probe_map)
                if layout:
                    return cand, got[0], got[1], layout, slot - reader.base

    # 2) walk memory for the 1.0f marker
    marker = struct.pack("<Q", MAP_MARKER)
    tested = set()
    order = _scan_order(reader, spans)
    total = sum(e - s for s, e in order) or 1
    scanned = 0
    for start, end in order:
        if end - start > SMALL_REGION:
            scanned += end - start
            continue
        off = start
        while off < end:
            if time.monotonic() > deadline:
                log("dump: scan deadline reached")
                return None
            data = reader.read(off, min(CHUNK, end - off))
            if not data:
                off += 0x1000
                continue
            scanned += len(data)
            if progress:
                progress(30 + min(30, int(30 * scanned / total)), "Scanning client memory...")
            usable = len(data) - (len(data) % 8)
            pos = 0
            while True:
                idx = data.find(marker, pos)
                if idx < 0 or idx + 8 > usable:
                    break
                if idx % 8 == 0:
                    cand = off + idx
                    if cand not in tested:
                        tested.add(cand)
                        got = _check_map(reader, cand, known)
                        if got:
                            layout = _find_layout(reader, got[0], probe_map)
                            if layout:
                                if progress:
                                    progress(60, "Flag table found")
                                return cand, got[0], got[1], layout, 0
                pos = idx + 1
            off += len(data)
    return None


def _walk_flags(reader, head, getter_off, value_off, prefix_map, progress=None):
    """Walk the list and return {clean: (value_rva, full_name, type)}."""
    end = reader.base + reader.size
    out = {}
    seen = set()
    prev = head
    node = _q(reader.read(head, 16), 0)
    for count in range(MAX_NODES):
        if node == head:
            break
        if not _valid(node) or node in seen:
            break
        seen.add(node)
        buf = reader.read(node, max(0x60, getter_off + 8))
        if not buf:
            break
        nxt, prv = struct.unpack_from("<QQ", buf, 0)
        if prv != prev:
            break
        raw = _std_string(reader, node + NODE_NAME)
        ident = _ident(raw) if raw else None
        getter = _q(buf, getter_off)
        if ident and _valid(getter):
            window = reader.read(getter, value_off + 16)
            vptr = _q(window, value_off)
            if _valid(vptr) and reader.base <= vptr < end:
                clean = clean_flag_name(ident)
                if clean and clean not in out:
                    full = resolve_full_flag(clean, None, prefix_map) or ident
                    pfx, _rest = split_flag_prefix(full)
                    out[clean] = (vptr - reader.base, full, FLAG_PREFIX_TYPE.get(pfx or "", "unknown"))
        prev = node
        node = nxt
        if progress and count and count % 800 == 0:
            progress(70 + min(20, count // 600), "Reading flags: %d" % count)
    return out


def dump_offsets(pid, old_store=None, prefix_map=None, deadline=150.0, progress=None):
    """Dump the running client's flag table into an OffsetsStore, or None."""
    if not _IS_WIN:
        return None
    t0 = time.monotonic()
    deadline_at = t0 + max(30.0, float(deadline))
    pm = prefix_map if prefix_map is not None else load_prefix_map(allow_network=False)
    known = _known_names(pm, old_store.flags if old_store is not None else None)
    reader = ReadOnlyClient(pid)
    try:
        if not reader.ok():
            log("dump: cannot open client %s (handle=%s base=0x%x)" % (pid, bool(reader.h), reader.base))
            return None
        if progress:
            progress(20, "Scanning client memory...")
        found = _find_map(reader, known, deadline_at, progress, old_store)
        if not found:
            log("dump: flag table not found")
            return None
        map_addr, head, _names, layout, slot_rva = found
        if progress:
            progress(65, "Reading flags...")
        flags = _walk_flags(reader, head, layout[0], layout[1], pm, progress)
        if len(flags) < MIN_VALID_FLAGS:
            log("dump: list walk produced too few flags (%d)" % len(flags))
            return None
        st = OffsetsStore()
        st.flags = {k: {"rva": v[0], "full_name": v[1], "type": v[2]} for k, v in flags.items()}
        st.structs = {"Pointer": slot_rva if slot_rva and slot_rva > 0 else 1,
                      "ToFlag": layout[0], "ToValue": layout[1]}
        st.build = running_build_string(pid)
        st.source = "live dump"
        if not st.valid():
            return None
        st.save()
        publish_offsets(st)
        log("dump: %d flags, ToFlag=0x%x ToValue=0x%x, %.1fs" % (
            len(st.flags), layout[0], layout[1], time.monotonic() - t0))
        if progress:
            progress(100, "Dumped %d flags" % len(st.flags))
        return st
    except Exception as e:
        log("dump failed: %s" % e)
        return None
    finally:
        reader.close()


_DUMP_MEM = {}


def live_offsets(pid, old_store=None, prefix_map=None):
    """Dump once per running build; later calls reuse the result."""
    build = running_build_string(pid)
    cached = _DUMP_MEM.get(build)
    if cached is not None and cached.valid():
        return cached
    st = dump_offsets(pid, old_store, prefix_map)
    if st is not None:
        _DUMP_MEM[build] = st
    return st
