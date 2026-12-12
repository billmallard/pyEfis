#  Copyright (c) 2026 MakerPlane
#
#  This program is free software; you can redistribute it and/or modify
#  it under the terms of the GNU General Public License as published by
#  the Free Software Foundation; either version 2 of the License, or
#  (at your option) any later version.
#
#  This program is distributed in the hope that it will be useful,
#  but WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#  GNU General Public License for more details.
#
#  You should have received a copy of the GNU General Public License
#  along with this program; if not, write to the Free Software
#  Foundation, Inc., 59 Temple Place - Suite 330, Boston, MA 02111-1307, USA.

"""Which build this device runs (BRF15).

Three lines -- pyEfis, fix-gateway and pyefis-data -- each naming the package
version and the build: the ``baseline-YYYY-MM-DD`` tag at the installed
commit, else the commit itself, else "unknown". The About screen shows them
and the startup log writes them, so a service history can record the
configuration of each installation. Nothing here leaves the device.

Each package reports its own identity; pyEfis never reconstructs another's:

* pyEfis reads its own: the git checkout it was loaded from (the benches and
  most builders run a checkout), else the PEP 610 ``direct_url.json`` pip
  records for an install from a git URL. A checkout with tracked files that
  differ from the commit says "(modified)": a patch-deployed tree is not that
  commit, and the record must not claim it is.
* fix-gateway publishes ``GATEWAY_VERSION`` and ``GATEWAY_BUILD`` on the FIX
  bus. A gateway that predates ``GATEWAY_BUILD`` shows "build unknown".
* pyefis-data writes an ``updater`` block (``version``, ``build``) into the
  ``status.json`` the Data Status screen already reads. An updater that
  predates the block shows "unknown".

Every reader here never raises; anything it cannot read is "unknown".
"""

import functools
import json
import logging
import re
import subprocess
from pathlib import Path

import pyefis

log = logging.getLogger(__name__)

UNKNOWN = "unknown"

BASELINE_TAG = "baseline-*"
_BASELINE_RE = re.compile(r"baseline-\d{4}-\d{2}-\d{2}(-\d+)?")
_SHA_RE = re.compile(r"[0-9a-f]{40}")
SHORT_SHA = 12

GATEWAY_VERSION_KEY = "GATEWAY_VERSION"
GATEWAY_BUILD_KEY = "GATEWAY_BUILD"


def _git(cwd, *args):
    """stdout of ``git -C cwd args``, or None on any failure."""
    try:
        r = subprocess.run(["git", "-C", str(cwd), *args],
                           capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def _baseline_sort_key(tag):
    # baseline-2026-11-30-2 is the second cut of that day: after the first.
    m = _BASELINE_RE.fullmatch(tag)
    return (tag[:19], int(m.group(1)[1:]) if m and m.group(1) else 1)


def git_build(module_file):
    """The build of the git checkout ``module_file`` is tracked in, or None.

    None when the file is not tracked by a repository (an installed copy in
    site-packages, even one inside some other checkout), or git is missing.
    A baseline tag at HEAD wins over the commit; with several, the latest.
    """
    path = Path(module_file).resolve()
    here = path.parent
    if _git(here, "ls-files", "--error-unmatch", path.name) is None:
        return None
    sha = _git(here, "rev-parse", "HEAD")
    if not sha or not _SHA_RE.fullmatch(sha):
        return None
    tags = [t for t in (_git(here, "tag", "--points-at", "HEAD",
                             "--list", BASELINE_TAG) or "").split()
            if _BASELINE_RE.fullmatch(t)]
    build = (max(tags, key=_baseline_sort_key) if tags
             else f"commit {sha[:SHORT_SHA]}")
    dirty = _git(here, "status", "--porcelain", "--untracked-files=no")
    if dirty is None or dirty:
        build += " (modified)"
    return build


def installed_build(dist_name):
    """The commit pip recorded for an install from a git URL (PEP 610), or
    None. A requested revision that is a baseline tag is reported as the tag.
    An install from an index or a plain directory records no commit."""
    try:
        from importlib import metadata
        raw = metadata.distribution(dist_name).read_text("direct_url.json")
        info = json.loads(raw).get("vcs_info") if raw else None
    except Exception:
        return None
    if not isinstance(info, dict):
        return None
    rev, sha = info.get("requested_revision"), info.get("commit_id")
    if isinstance(rev, str) and _BASELINE_RE.fullmatch(rev):
        return rev
    if isinstance(sha, str) and _SHA_RE.fullmatch(sha):
        return f"commit {sha[:SHORT_SHA]}"
    return None


def package_build(dist_name, module_file):
    """git checkout first (an editable install points at one), then the
    installed-package record, then None."""
    return git_build(module_file) or installed_build(dist_name)


@functools.lru_cache(maxsize=1)
def pyefis_build():
    """pyEfis's own build, read once: the code in memory does not change when
    the checkout under it is pulled, so neither does the answer."""
    return package_build("pyEfis", pyefis.__file__)


def _text(v):
    return v.strip() if isinstance(v, str) and v.strip() else None


def gateway_identity(db):
    """``(version, build)`` from the gateway's FIX keys, each None when the
    key is absent, unset or not readable. ``db`` is the FIX client database
    (``pyavtools.fix.db``) or None. Never blocks waiting for the bus. The
    value alone decides: the gateway writes these once at start, and an
    unwritten string key reads empty."""
    out = []
    for key in (GATEWAY_VERSION_KEY, GATEWAY_BUILD_KEY):
        try:
            out.append(_text(db.get_item(key, wait=False).value))
        except Exception:
            out.append(None)
    return tuple(out)


def data_identity(status):
    """``(version, build)`` from the ``updater`` block of a parsed status
    document, each None when absent or the wrong type."""
    block = status.get("updater") if isinstance(status, dict) else None
    if not isinstance(block, dict):
        return (None, None)
    return (_text(block.get("version")), _text(block.get("build")))


def line(name, version, build):
    """``"pyEfis 2.2.1, baseline-2026-12-03"``; "build unknown" when only the
    version is known; ``"fix-gateway unknown"`` when neither is."""
    if version is None and build is None:
        return f"{name} {UNKNOWN}"
    if version is None:
        return f"{name} version {UNKNOWN}, {build}"
    return f"{name} {version}, {build or 'build ' + UNKNOWN}"


def lines(db=None, status=None):
    """The three identity lines, pyEfis first. Never raises."""
    return [
        line("pyEfis", pyefis.__version__, pyefis_build()),
        line("fix-gateway", *gateway_identity(db)),
        line("pyefis-data", *data_identity(status)),
    ]
