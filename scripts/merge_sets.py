#!/usr/bin/env python3
"""Build the merged "comprehensive" rule sets (自有综合版).

For each service, the same list often exists at several upstreams
(blackmatrix7, MetaCubeX geosite, v2fly domain-list-community, aapls,
viewer12/OverseasAI). This script merges every available source for a
service into one canonical set:

  * union of all sources, exact duplicates removed;
  * DOMAIN entries already covered by a DOMAIN-SUFFIX in the set are
    dropped, as are suffixes covered by a broader suffix;
  * IP-CIDR / IP-CIDR6 networks are collapsed (contained nets dropped);
  * each source's unique entries are kept — the result is not a copy
    of any single upstream.

Outputs, generated from the same canonical entries (identical content,
format only):  Loon/<Name>.list  and  Clash/<Name>.yaml, alongside the
hand-maintained Meta / LinuxDO / Manus sets built by update_rules.py.

Sources are read from the local Full/ mirror, which update_full.py
refreshes earlier in the same weekly job, so a failed source fetch
upstream simply leaves last week's mirror copy in place.

Per-set safety (a set is skipped, its previous file kept, and the run
continues with the other sets — never an empty table):
  * no source readable at all, or the merge produced < 5 entries;
  * the merged count dropped below max(20, 60% of the previous file).

Coverage: the hand-mapped SETS below (curated source combinations),
plus AUTO discovery over the whole Full/ mirror — every category whose
name aligns across sources (case/punctuation-insensitive) becomes a
set, and single-source categories become sets of their own rather than
being force-merged into a namesake. Conservative by design:
  * MetaCubeX attribute variants (name@cn / name@!cn / name@ads) are
    filtered views of a base list, never separate categories — only
    base lists take part;
  * a name group containing a "!" form (e.g. geolocation-cn next to
    geolocation-!cn) mixes a list with its opposite — the whole group
    is excluded and reported, never merged;
  * names owned by the hand-maintained core sets (Meta / LinuxDO /
    Manus) or by a hand-mapped set are never auto-generated.

Run after update_full.py and update_rules.py in the weekly workflow.
"""

import glob
import os
import ipaddress
import re
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FORMAT = sys.argv[1] if len(sys.argv) > 1 else "both"  # loon|clash|both
FULL = Path(os.environ.get("FULL_DIR", ROOT.parent / "Full"))
LOON_DIR = ROOT
CLASH_DIR = ROOT

KEEP_KINDS = {"DOMAIN", "DOMAIN-SUFFIX", "DOMAIN-KEYWORD",
              "IP-CIDR", "IP-CIDR6", "IP-ASN", "USER-AGENT"}
KIND_ORDER = ["DOMAIN-SUFFIX", "DOMAIN", "DOMAIN-KEYWORD",
              "IP-CIDR", "IP-CIDR6", "IP-ASN", "USER-AGENT", "GEOIP"]

