"""
Read-only opener for the sqlite data packs (PACKRD1, AER-7291).

Every SVS/map pack reader follows the same contract: construction never
raises, and a pack that cannot be read reports ``ready`` False so its layer
draws nothing. Before this module each reader hand-rolled its own open and
most only checked that the *file* existed. A truncated or wrong-kind pack
then opened "fine", reported ``ready``, and raised ``OperationalError`` on
every query -- inside the SVS GL draw that counts as a GL failure and takes
the SVS down for the session.

``open_pack`` refuses such a pack at open, with one log line:

* the file must exist -- it is opened ``mode=ro``, so a missing path is
  never created as an empty database;
* the sqlite header must be intact and the file at least as long as the
  page count the header records (a cheap, exact truncation check -- an
  integrity scan of a 500 MB water pack would cost seconds on a Pi);
* every expected table must be present;
* when the pack carries a ``pack_meta`` table (makerplane-data's
  self-describing header), its ``kind`` must be one this reader accepts.
  A pack without ``pack_meta`` predates it and is accepted.

``PackReader`` is the base the reader classes inherit: ``_open_pack`` sets
``self._con`` and ``ready`` reports whether it is open.
"""

from __future__ import annotations

import logging
import os
import sqlite3
import struct
import threading
import weakref
from pathlib import Path

log = logging.getLogger(__name__)

_SQLITE_MAGIC = b"SQLite format 3\x00"


class PackError(Exception):
    """Why a pack was refused; the message is the one log line."""


def _check_header(path: Path) -> None:
    """Raise PackError unless *path* starts with a valid sqlite header and
    is not shorter than the database size the header records."""
    size = path.stat().st_size
    with open(path, "rb") as f:
        hdr = f.read(100)
    if len(hdr) < 100 or not hdr.startswith(_SQLITE_MAGIC):
        raise PackError("not an sqlite database")
    page_size = struct.unpack(">H", hdr[16:18])[0]
    if page_size == 1:
        page_size = 65536
    change_counter, page_count = struct.unpack(">II", hdr[24:32])
    valid_for = struct.unpack(">I", hdr[92:96])[0]
    # The in-header page count is authoritative only when the version-valid-
    # for number matches the change counter (sqlite >= 3.7.0 writers), and
    # a live WAL can hold pages the main file does not yet have.
    if (valid_for == change_counter and page_count
            and not os.path.exists(str(path) + "-wal")
            and size < page_size * page_count):
        raise PackError("truncated (%d of %d bytes)"
                        % (size, page_size * page_count))


def connect_ro(path, **kwargs) -> sqlite3.Connection:
    """``sqlite3.connect`` read-only: a reader never writes a pack, and a
    missing path raises instead of being created as an empty database."""
    return sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro",
                           uri=True, **kwargs)


def current_packs(kind_dir, filename) -> list[Path]:
    """Every per-provider pack installed under *kind_dir*, sorted:
    ``<kind_dir>/<pack id>/current/<filename>``.

    The updater installs each cycle of such a pack in its own directory
    beside ``current`` and flips ``current`` to the effective one, so a
    staged next cycle or a leftover old one sits next to it. Only
    ``current`` is read (BRF2)."""
    return sorted(p for p in Path(kind_dir).glob("*/current/" + filename)
                  if p.is_file())


def open_pack(path, tables, kinds, *, name,
              check_same_thread=False, missing_level=logging.INFO):
    """Open the sqlite pack at *path* read-only, or return None.

    *tables* are the tables the reader queries; *kinds* the ``pack_meta``
    kinds it accepts. *name* prefixes the single log line written when the
    pack is refused (*missing_level* when there is no file, WARNING for a
    file that is there but unusable; an empty *path* means "not configured"
    and logs at DEBUG only). Never raises."""
    if not path:
        log.debug("%s: no pack path configured -- disabled", name)
        return None
    p = Path(path)
    if not p.is_file():
        log.log(missing_level, "%s: %s not found -- disabled", name, p)
        return None
    con = None
    try:
        _check_header(p)
        con = connect_ro(p, check_same_thread=check_same_thread)
        have = {r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type IN ('table', 'view')")}
        missing = [t for t in tables if t not in have]
        if missing:
            raise PackError("no %s table" % ", ".join(missing))
        if "pack_meta" in have:
            row = con.execute(
                "SELECT value FROM pack_meta WHERE key = 'kind'").fetchone()
            if row is not None and kinds and row[0] not in kinds:
                raise PackError("pack kind %r, expected %s"
                                % (row[0], " or ".join(kinds)))
        for t in tables:
            con.execute('SELECT 1 FROM "%s" LIMIT 1' % t).fetchall()
        return con
    except (PackError, sqlite3.Error, OSError) as e:
        log.warning("%s: refusing %s: %s -- disabled", name, p, e)
        if con is not None:
            con.close()
        return None


class SharedPack:
    """One open pack connection and the lock its statements run under.

    Readers of the same pack from different widgets (the SVS and the
    map's layers) hold one of these instead of a connection each
    (BRF10). The connection is used from several worker threads, so a
    reader runs each statement -- execute and fetch -- under ``lock``."""

    __slots__ = ("con", "lock", "__weakref__")

    def __init__(self, con):
        self.con = con
        self.lock = threading.Lock()

    def __del__(self):
        try:
            self.con.close()
        except Exception:
            pass


_shared_packs: "weakref.WeakValueDictionary" = weakref.WeakValueDictionary()
_shared_packs_lock = threading.Lock()


def open_pack_shared(path, tables, kinds, *, name,
                     missing_level=logging.INFO):
    """``open_pack`` through a per-process registry: every caller asking
    for the same file with the same tables and kinds gets the same
    ``SharedPack``, for as long as any of them holds it. Returns None
    when the pack cannot be opened (logged once per attempt, as
    ``open_pack``). Never raises."""
    if not path:
        log.debug("%s: no pack path configured -- disabled", name)
        return None
    try:
        key = (str(Path(path).resolve()), tuple(tables), tuple(kinds))
    except OSError:
        key = (str(path), tuple(tables), tuple(kinds))
    with _shared_packs_lock:
        shared = _shared_packs.get(key)
        if shared is not None:
            return shared
        con = open_pack(path, tables, kinds, name=name,
                        missing_level=missing_level)
        if con is None:
            return None
        shared = SharedPack(con)
        _shared_packs[key] = shared
        return shared


class PackReader:
    """Base for the construct-never-raises pack readers.

    Subclasses set ``TABLES`` and ``KINDS`` and call ``_open_pack`` from
    ``__init__``; queries guard on ``ready``. ``SHARED`` readers take
    their connection from ``open_pack_shared`` and must run each
    statement under ``self._lock``."""

    TABLES: tuple = ()
    KINDS: tuple = ()
    MISSING_LEVEL = logging.INFO
    SHARED = False

    _con: sqlite3.Connection | None = None
    _shared: SharedPack | None = None

    def _open_pack(self, path) -> bool:
        if self.SHARED:
            self._shared = open_pack_shared(
                path, self.TABLES, self.KINDS, name=type(self).__name__,
                missing_level=self.MISSING_LEVEL)
            self._con = self._shared.con if self._shared else None
            self._lock = (self._shared.lock if self._shared
                          else threading.Lock())
            return self._con is not None
        self._lock = threading.Lock()
        self._con = open_pack(path, self.TABLES, self.KINDS,
                              name=type(self).__name__,
                              missing_level=self.MISSING_LEVEL)
        return self._con is not None

    @property
    def ready(self) -> bool:
        return self._con is not None
