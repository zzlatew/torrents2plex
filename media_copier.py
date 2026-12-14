#!/usr/bin/env python3
"""media-copier: copies finished torrents from /source to a Plex library in /media.

Standard library only. Never deletes or moves anything; the only rename is
of its own ".partial" file to the final name.
"""
import os
import re
import shutil
import sys
import time

SOURCE = os.environ.get("SOURCE_DIR", "/source")
DEST = os.environ.get("DEST_DIR", "/media")
STATE = os.environ.get("STATE_DIR", "/state")
SCAN_INTERVAL = int(os.environ.get("SCAN_INTERVAL", "60"))
MIN_FREE_GB = float(os.environ.get("MIN_FREE_GB", "50"))
DRY_RUN = os.environ.get("DRY_RUN", "true").strip().lower() not in ("false", "0", "no", "off")

CATEGORIES = {"tv": "TV", "movies": "Movies"}
VIDEO_EXT = {".mkv", ".mp4", ".avi", ".m4v", ".ts"}
SUB_EXT = {".srt", ".sub", ".ass"}
CHUNK = 8 * 1024 * 1024

EP_RE = re.compile(r"\bS(\d{1,2})[ .]?E(\d{1,3})(?:-?E(\d{1,3}))?\b", re.I)
SEASON_RE = re.compile(r"\bS(\d{1,2})\b|\bSeason[ .]?(\d{1,2})\b", re.I)
YEAR_RE = re.compile(r"(?<!\d)(19\d\d|20\d\d)(?!\d)")
# Tags that mark the end of a title when no SxxEyy/year is present
TAG_RE = re.compile(r"\b(2160p|1080p|720p|480p|4k|uhd|web-?dl|webrip|bluray|bdrip|hdr|hdr10|dv|x264|x265|h264|h265|hevc|complete)\b", re.I)
SUB_LANG_RE = re.compile(r"\.([a-z]{2,3}(?:[.-](?:forced|sdh|cc))?)$", re.I)


def log(msg):
    print(time.strftime("%Y-%m-%d %H:%M:%S"), msg, flush=True)