# Per-set source map. bm7 = blackmatrix7 category names (Loon side),
# metax = MetaCubeX geosite names, v2fly = domain-list-community names,
# lists = whole Loon-format tables mirrored under Full/.
SETS = {
    "YouTube":       {"bm7": ["YouTube"], "metax": ["youtube"], "v2fly": ["youtube"]},
    "Disney":        {"bm7": ["Disney"], "metax": ["disney"], "v2fly": ["disney"]},
    "HBO":           {"bm7": ["HBO"], "metax": ["hbo"], "v2fly": ["hbo"]},
    "PrimeVideo":    {"bm7": ["PrimeVideo", "AmazonPrimeVideo"], "metax": ["primevideo"], "v2fly": ["primevideo"]},
    "Spotify":       {"bm7": ["Spotify"], "metax": ["spotify"], "v2fly": ["spotify"]},
    "Twitch":        {"bm7": ["Twitch"], "metax": ["twitch"], "v2fly": ["twitch"]},
    "AppleTV":       {"bm7": ["AppleTV"]},
    "Telegram":      {"bm7": ["Telegram"], "metax": ["telegram"], "v2fly": ["telegram"]},
    "Discord":       {"bm7": ["Discord"], "metax": ["discord"], "v2fly": ["discord"]},
    "Reddit":        {"bm7": ["Reddit"], "metax": ["reddit"], "v2fly": ["reddit"]},
    "WhatsApp":      {"bm7": ["Whatsapp"], "metax": ["whatsapp"], "v2fly": ["whatsapp"]},
    "Line":          {"bm7": ["Line"], "metax": ["line"], "v2fly": ["line"]},
    "Google":        {"bm7": ["Google"], "metax": ["google"], "v2fly": ["google"]},
    "Microsoft":     {"bm7": ["Microsoft"], "metax": ["microsoft"], "v2fly": ["microsoft"]},
    "Apple":         {"bm7": ["Apple"], "metax": ["apple"], "v2fly": ["apple"]},
    "GitHub":        {"bm7": ["GitHub"], "metax": ["github"], "v2fly": ["github"]},
    "Steam":         {"bm7": ["Steam"], "metax": ["steam"], "v2fly": ["steam"]},
    "Epic":          {"bm7": ["Epic"], "metax": ["epicgames"], "v2fly": ["epicgames"]},
    "PlayStation":   {"bm7": ["PlayStation"], "metax": ["playstation"], "v2fly": ["playstation"]},
    "Xbox":          {"bm7": ["Xbox"], "metax": ["xbox"], "v2fly": ["xbox"]},
    "Nintendo":      {"bm7": ["Nintendo"], "metax": ["nintendo"], "v2fly": ["nintendo"]},
    "Twitter":       {"bm7": ["Twitter"], "metax": ["twitter"], "v2fly": ["twitter"]},
    "PayPal":        {"bm7": ["PayPal"], "metax": ["paypal"], "v2fly": ["paypal"]},
    "Binance":       {"bm7": ["Binance"], "metax": ["binance"], "v2fly": ["binance"]},
    "Docker":        {"bm7": ["Docker"], "metax": ["docker"], "v2fly": ["docker"]},
    "Netflix":       {"bm7": ["Netflix"], "metax": ["netflix"], "v2fly": ["netflix"]},
    "TikTok":        {"bm7": ["TikTok"], "metax": ["tiktok"], "v2fly": ["tiktok"]},
    "SpeedtestIntl": {"bm7": ["Speedtest"], "metax": ["speedtest"], "v2fly": ["speedtest"]},
    # v2fly's category-games / geolocation-* are include-only aggregators;
    # MetaCubeX geosite is their flattened, attribute-filtered build, so
    # it stands in for v2fly in these three sets.
    "Game":          {"bm7": ["Game"], "metax": ["category-games"]},
    "Direct":        {"bm7": ["Direct"], "metax": ["geolocation-cn"]},
    "Proxy":         {"bm7": ["Proxy"], "metax": ["geolocation-!cn"]},
    "LAN":           {"bm7": ["Lan"], "metax": ["private"]},
    "ESET_China":    {"metax": ["eset"], "v2fly": ["eset"]},
    "AI":            {"bm7": ["OpenAI", "Claude", "Anthropic", "Copilot",
                              "Gemini", "BardAI", "Civitai"],
                      "metax": ["openai", "anthropic"],
                      "v2fly": ["openai", "anthropic", "google-gemini"],
                      "lists": ["aapls/Ai.list", "OverseasAI/OverseasAI.list"]},
}

SOURCE_LABEL = {"bm7": "blackmatrix7", "metax": "MetaCubeX",
                "v2fly": "v2fly", "lists": "aapls/viewer12"}


# ------------------------------------------------------------ parsers ---

def norm_domain(v):
    return v.strip().lower().rstrip(".")


def parse_classical(text):
    """Loon .list / classical lines -> {(kind, value)}."""
    out = set()
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or line.startswith("//"):
            continue
        parts = [p.strip() for p in line.split(",")]
        kind = parts[0].upper()
        if kind not in KEEP_KINDS or len(parts) < 2:
            continue
        val = parts[1]
        if kind == "USER-AGENT":
            # UA patterns are case-sensitive globs (*AppName*); keep raw.
            val = val.strip()
        elif kind in ("IP-CIDR", "IP-CIDR6"):
            try:
                val = str(ipaddress.ip_network(val, strict=False))
            except ValueError:
                continue
        elif kind == "IP-ASN":
            val = val.upper()
        else:
            val = norm_domain(val)
        if val:
            out.add((kind, val))
    return out


def parse_metax_list(text):
    """MetaCubeX geosite .list: '+.x' = suffix, bare = exact domain."""
    out = set()
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("+."):
            out.add(("DOMAIN-SUFFIX", norm_domain(line[2:])))
        else:
            out.add(("DOMAIN", norm_domain(line.split()[0])))
    return out


_v2fly_index = None


def v2fly_index():
    global _v2fly_index
    if _v2fly_index is None:
        _v2fly_index = {}
        for p in FULL.glob("v2fly/*/*"):
            if p.is_file():
                _v2fly_index.setdefault(p.name, p)
    return _v2fly_index


_v2fly_direct = {}


def _v2fly_direct_entries(name):
    """(entries, include names) of one v2fly file, parsed once."""
    if name in _v2fly_direct:
        return _v2fly_direct[name]
    path = v2fly_index().get(name)
    entries, includes = set(), []
    if path is not None:
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            entry = line.split()[0]  # drop ' @attr' annotations
            low = entry.lower()
            if low.startswith("include:"):
                includes.append(entry[8:])
            elif low.startswith("full:"):
                entries.add(("DOMAIN", norm_domain(entry[5:])))
            elif low.startswith("keyword:"):
                entries.add(("DOMAIN-KEYWORD", entry[8:].lower()))
            elif low.startswith("regexp:"):
                continue
            else:
                entries.add(("DOMAIN-SUFFIX", norm_domain(entry)))
    _v2fly_direct[name] = (entries, includes)
    return _v2fly_direct[name]


def parse_v2fly(name, seen=None):
    """v2fly dlc file with include: resolved transitively (iterative
    closure over per-file direct entries — same union as recursion)."""
    out = set()
    stack, done = [name], set()
    while stack:
        cur = stack.pop()
        if cur in done:
            continue
        done.add(cur)
        entries, includes = _v2fly_direct_entries(cur)
        out |= entries
        stack.extend(includes)
    return out


# ------------------------------------------------------------ sources ---

def read_bm7(cat):
    hits = glob.glob(str(FULL / "blackmatrix7" / "Loon" / "*" / cat / f"{cat}.list"))
    if not hits:
        return None
    return parse_classical(Path(hits[0]).read_text(encoding="utf-8", errors="replace"))


def read_metax(name):
    hits = glob.glob(str(FULL / "metacubex" / "geosite" / "*" / f"{name}.list"))
    if not hits:
        return None
    return parse_metax_list(Path(hits[0]).read_text(encoding="utf-8", errors="replace"))


def read_list_rel(rel):
    p = FULL / rel
    if not p.exists():
        return None
    return parse_classical(p.read_text(encoding="utf-8", errors="replace"))


# ------------------------------------------------- auto discovery ---

def _norm_key(s):
    return re.sub(r"[^a-z0-9]", "", s.lower())


# Aligned-name keys already covered by the hand-mapped SETS above (the
# hand map wins: it carries curated extras a name match cannot see,
# e.g. Epic = epicgames, SpeedtestIntl = speedtest, ESET_China = eset).
HAND_KEYS = {
    "youtube", "disney", "hbo", "primevideo", "spotify", "twitch",
    "appletv", "telegram", "discord", "reddit", "whatsapp", "line",
    "amazonprimevideo",
    "google", "microsoft", "apple", "github", "steam", "epic",
    "epicgames", "playstation", "xbox", "nintendo", "twitter",
    "paypal", "binance", "docker", "netflix", "tiktok", "speedtest",
    "game", "direct", "proxy", "lan", "eset",
}
# Names owned by the hand-maintained core sets (update_rules.py).
CORE_KEYS = {"meta", "linuxdo", "manus"}
RESERVED_NAMES = set(SETS) | {"Meta", "LinuxDO", "Manus", "INDEX", "README"}


NAME_OVERRIDES = {"cn": "CN"}