def clean(text):
    text = re.sub(r"[._]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip(" -[]()")
    return text


def _cut(name, match):
    return clean(name[: match.start()]) if match else None


def parse_show(name):
    """Return the show name from a release/file name (extension optional)."""
    base = clean(name)
    for rx in (EP_RE, SEASON_RE):
        m = rx.search(base)
        if m and m.start() > 0:
            return clean(base[: m.start()])
    m = TAG_RE.search(base)
    if m and m.start() > 0:
        return clean(base[: m.start()])
    return base


def parse_episode(name):
    """Return (season, episode_tag) like (1, 'S01E07') or (None, None)."""
    m = EP_RE.search(clean(name))
    if not m:
        return None, None
    season = int(m.group(1))
    tag = "S%02dE%02d" % (season, int(m.group(2)))
    if m.group(3):
        tag += "-E%02d" % int(m.group(3))
    return season, tag


def parse_season(name):
    m = SEASON_RE.search(clean(name))
    if not m:
        return None
    return int(m.group(1) or m.group(2))


def parse_movie(name):
    """Return 'Title (Year)' or 'Title'."""
    base = clean(name)
    years = list(YEAR_RE.finditer(base))
    # Use the last year that isn't at the very start (handles "2001 A Space Odyssey 1968")
    years = [y for y in years if y.start() > 0]
    if years:
        y = years[-1]
        return "%s (%s)" % (clean(base[: y.start()]), y.group(1))
    m = TAG_RE.search(base)
    if m and m.start() > 0:
        return clean(base[: m.start()])
    return base


def safe(name):
    return re.sub(r'[<>:"/\\|?*]', "", name).strip() or "Unknown"


def is_sample(path):
    return any("sample" in part.lower() for part in path.split(os.sep))


def list_files(item_path):
    """Yield (abs_path, rel_path_inside_item) for wanted files."""
    if os.path.isfile(item_path):
        if not is_sample(os.path.basename(item_path)):
            yield item_path, os.path.basename(item_path)
        return
    for root, dirs, files in os.walk(item_path):
        dirs[:] = sorted(d for d in dirs if "sample" not in d.lower())
        for f in sorted(files):
            if "sample" in f.lower():
                continue
            ext = os.path.splitext(f)[1].lower()
            if ext in VIDEO_EXT or ext in SUB_EXT:
                full = os.path.join(root, f)
                yield full, os.path.relpath(full, item_path)


def total_size(item_path):
    if os.path.isfile(item_path):
        return os.path.getsize(item_path)
    size = 0
    for root, _, files in os.walk(item_path):
        for f in files:
            try:
                size += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
    return size


def sub_suffix(filename):
    """'Show.S01E01.en.forced.srt' -> '.en.forced' (language tag kept for Plex)."""
    stem = os.path.splitext(filename)[0]
    m = SUB_LANG_RE.search(stem)
    if m and not TAG_RE.fullmatch(m.group(1)):
        return "." + m.group(1).lower()
    return ""


def target_for(category, item_name, file_path, rel):
    """Return destination path for one file, or None if not wanted."""
    fname = os.path.basename(file_path)
    ext = os.path.splitext(fname)[1].lower()
    if ext not in VIDEO_EXT and ext not in SUB_EXT:
        return None
    suffix = sub_suffix(fname) if ext in SUB_EXT else ""

    if category == "tv":
        show = parse_show(item_name)
        season, ep = parse_episode(fname)
        if ep is None:
            season, ep = parse_episode(item_name)
        if season is None:
            season = parse_season(rel) or parse_season(item_name)
        if ep:
            new = "%s %s%s%s" % (show, ep, suffix, ext)
        else:
            new = "%s%s%s" % (clean(os.path.splitext(fname)[0]), suffix, ext)
        season_dir = "Season %02d" % season if season is not None else "Specials"
        return os.path.join(DEST, "TV", safe(show), season_dir, safe(new))

    title = parse_movie(item_name)
    return os.path.join(DEST, "Movies", safe(title), safe("%s%s%s" % (title, suffix, ext)))


# ---------- state ----------

def state_file():
    return os.path.join(STATE, "copied.txt")


def load_copied():
    copied = set()
    try:
        with open(state_file(), encoding="utf-8") as fh:
            for line in fh:
                line = line.rstrip("\n")
                if line:
                    copied.add(line)
    except FileNotFoundError:
        pass
    return copied


def mark_copied(key):
    with open(state_file(), "a", encoding="utf-8") as fh:
        fh.write(key + "\n")


# ---------- copy ----------

def free_bytes(path):
    return shutil.disk_usage(path).free


def copy_one(src, dst):
    """Copy src -> dst via dst.partial. Returns True if copied."""
    partial = dst + ".partial"
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    with open(src, "rb") as fin, open(partial, "wb") as fout:
        while True:
            buf = fin.read(CHUNK)
            if not buf:
                break
            fout.write(buf)
        fout.flush()
        os.fsync(fout.fileno())
    shutil.copystat(src, partial)
    if os.path.exists(dst):  # appeared meanwhile: leave our .partial, never overwrite
        log("SKIP     target appeared during copy, left %s" % partial)
        return False
    os.rename(partial, dst)
    return True


def process_item(category, item_name, item_path, size, copied):
    key = "%s/%s\t%d" % (category, item_name, size)
    files = list(list_files(item_path))
    plan = []
    for f, rel in files:
        dst = target_for(category, item_name, f, rel)
        if dst:
            plan.append((f, dst, os.path.getsize(f)))
    if not plan:
        log("SKIP     %s/%s: no video/subtitle files" % (category, item_name))
        if not DRY_RUN:
            mark_copied(key)
        copied.add(key)
        return

    need = sum(s for f, d, s in plan if not os.path.exists(d))
    os.makedirs(DEST, exist_ok=True) if not DRY_RUN else None
    free = free_bytes(DEST)
    if free - need < MIN_FREE_GB * 1024 ** 3:
        log("SKIP     %s/%s: low disk space (free %.1f GB, need %.1f GB, keep %.0f GB)"
            % (category, item_name, free / 1024 ** 3, need / 1024 ** 3, MIN_FREE_GB))
        return

    ok = True
    for src, dst, s in plan:
        rel_dst = os.path.relpath(dst, DEST)
        if os.path.exists(dst):
            log("SKIP     %s: target exists, not overwriting" % rel_dst)
            continue
        if DRY_RUN:
            log("DRY-RUN  would copy %s -> %s (%.2f GB)" % (os.path.relpath(src, SOURCE), rel_dst, s / 1024 ** 3))
            continue
        try:
            if copy_one(src, dst):
                log("COPIED   %s -> %s" % (os.path.relpath(src, SOURCE), rel_dst))
        except OSError as e:
            ok = False
            log("ERROR    %s -> %s: %s" % (src, rel_dst, e))

    if DRY_RUN:
        copied.add(key)  # don't repeat the dry-run listing every scan
    elif ok:
        mark_copied(key)
        copied.add(key)


def scan(sizes, copied):
    for category in CATEGORIES:
        cat_dir = os.path.join(SOURCE, category)
        if not os.path.isdir(cat_dir):
            continue
        for item_name in sorted(os.listdir(cat_dir)):
            if item_name.startswith("."):
                continue
            item_path = os.path.join(cat_dir, item_name)
            ident = "%s/%s" % (category, item_name)
            try:
                size = total_size(item_path)
            except OSError as e:
                log("ERROR    %s: %s" % (ident, e))
                continue
            key = "%s\t%d" % (ident, size)
            if key in copied:
                continue
            prev = sizes.get(ident)
            sizes[ident] = size
            if prev is None:
                log("FOUND    %s (%.2f GB), waiting for stable size" % (ident, size / 1024 ** 3))
                continue
            if prev != size:
                log("WAIT     %s still changing (%d -> %d bytes)" % (ident, prev, size))
                continue
            process_item(category, item_name, item_path, size, copied)


def main():
    log("media-copier start: source=%s dest=%s state=%s interval=%ss min_free=%sGB dry_run=%s"
        % (SOURCE, DEST, STATE, SCAN_INTERVAL, MIN_FREE_GB, DRY_RUN))
    copied = load_copied()
    sizes = {}
    while True:
        try:
            scan(sizes, copied)
        except Exception as e:  # keep running
            log("ERROR    scan failed: %r" % (e,))
        time.sleep(SCAN_INTERVAL)


if __name__ == "__main__":
    sys.exit(main())