def _display_name(key, fams):
    if key in NAME_OVERRIDES:
        return NAME_OVERRIDES[key]
    if fams.get("bm7"):
        raw = sorted(fams["bm7"])[0]
        return re.sub(r"[^A-Za-z0-9_]", "", raw)
    raw = sorted(fams.get("metax") or fams.get("v2fly") or [key])[0]
    parts = [w for w in re.split(r"[-_]+", raw) if w]
    disp = "".join(w[:1].upper() + w[1:] for w in parts)
    return re.sub(r"[^A-Za-z0-9_]", "", disp)


def discover_auto_sets():
    """Group every Full/ category by aligned name -> {display: spec},
    plus a report of what was deliberately left out and why."""
    inv = {}
    attr_files = 0
    for p in (FULL / "blackmatrix7" / "Loon").glob("*/*/*.list"):
        inv.setdefault(_norm_key(p.parent.name), {}).setdefault("bm7", set()).add(p.parent.name)
    for p in (FULL / "metacubex" / "geosite").glob("*/*.list"):
        if "@" in p.stem:  # attribute-filtered view, not a category
            attr_files += 1
            continue
        inv.setdefault(_norm_key(p.stem), {}).setdefault("metax", set()).add(p.stem)
    for p in (FULL / "v2fly").glob("*/*"):
        if p.is_file():
            inv.setdefault(_norm_key(p.name), {}).setdefault("v2fly", set()).add(p.name)

    auto, report = {}, {"attr_files": attr_files, "excluded": []}
    used = set(RESERVED_NAMES)
    for key in sorted(inv):
        fams = inv[key]
        raws = [n for names in fams.values() for n in names]
        if key in HAND_KEYS:
            report["excluded"].append((key, "covered by hand-mapped set"))
            continue
        if key in CORE_KEYS:
            report["excluded"].append((key, "owned by core set"))
            continue
        if any("!" in n for n in raws):
            report["excluded"].append((key, "mixes a list with its ! opposite"))
            continue
        disp = _display_name(key, fams)
        if not disp:
            report["excluded"].append((key, "no usable file name"))
            continue
        if disp in used:
            report["excluded"].append((key, f"display name {disp} already taken"))
            continue
        used.add(disp)
        auto[disp] = {fam: sorted(names) for fam, names in sorted(fams.items())}
    report["groups"] = len(inv)
    return auto, report


AUTO_SETS, AUTO_REPORT = discover_auto_sets()
SPECS = dict(SETS)
SPECS.update(AUTO_SETS)


# -------------------------------------------------------------- merge ---

def parents(domain):
    parts = domain.split(".")
    for i in range(len(parts) - 1):
        yield ".".join(parts[i + 1:])


def prune(entries):
    suffixes = {v for k, v in entries if k == "DOMAIN-SUFFIX"}
    kept = set()
    for kind, val in entries:
        if kind == "DOMAIN":
            if val in suffixes or any(p in suffixes for p in parents(val)):
                continue
        elif kind == "DOMAIN-SUFFIX":
            if any(p in suffixes for p in parents(val)):
                continue
        kept.add((kind, val))
    # collapse IP networks per family
    for kind in ("IP-CIDR", "IP-CIDR6"):
        nets = [ipaddress.ip_network(v) for k, v in kept if k == kind]
        if nets:
            kept = {(k, v) for k, v in kept if k != kind}
            kept |= {(kind, str(n)) for n in ipaddress.collapse_addresses(nets)}
    return kept


def sorted_entries(entries):
    rank = {k: i for i, k in enumerate(KIND_ORDER)}
    return sorted(entries, key=lambda e: (rank[e[0]], e[1]))


# ------------------------------------------------------------- output ---

def strip_stamp(text):
    return re.sub(r"^# Version: .*$", "", text, flags=re.M)


def write_if_changed(path, content):
    old = path.read_text(encoding="utf-8") if path.exists() else ""
    if strip_stamp(old) == strip_stamp(content):
        return False
    path.write_text(content, encoding="utf-8")
    return True


def count_existing(path):
    if not path.exists():
        return 0
    n = 0
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            n += 1
    return n


# Hand-added entries that must survive weekly re-merges (user-directed,
# not from any upstream). spaceship.com: Spaceship's checkout blocks
# proxy出口 IPs from using promo codes, so it always goes DIRECT
# (老沫 2026-12-02 定).
LOCAL_EXTRA = {
    # 52 domestic-platform suffixes (老沫 2026-12-10 定并入 Direct):
    # their CDN edge IPs are outside the Masaiki CN db, so GEOIP-only
    # closure leaks them to the proxy; measured on both phones
    # 2026-12-09. Source of truth: tools/boxfix/cnrules.txt.
    "Direct": {
        ("DOMAIN-SUFFIX", "spaceship.com"),
        ("DOMAIN-SUFFIX", "qq.com"),
        ("DOMAIN-SUFFIX", "tencent.com"),
        ("DOMAIN-SUFFIX", "163.com"),
        ("DOMAIN-SUFFIX", "126.com"),
        ("DOMAIN-SUFFIX", "netease.com"),
        ("DOMAIN-SUFFIX", "bilibili.com"),
        ("DOMAIN-SUFFIX", "biliapi.com"),
        ("DOMAIN-SUFFIX", "bilivideo.com"),
        ("DOMAIN-SUFFIX", "iqiyi.com"),
        ("DOMAIN-SUFFIX", "qiyi.com"),
        ("DOMAIN-SUFFIX", "youku.com"),
        ("DOMAIN-SUFFIX", "kuaishou.com"),
        ("DOMAIN-SUFFIX", "gifshow.com"),
        ("DOMAIN-SUFFIX", "douyin.com"),
        ("DOMAIN-SUFFIX", "iesdouyin.com"),
        ("DOMAIN-SUFFIX", "bytedance.com"),
        ("DOMAIN-SUFFIX", "ixigua.com"),
        ("DOMAIN-SUFFIX", "mgtv.com"),
        ("DOMAIN-SUFFIX", "sohu.com"),
        ("DOMAIN-SUFFIX", "pptv.com"),
        ("DOMAIN-SUFFIX", "acfun.cn"),
        ("DOMAIN-SUFFIX", "xiaohongshu.com"),
        ("DOMAIN-SUFFIX", "xhscdn.com"),
        ("DOMAIN-SUFFIX", "douban.com"),
        ("DOMAIN-SUFFIX", "weibo.com"),
        ("DOMAIN-SUFFIX", "sina.com.cn"),
        ("DOMAIN-SUFFIX", "zhihu.com"),
        ("DOMAIN-SUFFIX", "baidu.com"),
        ("DOMAIN-SUFFIX", "bdstatic.com"),
        ("DOMAIN-SUFFIX", "taobao.com"),
        ("DOMAIN-SUFFIX", "tmall.com"),
        ("DOMAIN-SUFFIX", "alicdn.com"),
        ("DOMAIN-SUFFIX", "jd.com"),
        ("DOMAIN-SUFFIX", "360buyimg.com"),
        ("DOMAIN-SUFFIX", "pinduoduo.com"),
        ("DOMAIN-SUFFIX", "meituan.com"),
        ("DOMAIN-SUFFIX", "dianping.com"),
        ("DOMAIN-SUFFIX", "ctrip.com"),
        ("DOMAIN-SUFFIX", "12306.cn"),
        ("DOMAIN-SUFFIX", "alipay.com"),
        ("DOMAIN-SUFFIX", "alipayobjects.com"),
        ("DOMAIN-SUFFIX", "hupu.com"),
        ("DOMAIN-SUFFIX", "xiaomi.com"),
        ("DOMAIN-SUFFIX", "mi.com"),
        ("DOMAIN-SUFFIX", "huawei.com"),
        ("DOMAIN-SUFFIX", "zhipin.com"),
        ("DOMAIN-SUFFIX", "amap.com"),
        ("DOMAIN-SUFFIX", "autonavi.com"),
        ("DOMAIN-SUFFIX", "eastmoney.com"),
        ("DOMAIN-SUFFIX", "icbc.com.cn"),
        ("DOMAIN-SUFFIX", "vivo.com"),
        ("DOMAIN-SUFFIX", "oppo.com"),
    },
    # doupay.com (Douyin Pay) is missing from every upstream DouYin
    # table (only in the China aggregate lists); keep it in the set.
    "DouYin": {("DOMAIN-SUFFIX", "doupay.com")},
}


def build_set(name, spec, today):
    per_source = {}
    merged = set()
    for fam, keys in spec.items():
        fam_entries = set()
        ok = False
        for key in keys:
            if fam == "bm7":
                got = read_bm7(key)
            elif fam == "metax":
                got = read_metax(key)
            elif fam == "v2fly":
                got = parse_v2fly(key) if v2fly_index().get(key) else None
            else:
                got = read_list_rel(key)
            if got is not None:
                ok = True
                fam_entries |= got
        if ok:
            per_source[fam] = fam_entries
            merged |= fam_entries
    if not per_source:
        return None, "no source readable", {}
    pre = sum(len(v) for v in per_source.values())
    merged = prune(merged)
    merged |= LOCAL_EXTRA.get(name, set())
    post = len(merged)
    stats = {"sources": sorted(per_source), "pre": pre, "post": post,
             "per_source": {f: len(v) for f, v in per_source.items()}}
    if post < 5:
        return None, f"only {post} entries after merge", stats
    prev = count_existing(LOON_DIR / f"{name}.list")
    if prev and post < prev * 0.6 and (prev - post) >= 10:
        return None, f"count dropped {prev} -> {post}, keeping previous", stats

    src_desc = " + ".join(SOURCE_LABEL[f] for f in stats["sources"])
    entries_sorted = sorted_entries(merged)
    lines = [f"{k},{v}" for k, v in entries_sorted]
    # kelee-style Loon rendering (老沫 2026-12-06 定: Loon 侧跟 kelee 思路):
    # Loon/Surge understand USER-AGENT and ,no-resolve on IP rules, so the
    # .list keeps both; mihomo classical rejects USER-AGENT, so the .yaml
    # drops UA lines and the bare IP forms (its DNS handling differs).
    loon_lines = [f"{k},{v},no-resolve" if k in ("IP-CIDR", "IP-CIDR6", "IP-ASN")
                  else f"{k},{v}" for k, v in entries_sorted]
    clash_lines = [l for (k, v), l in zip(entries_sorted, lines)
                   if k != "USER-AGENT"]
    stats["post"] = len(clash_lines) if FORMAT == "clash" else len(loon_lines)
    header = (
        f"# =========================================================================\n"
        f"# Rule Name: {name} (merged set)\n"
        f"# Author: Tanin4527\n"
        f"# Target App: Loon / Surge / Quantumult X compatible (ruleset, no policy)\n"
        f"# Merged from: {src_desc} — union of all sources, deduplicated,\n"
        f"# suffix-covered entries pruned; generated by scripts/merge_sets.py.\n"
        f"# Entries: {post}\n"
        f"# Version: {today}\n"
        f"# =========================================================================\n"
    )
    list_text = header + "\n".join(loon_lines) + "\n"
    yaml_text = (f"# {name} (Clash / mihomo rule-provider, behavior: classical)\n"
                 f"# Merged from: {src_desc}; same entries as Loon/{name}.list.\n"
                 f"# Version: {today}\n"
                 "payload:\n" + "\n".join(f"  - {l}" for l in clash_lines) + "\n")
    changed = False
    if FORMAT in ("loon", "both"):
        changed |= write_if_changed(LOON_DIR / f"{name}.list", list_text)
    if FORMAT in ("clash", "both"):
        changed |= write_if_changed(CLASH_DIR / f"{name}.yaml", yaml_text)
    stats["changed"] = changed
    return stats, None, stats


DISPLAY = {"bm7": "blackmatrix7", "metax": "MetaCubeX", "v2fly": "v2fly",
           "lists": "aapls+viewer12"}
WORKER = "https://rule.tanin.cc"
# The three hand-maintained sets built by update_rules.py: name ->
# (source description, Loon short link, Clash short link).
CORE_SETS = {
    "Meta": "自维护 + RIPEstat + aapls + blackmatrix7",
    "LinuxDO": "自维护 + crt.sh",
    "Manus": "自维护 + viewer12",
    "GiffgaffWiFiCalling": "自维护 (O2 ePDG, 静态)",
    "Northwest": "自维护 (Northwest 官网, 静态)",
    "Opusetta": "自维护 (Opusetta 出口体检, 静态)",
    "ClaudeTelemetry": "自维护 (Claude 遥测/MCP 边缘域名, 静态)",
}


def build_index(results):
    rows = []
    for name, desc in CORE_SETS.items():
        if FORMAT == "clash":
            yf = CLASH_DIR / f"{name}.yaml"
            n = 0
            if yf.exists():
                n = sum(1 for l in yf.read_text(encoding="utf-8").splitlines()
                        if l.startswith("  - "))
        else:
            n = count_existing(LOON_DIR / f"{name}.list")
        rows.append((name, desc, n))
    for name, stats in results.items():
        if stats is None:  # skipped this run: list it only if a file
            # from a previous run actually exists to be served
            if FORMAT == "clash":
                yf = CLASH_DIR / f"{name}.yaml"
                if not yf.exists():
                    continue
                n = sum(1 for l in yf.read_text(encoding="utf-8").splitlines()
                        if l.startswith("  - "))
            else:
                if not (LOON_DIR / f"{name}.list").exists():
                    continue
                n = count_existing(LOON_DIR / f"{name}.list")
            srcs = " + ".join(DISPLAY[f] for f in SPECS[name])
        else:
            n = stats["post"]
            srcs = " + ".join(DISPLAY[f] for f in stats["sources"])
        rows.append((name, srcs, n))
    rows.sort(key=lambda r: r[0].lower())
    if FORMAT == "clash":
        lines = [f"| {nm} | {ds} | {n} | {WORKER}/Clash/{nm}.lsr |"
                 for nm, ds, n in rows]
        head = ("| 软件 | 综合来源 | 合并后条目 | Clash（.lsr） |\n"
                "| --- | --- | ---: | --- |")
        title = "Clash 综合版清单（mihomo rule-provider）"
    else:
        lines = [f"| {nm} | {ds} | {n} | {WORKER}/Loon/{nm}.lsr |"
                 for nm, ds, n in rows]
        head = ("| 软件 | 综合来源 | 合并后条目 | Loon（.lsr） |\n"
                "| --- | --- | ---: | --- |")
        title = "Loon 综合版清单"
    text = (
        f"# {title}\n\n"
        "自有综合版：同一个软件在多个上游各有一份的，全部合并、去重、"
        "删掉被 DOMAIN-SUFFIX 覆盖的条目，各源独有条目保留，不是照搬任何一家。"
        "Loon 与 Clash 两仓同源生成、条目逐条一致。每周一 03:00（北京时间）"
        "由 GitHub Action 自动重合并。\n\n"
        + head + "\n" + "\n".join(lines) + "\n"
    )
    write_if_changed(ROOT / "INDEX.md", text)


def main():
    today = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d")
    print(f"merge_sets {today}: {len(SPECS)} sets "
          f"({len(SETS)} hand-mapped + {len(AUTO_SETS)} auto-discovered "
          f"from {AUTO_REPORT['groups']} aligned name groups; "
          f"{AUTO_REPORT['attr_files']} attribute-variant files ignored)")
    for key, why in AUTO_REPORT["excluded"]:
        print(f"EXCLUDE {key}: {why}")
    failed = 0
    results = {}
    for name, spec in SPECS.items():
        stats, err, _ = build_set(name, spec, today)
        if err:
            failed += 1
            results[name] = None
            print(f"SKIP {name}: {err}")
        else:
            results[name] = stats
            srcs = ",".join(stats["sources"])
            print(f"OK   {name}: sources={srcs} pre={stats['pre']} "
                  f"post={stats['post']} changed={stats['changed']}")
    build_index(results)
    if failed == len(SPECS):
        print("all sets failed — refusing to exit cleanly")
        return 1
    print(f"done: {len(SPECS) - failed} ok, {failed} skipped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
