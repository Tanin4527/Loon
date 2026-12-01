#!/usr/bin/env python3
"""Weekly updater for this repo's Loon split-routing rule lists.

Author: Tanin4527. One file does both jobs:

Repo layout: Loon/ holds the .list files, Clash/ the .yaml twins.
This one script fetches once and regenerates both formats.

1. Meta.list - Meta (AS32934 + AS63293) announced prefixes fetched live from
   RIPEstat (https://stat.ripe.net), collapsed to the exact announced
   union, combined with the curated core domains in META_DOMAINS below.
   The Muse / Meta AI section is synced weekly from the upstream AI
   ruleset at rules.aapls.com (see MUSE_UPSTREAM_URL); metaaivm.com and
   meta.ai stay resident in META_DOMAINS and MUSE_FALLBACK covers the
   verified Muse endpoints if the upstream fetch fails or drops them.
2. LinuxDO.list - current *.linux.do / *.linuxdo.org hostnames discovered
   from certificate transparency logs (crt.sh); DOMAIN-SUFFIX rules for
   both roots plus one explicit rule per single-level subdomain, and the
   oaifree DoH entries kept DIRECT.
3. Manus.list - resident suffixes (manus.im / manus.ai / cue.im /
   manus.space) are static; extra Manus hosts are synced weekly from the
   OverseasAI list (viewer12). A failed fetch degrades to static-only.

Safety: suspiciously small results abort without touching the files, so
a bad run can never wipe a list. If a generated body (ignoring the date
stamp) is unchanged, the file is left untouched (no empty commits).
No node, subscription or account data is involved anywhere.
"""
import ipaddress
import json
import os
import re
import sys
import time
import urllib.request
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FORMAT = sys.argv[1] if len(sys.argv) > 1 else "both"  # loon|clash|both
FULL_DIR = Path(os.environ.get("FULL_DIR", ROOT.parent / "Full"))
META_ASNS = ("AS32934", "AS63293")  # AS32934 main + AS63293 FACEBOOK-OFFNET (FNA edge)

# Meta curated core domains (no policy attached; edit here to add domains).
META_DOMAINS = """\
# === Meta / 公司主域 ===
DOMAIN-SUFFIX,meta.com
DOMAIN-SUFFIX,meta.ai
DOMAIN-SUFFIX,muse.ai
DOMAIN-SUFFIX,metaaivm.com
DOMAIN-SUFFIX,metaquest.com
DOMAIN-SUFFIX,accountkit.com
DOMAIN-SUFFIX,crowdtangle.com
DOMAIN-SUFFIX,workplace.com
DOMAIN-SUFFIX,expresswifi.com
DOMAIN-SUFFIX,freebasics.com
DOMAIN-SUFFIX,internet.org

{{MUSE_SECTION}}

{{BM_SECTION}}

# === Facebook ===
DOMAIN-SUFFIX,facebook.com
DOMAIN-SUFFIX,facebook.net
DOMAIN-SUFFIX,facebook.org
DOMAIN-SUFFIX,facebookmail.com
DOMAIN-SUFFIX,facebookbrand.com
DOMAIN-SUFFIX,fb.com
DOMAIN-SUFFIX,fb.me
DOMAIN-SUFFIX,fb.watch
DOMAIN-SUFFIX,fb.gg
DOMAIN-SUFFIX,fbcdn.net
DOMAIN-SUFFIX,fbcdn.com
DOMAIN-SUFFIX,fbsbx.com
DOMAIN-SUFFIX,fbaddins.com
DOMAIN-SUFFIX,fbworkmail.com
DOMAIN-KEYWORD,facebook

# === Instagram ===
DOMAIN-SUFFIX,instagram.com
DOMAIN-SUFFIX,cdninstagram.com
DOMAIN-SUFFIX,instagr.am
DOMAIN-SUFFIX,ig.me
DOMAIN-SUFFIX,instagram.net

# === Threads ===
DOMAIN-SUFFIX,threads.net
DOMAIN-SUFFIX,threads.com

# === Messenger ===
DOMAIN-SUFFIX,messenger.com
DOMAIN-SUFFIX,m.me

# === WhatsApp ===
DOMAIN-SUFFIX,whatsapp.com
DOMAIN-SUFFIX,whatsapp.net
DOMAIN-SUFFIX,whatsapp.biz
DOMAIN-SUFFIX,whatsappbrand.com
DOMAIN-SUFFIX,wa.me

# === Oculus / VR ===
DOMAIN-SUFFIX,oculus.com
DOMAIN-SUFFIX,oculuscdn.com"""


# ------------------------------------------------------------- Muse sync ---
# Muse / Meta AI entries are synced weekly from the upstream AI ruleset
# (rules.aapls.com Ai.list, sections "Meta" / "Muse AI"). A rule counts as
# Muse-related when its host carries one of the markers below or is one of
# the extra Meta AI roots. metaaivm.com / meta.ai suffixes stay resident in
# META_DOMAINS above no matter what upstream does; MUSE_FALLBACK keeps the
# verified Muse endpoints that upstream might drop, rendered only when
# the synced set does not already cover them. A failed fetch degrades to
# fallback-only and never aborts the run.
MUSE_UPSTREAM_URL = "https://rules.aapls.com/RuleSet/Ai.list"
MUSE_HOST_MARKERS = ("muse", "metaaivm", "meta-ohttp")
MUSE_EXTRA_ROOTS = ("atmeta.com", "llamameta.net", "llama.com")
MUSE_FALLBACK = [
    "DOMAIN-SUFFIX,museai.com",
    "DOMAIN,meta-ohttp-config-prod.fastly-edge.com",
    "DOMAIN,meta-ohttp-relay-prod.fastly-edge.com",
]


def _suffixes(lines):
    return {l.split(",", 1)[1].strip() for l in lines if l.startswith("DOMAIN-SUFFIX,")}


def _covered(rule, suffixes):
    """True when a DOMAIN rule's host is already matched by a suffix."""
    if not rule.startswith("DOMAIN,"):
        return False
    host = rule.split(",", 1)[1]
    return any(host == s or host.endswith("." + s) for s in suffixes)


def fetch_muse_upstream():
    """Harvest Muse / Meta AI rules from the upstream AI list.
    Returns a sorted list of unique rule lines; [] on any failure."""
    try:
        req = urllib.request.Request(
            MUSE_UPSTREAM_URL, headers={"User-Agent": "loon-rules-updater/1.0"}
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            text = resp.read().decode("utf-8", "replace")
    except Exception as exc:  # upstream is best-effort; fallback covers us
        print(f"WARNING: Muse upstream fetch failed: {exc}")
        return []
    rules = set()
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "," not in line:
            continue
        kind, host = line.split(",", 1)
        kind, host = kind.strip(), host.strip().lower()
        if kind not in ("DOMAIN", "DOMAIN-SUFFIX", "DOMAIN-KEYWORD"):
            continue
        if any(m in host for m in MUSE_HOST_MARKERS) or host in MUSE_EXTRA_ROOTS:
            rules.add(f"{kind},{host}")
    return sorted(rules)


def build_muse_section():
    """Render the Muse / Meta AI section: upstream-synced rules first
    (deduplicated against the whole list), static fallback for whatever
    is left uncovered."""
    static_lines = META_DOMAINS.splitlines()
    static_rules = {l.strip() for l in static_lines if "," in l and not l.startswith("#")}
    synced = fetch_muse_upstream()
    all_suffixes = _suffixes(static_lines) | _suffixes(synced) | _suffixes(MUSE_FALLBACK)
    kept_synced = [
        r for r in synced if r not in static_rules and not _covered(r, all_suffixes)
    ]
    kept_fallback = [
        r
        for r in MUSE_FALLBACK
        if r not in kept_synced and r not in static_rules and not _covered(r, all_suffixes)
    ]
    merged = sorted(kept_synced + kept_fallback, key=lambda r: (r.startswith("DOMAIN,"), r))
    print(
        f"Muse sync: {len(synced)} upstream candidates, "
        f"{len(kept_synced)} synced, {len(kept_fallback)} fallback"
    )
    return "\n".join(
        [
            "# === Muse / Meta AI (上游同步 + 静态兜底) ===",
            f"# 上游: {MUSE_UPSTREAM_URL} 每周抓取合并; 兜底条目防上游漏项",
            *merged,
        ]
    )


# ------------------------------------------------------- blackmatrix7 ----
# Meta-family categories harvested in full from blackmatrix7 (the user
# opted for full sync on 2026-12-02, typosquat noise included). Static
# core stays resident; harvested entries already covered by it (or by
# the RIPEstat prefixes) are dropped. IP-ASN lines are skipped: the two
# Meta ASNs are already covered exactly by the RIPEstat sections.
BM_BASE = (
    "https://raw.githubusercontent.com/blackmatrix7/ios_rule_script/master/rule/Loon"
)
BM_META_CATEGORIES = ("Facebook", "Instagram", "Threads", "Whatsapp")
BM_MIN_TOTAL = 300  # below this the upstream looks broken; abort, keep old file
_BM_KIND_ORDER = {"DOMAIN-SUFFIX": 0, "DOMAIN": 1, "DOMAIN-KEYWORD": 2, "IP-CIDR": 3, "IP-CIDR6": 4}


def _fetch_text(url):
    last_err = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "loon-rules-updater/1.0"})
            with urllib.request.urlopen(req, timeout=60) as resp:
                return resp.read().decode("utf-8", "replace")
        except Exception as exc:  # upstream can be slow/flaky; retry before giving up
            last_err = exc
            if attempt < 2:
                time.sleep(10 * (attempt + 1))
    raise last_err


def _parse_rule_lines(text, kinds):
    """Extract bare KIND,value lines of the given kinds from a Loon list.
    Trailing options (e.g. ,no-resolve) are stripped."""
    out = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "," not in line:
            continue
        parts = line.split(",")
        kind = parts[0].strip()
        if kind in kinds and len(parts) >= 2:
            out.append(f"{kind},{parts[1].strip().lower() if kind != 'IP-CIDR6' else parts[1].strip()}")
    return out


def fetch_bm_category(cat):
    try:
        return _parse_rule_lines(_fetch_text(f"{BM_BASE}/{cat}/{cat}.list"), set(_BM_KIND_ORDER))
    except Exception as exc:
        print(f"WARNING: blackmatrix7 {cat} fetch failed: {exc}")
        return []


def build_bm_section(static_suffixes, static_rules, v4_nets, v6_nets):
    raw = []
    for cat in BM_META_CATEGORIES:
        raw += fetch_bm_category(cat)
    if len(raw) < BM_MIN_TOTAL:
        raise SystemExit(
            f"Refusing to continue: blackmatrix7 harvest only {len(raw)} rules "
            f"(expected >= {BM_MIN_TOTAL}); keeping old file."
        )

    def ip_covered(rule):
        kind, val = rule.split(",", 1)
        try:
            net = ipaddress.ip_network(val, strict=False)
        except ValueError:
            return True  # unparsable: drop
        nets = v4_nets if kind == "IP-CIDR" else v6_nets
        return any(net.subnet_of(n) for n in nets)

    kept = []
    for rule in sorted(set(raw)):
        if rule in static_rules:
            continue
        kind = rule.split(",", 1)[0]
        if kind in ("DOMAIN", "DOMAIN-SUFFIX") and _covered(
            rule if kind == "DOMAIN" else f"DOMAIN,{rule.split(',', 1)[1]}", static_suffixes
        ):
            continue
        if kind in ("IP-CIDR", "IP-CIDR6") and ip_covered(rule):
            continue
        kept.append(rule)
    kept.sort(key=lambda r: (_BM_KIND_ORDER[r.split(",", 1)[0]], r))
    print(f"blackmatrix7 sync: {len(raw)} harvested, {len(kept)} new rules kept")
    return "\n".join(
        [
            "# === Meta 家族上游同步 (blackmatrix7: Facebook/Instagram/Threads/Whatsapp, 每周抓取合并) ===",
            *kept,
        ]
    )


def strip_stamp(text):
    return re.sub(r"^# Version: .*$", "", text, flags=re.M)


def write_if_changed(path, content):
    old = path.read_text(encoding="utf-8") if path.exists() else ""
    if strip_stamp(old) == strip_stamp(content):
        print(f"unchanged {path.name}")
        return False
    path.write_text(content, encoding="utf-8")
    print(f"updated {path.name}")
    return True


def to_clash_yaml(list_text, title):
    """Convert a rule list to a Clash (mihomo) classical rule-provider
    YAML: rules under payload:, trailing ,DIRECT stripped (providers
    carry no policy)."""
    rules = []
    for line in list_text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.endswith(",DIRECT"):
            line = line[: -len(",DIRECT")]
        rules.append(line)
    body = "\n".join(f"  - {r}" for r in rules)
    return f"# {title} (Clash / mihomo rule-provider, behavior: classical)\npayload:\n{body}\n"


# ---------------------------------------------------------------- Meta ---

def fetch_meta_prefixes():
    prefixes = []
    for asn in META_ASNS:
        url = f"https://stat.ripe.net/data/announced-prefixes/data.json?resource={asn}"
        last_err = None
        for attempt in range(3):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "loon-rules-updater/1.0"})
                with urllib.request.urlopen(req, timeout=120) as resp:
                    data = json.load(resp)
                break
            except Exception as exc:  # RIPEstat can be slow/flaky; retry before giving up
                last_err = exc
                if attempt < 2:
                    time.sleep(10 * (attempt + 1))
        else:
            raise last_err
        prefixes += [p["prefix"] for p in data["data"]["prefixes"]]
    v4 = [ipaddress.ip_network(p) for p in prefixes if ":" not in p]
    v6 = [ipaddress.ip_network(p) for p in prefixes if ":" in p]
    if len(v4) < 10 or len(v6) < 1:
        raise SystemExit(f"Refusing to continue: suspicious prefix count v4={len(v4)} v6={len(v6)}")
    return (
        [str(n) for n in sorted(ipaddress.collapse_addresses(v4))],
        [str(n) for n in sorted(ipaddress.collapse_addresses(v6))],
    )


def build_meta_list(today):
    v4, v6 = fetch_meta_prefixes()
    domains = META_DOMAINS.replace("{{MUSE_SECTION}}", build_muse_section())
    bm_section = build_bm_section(
        _suffixes(domains.splitlines()),
        {l.strip() for l in domains.splitlines() if "," in l and not l.startswith("#")},
        [ipaddress.ip_network(p) for p in v4],
        [ipaddress.ip_network(p) for p in v6],
    )
    domains = domains.replace("{{BM_SECTION}}", bm_section)
    ip_lines = [f"IP-CIDR,{p},no-resolve" for p in v4] + [f"IP-CIDR6,{p},no-resolve" for p in v6]
    return "\n".join([
        "# =========================================================================",
        "# Rule Name: Meta Split Routing",
        "# Author: Tanin4527",
        "# Target App: Loon / Surge / Quantumult X compatible (ruleset, no policy)",
        "# Purpose: Meta 全家桶 (Facebook / Instagram / Threads / WhatsApp /",
        "#          Messenger / Oculus / Meta AI) 域名与 IP 段清单。",
        "#          本文件不带策略, 由引用方指定 policy。IP 段每周由",
        "#          scripts/update_rules.py 从 RIPEstat (AS32934 + AS63293) 自动更新。",
        "# Usage (Loon):",
        "#   [Remote Rule]",
        "#   https://raw.githubusercontent.com/Tanin4527/Loon/main/Loon/Meta.list, policy=<你的策略组>, tag=Meta, enabled=true",
        f"# Version: {today} (auto)",
        "# =========================================================================",
        "",
        domains,
        "",
        "# === Meta IP 段 (AS32934 + AS63293, RIPEstat 每周自动抓取) ===",
        *ip_lines,
        "",
    ])


# ------------------------------------------------------------- LinuxDO ---

LINUXDO_ROOTS = ("linux.do", "linuxdo.org")
LINUXDO_MIN_NAMES = {"linux.do": 20, "linuxdo.org": 3}


def fetch_crt_names(root_domain):
    url = f"https://crt.sh/?q=%25.{root_domain}&output=json"
    last_err = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "loon-rules-updater/1.0"})
            with urllib.request.urlopen(req, timeout=120) as resp:
                data = json.load(resp)
            names = set()
            for entry in data:
                for name in entry.get("name_value", "").split("\n"):
                    name = name.strip().lower().lstrip("*.")
                    if name == root_domain or name.endswith("." + root_domain):
                        names.add(name)
            return names
        except Exception as exc:  # crt.sh is slow/flaky; retry before giving up
            last_err = exc
            time.sleep(10 * (attempt + 1))
    raise SystemExit(f"crt.sh failed for {root_domain}: {last_err}")


def single_level(names, root_domain):
    keep = []
    for name in sorted(names):
        if name == root_domain:
            continue
        head = name[: -(len(root_domain) + 1)]
        if "." not in head and "cloudflare" not in name:
            keep.append(name)
    return keep


def _previous_linuxdo_names(root_domain):
    """Names currently listed for root_domain in the checked-in LinuxDO
    file — fallback when crt.sh is unreachable, so a crt.sh outage
    reuses last week's names instead of failing the whole run (the
    DOMAIN-SUFFIX lines cover every subdomain either way)."""
    names = set()
    for fname in ("LinuxDO.list", "LinuxDO.yaml"):
        path = ROOT / fname
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip().lstrip("- ").strip()
            if line.startswith("DOMAIN,"):
                host = line.split(",")[1].strip().lower()
                if host == root_domain or host.endswith("." + root_domain):
                    names.add(host)
        if names:
            break
    return names


def build_linuxdo_list(today):
    discovered = {}
    for root_domain in LINUXDO_ROOTS:
        try:
            names = fetch_crt_names(root_domain)
        except SystemExit as exc:
            names = _previous_linuxdo_names(root_domain)
            print(f"WARNING: {exc}; reusing {len(names)} names from the current file")
        if len(names) < LINUXDO_MIN_NAMES[root_domain]:
            raise SystemExit(
                f"Refusing to continue: only {len(names)} names for {root_domain} "
                f"(expected >= {LINUXDO_MIN_NAMES[root_domain]}); keeping old file."
            )
        discovered[root_domain] = single_level(names, root_domain)
        print(f"{root_domain}: {len(names)} cert names, {len(discovered[root_domain])} single-level subdomains")

    lines = [
        "# =========================================================================",
        "# Rule Name: LINUX DO Direct",
        "# Author: Tanin4527",
        "# Target App: Loon / Surge / Quantumult X compatible",
        "# Purpose: Force DIRECT for LINUX DO (linux.do / linuxdo.org) and its DoH,",
        "#          so L站不走代理。配合 ECH / 安全 DNS 直连使用。",
        "# Source: certificate transparency logs (crt.sh), refreshed weekly by",
        "#         scripts/update_rules.py; DOMAIN-SUFFIX covers every",
        "#         subdomain whether it is listed below or not.",
        f"# Version: {today} (auto)",
        "# Usage (Loon):",
        "#   [Remote Rule]",
        "#   https://raw.githubusercontent.com/Tanin4527/Loon/main/Loon/LinuxDO.list, policy=DIRECT, tag=LINUX DO, enabled=true",
        "#   注意: 把这条放在 [Remote Rule] 最前面, 在 FINAL / GEOIP,CN 之前生效。",
        "# =========================================================================",
        "",
        "# === LINUX DO 主站及全部子站 (DOMAIN-SUFFIX 整段覆盖) ===",
        "DOMAIN-SUFFIX,linux.do,DIRECT",
        "DOMAIN,linux.do,DIRECT",
        "",
        "# === crt.sh 本周发现的 linux.do 子站 (显式清单, 后缀规则已覆盖) ===",
    ]
    lines += [f"DOMAIN,{host},DIRECT" for host in discovered["linux.do"]]
    lines += [
        "",
        "# === LINUX DO 备用域名及全部子站 ===",
        "DOMAIN-SUFFIX,linuxdo.org,DIRECT",
        "DOMAIN,linuxdo.org,DIRECT",
        "",
        "# === crt.sh 本周发现的 linuxdo.org 子站 ===",
    ]
    lines += [f"DOMAIN,{host},DIRECT" for host in discovered["linuxdo.org"]]
    lines += [
        "",
        "# === 直连 DoH (oaifree)，否则 DoH 本身走了代理会解析失败 ===",
        "DOMAIN-SUFFIX,oaifree.com,DIRECT",
        "DOMAIN,ld.ddd.oaifree.com,DIRECT",
        "",
        "# End of LINUX DO rules - place this RULE-SET at the VERY TOP of your [Rule] section",
        "",
    ]
    return "\n".join(lines)


# ------------------------------------------------------------- Manus -----
# No provider maintains a dedicated Manus set; the OverseasAI aggregate
# (viewer12) is the only upstream carrying Manus entries, so the weekly
# run harvests its manus/cue hosts. The resident suffixes below are the
# fallback: manus.ai was verified first-party on 2026-12-02 (it 302s to
# manus.im) and manus.space (user-deployed sites) is not carried by any
# upstream at all.
MANUS_UPSTREAM_URL = (
    "https://raw.githubusercontent.com/viewer12/OverseasAI.list/main/"
    "rule/Loon/OverseasAI/OverseasAI.list"
)
MANUS_STATIC_SUFFIXES = ("manus.im", "manus.ai", "cue.im", "manus.space")


def fetch_manus_upstream():
    """Harvest Manus / Cue rules from the OverseasAI list.
    Returns a sorted list of unique rule lines; [] on any failure."""
    try:
        req = urllib.request.Request(
            MANUS_UPSTREAM_URL, headers={"User-Agent": "loon-rules-updater/1.0"}
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            text = resp.read().decode("utf-8", "replace")
    except Exception as exc:  # upstream is best-effort; static covers us
        print(f"WARNING: Manus upstream fetch failed: {exc}")
        return []
    rules = set()
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "," not in line:
            continue
        kind, host = line.split(",", 1)
        kind, host = kind.strip(), host.strip().lower()
        if kind not in ("DOMAIN", "DOMAIN-SUFFIX", "DOMAIN-KEYWORD"):
            continue
        if "manus" in host or host == "cue.im":
            rules.add(f"{kind},{host}")
    return sorted(rules)


def build_manus_list(today):
    synced = fetch_manus_upstream()
    kept = [r for r in synced if not _covered(r, set(MANUS_STATIC_SUFFIXES)) and r not in {f"DOMAIN-SUFFIX,{s}" for s in MANUS_STATIC_SUFFIXES}]
    print(f"Manus sync: {len(synced)} upstream candidates, {len(kept)} synced")
    lines = [
        "# =========================================================================",
        "# Rule Name: Manus Split Routing",
        "# Author: Tanin4527",
        "# Target App: Loon / Surge / Quantumult X compatible (ruleset, no policy)",
        "# Purpose: Manus (含 Cue) 域名清单。Manus 曾于 2025 年底被 Meta 收购,",
        "#          2026 年 4 月交易被叫停撤销, 现为独立公司, 故不并入 Meta.list,",
        "#          单独一份。本文件不带策略, 由引用方指定 policy。",
        "# Source: resident suffixes are static; extra Manus hosts are synced",
        "#         weekly from the OverseasAI list (viewer12) by",
        "#         scripts/update_rules.py.",
        "# Usage (Loon):",
        "#   [Remote Rule]",
        "#   https://raw.githubusercontent.com/Tanin4527/Loon/main/Loon/Manus.list, policy=<你的策略组>, tag=Manus, enabled=true",
        f"# Version: {today} (auto)",
        "# =========================================================================",
        "",
        "# === Manus 主站 / 帮助中心 (help.manus.im 等子域全覆盖) ===",
        "DOMAIN-SUFFIX,manus.im",
        "",
        "# === Manus 官网域名 (manus.ai 跳转 manus.im, 2026-12-02 实测) ===",
        "DOMAIN-SUFFIX,manus.ai",
        "",
        "# === Cue (Manus 的个人 Agent 应用) ===",
        "DOMAIN-SUFFIX,cue.im",
        "",
        "# === Manus 给用户部署的网站 (*.manus.space) ===",
        "DOMAIN-SUFFIX,manus.space",
    ]
    if kept:
        lines += [
            "",
            "# === 上游同步 (OverseasAI, 每周抓取合并) ===",
            *kept,
        ]
    lines.append("")
    return "\n".join(lines)


# ------------------------------------------------------------- Mirror ----
# kelee's 26 ShuntRules sets cannot be fetched verbatim (kelee.one sits
# behind a Cloudflare challenge that rejects datacenter fetches), so the
# repo mirrors them from their own upstream data instead: blackmatrix7
# categories, converted to mihomo classical YAML. Same source data,
# generated locally every week. A failed fetch keeps the previous
# mirror file untouched.
MIRROR_FROM_BM = {
    "YouTube": "YouTube", "Disney": "Disney", "HBO": "HBO",
    "PrimeVideo": "PrimeVideo", "Spotify": "Spotify", "Twitch": "Twitch",
    "AppleTV": "AppleTV", "Telegram": "Telegram", "Discord": "Discord",
    "Reddit": "Reddit", "WhatsApp": "Whatsapp", "Line": "Line",
    "Google": "Google", "Microsoft": "Microsoft", "Apple": "Apple",
    "GitHub": "GitHub", "Steam": "Steam", "Epic": "Epic",
    "PlayStation": "PlayStation", "Xbox": "Xbox", "Nintendo": "Nintendo",
    "Twitter": "Twitter", "PayPal": "PayPal", "Binance": "Binance",
    "Docker": "Docker", "Netflix": "Netflix",
}
_MIRROR_KINDS = {
    "DOMAIN", "DOMAIN-SUFFIX", "DOMAIN-KEYWORD", "IP-CIDR", "IP-CIDR6",
    "IP-ASN", "GEOIP", "SRC-IP-CIDR", "SRC-PORT", "DST-PORT",
    "PROCESS-NAME", "NETWORK",
}


def build_mirror_yaml(name, cat, today):
    text = _fetch_text(f"{BM_BASE}/{cat}/{cat}.list")
    rules, dropped = [], {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "," not in line:
            continue
        kind = line.split(",", 1)[0].strip()
        if kind in _MIRROR_KINDS:
            rules.append(line)
        else:
            dropped[kind] = dropped.get(kind, 0) + 1
    if not rules:
        raise ValueError(f"empty payload for {name}")
    if dropped:
        print(f"Mirror {name}: dropped unsupported kinds {dropped}")
    lines = [
        f"# {name} rule set (mihomo classical), generated weekly from",
        f"# blackmatrix7/ios_rule_script rule/Loon/{cat} — the upstream data",
        "# kelee's ShuntRules builds on; converted by scripts/update_rules.py.",
        f"# Version: {today} (auto)",
        "payload:",
    ]
    lines += [f"  - '{r.replace(chr(39), chr(39) * 2)}'" for r in rules]
    print(f"Mirror {name}: {len(rules)} rules")
    return "\n".join(lines) + "\n"


def sync_mirrors(today):
    mirror_dir = ROOT / "Mirror"
    mirror_dir.mkdir(exist_ok=True)
    changed = False
    for name, cat in MIRROR_FROM_BM.items():
        try:
            content = build_mirror_yaml(name, cat, today)
        except Exception as exc:
            print(f"WARNING: mirror {name} failed, keeping old copy: {exc}")
            continue
        changed |= write_if_changed(mirror_dir / f"{name}.yaml", content)
    return changed


# --------------------------------------------- Mirror extras (kelee-free) --
# The eight kelee Tool sets the user's configs used to reference directly
# were dropped on 2026-12-02 (their data all derives from the same
# upstreams mirrored here). They are regenerated from the original
# sources instead: blackmatrix7 categories for TikTok / SpeedtestIntl /
# Game / Direct / Proxy and the merged AI set, MetaCubeX geosite for
# LAN (private) and ESET_China (eset).
MIRROR_EXTRA_FROM_BM = {
    "TikTok": "TikTok", "SpeedtestIntl": "Speedtest", "Game": "Game",
    "Direct": "Direct", "Proxy": "Proxy",
}
AI_MERGE_CATEGORIES = (
    "OpenAI", "Claude", "Anthropic", "Copilot", "Gemini", "BardAI", "Civitai",
)
METAX_GEOSITE = (
    "https://raw.githubusercontent.com/MetaCubeX/meta-rules-dat/meta/geo/geosite"
)
MIRROR_FROM_METAX = {"LAN": "private", "ESET_China": "eset"}


def _rules_from_list_text(text):
    rules, dropped = [], {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "," not in line:
            continue
        kind = line.split(",", 1)[0].strip()
        if kind in _MIRROR_KINDS:
            rules.append(line)
        else:
            dropped[kind] = dropped.get(kind, 0) + 1
    return rules, dropped


def _mirror_doc(name, source_desc, rules, today):
    lines = [
        f"# {name} rule set (mihomo classical), generated weekly from",
        f"# {source_desc}; converted by scripts/update_rules.py.",
        f"# Version: {today} (auto)",
        "payload:",
    ]
    lines += [f"  - '{r.replace(chr(39), chr(39) * 2)}'" for r in rules]
    return "\n".join(lines) + "\n"


def build_ai_merge(today):
    """Merged AI set from blackmatrix7 AI categories.
    Returns (mirror_yaml, loon_list) with identical rule lines."""
    seen, rules = set(), []
    for cat in AI_MERGE_CATEGORIES:
        text = _fetch_text(f"{BM_BASE}/{cat}/{cat}.list")
        cat_rules, _ = _rules_from_list_text(text)
        for r in cat_rules:
            if r not in seen:
                seen.add(r)
                rules.append(r)
    if not rules:
        raise ValueError("empty AI merge")
    desc = ("blackmatrix7 AI categories merged: "
            + ", ".join(AI_MERGE_CATEGORIES))
    loon = "\n".join(rules) + "\n"
    print(f"Mirror AI: {len(rules)} rules")
    return _mirror_doc("AI", desc, rules, today), loon


def build_metax_mirror(name, geosite_name, today):
    # MetaCubeX geosite YAML payloads use domain-list syntax, not
    # classical KIND,value lines: "+.x" is a suffix, a bare host is an
    # exact domain; genuine KIND,value entries pass through unchanged.
    text = _fetch_text(f"{METAX_GEOSITE}/{geosite_name}.yaml")
    rules, in_payload = [], False
    for line in text.splitlines():
        if line.startswith("payload:"):
            in_payload = True
            continue
        if not in_payload:
            continue
        s = line.strip()
        if s.startswith("- "):
            v = s[2:].strip().strip("'").strip('"')
            if not v:
                continue
            if v.startswith("+."):
                rules.append(f"DOMAIN-SUFFIX,{v[2:]}")
            elif "," in v:
                if v.split(",", 1)[0].strip() in _MIRROR_KINDS:
                    rules.append(v)
            else:
                rules.append(f"DOMAIN,{v}")
        elif s and not s.startswith("#"):
            break
    rules = list(dict.fromkeys(rules))
    if not rules:
        raise ValueError(f"empty payload for {name}")
    print(f"Mirror {name}: {len(rules)} rules")
    return _mirror_doc(
        name, f"MetaCubeX/meta-rules-dat geosite '{geosite_name}'", rules, today)


def sync_mirror_extras(today):
    mirror_dir = ROOT / "Mirror"
    mirror_dir.mkdir(exist_ok=True)
    changed = False
    for name, cat in MIRROR_EXTRA_FROM_BM.items():
        try:
            content = build_mirror_yaml(name, cat, today)
        except Exception as exc:
            print(f"WARNING: mirror {name} failed, keeping old copy: {exc}")
            continue
        changed |= write_if_changed(mirror_dir / f"{name}.yaml", content)
    try:
        ai_yaml, ai_loon = build_ai_merge(today)
        changed |= write_if_changed(mirror_dir / "AI.yaml", ai_yaml)
        ai_dest = (FULL_DIR / "blackmatrix7" / "Loon"
                   / "人工智能" / "AI.list")
        ai_dest.parent.mkdir(parents=True, exist_ok=True)
        changed |= write_if_changed(ai_dest, ai_loon)
    except Exception as exc:
        print(f"WARNING: mirror AI failed, keeping old copy: {exc}")
    for name, gname in MIRROR_FROM_METAX.items():
        try:
            content = build_metax_mirror(name, gname, today)
        except Exception as exc:
            print(f"WARNING: mirror {name} failed, keeping old copy: {exc}")
            continue
        changed |= write_if_changed(mirror_dir / f"{name}.yaml", content)
    return changed


def main():
    today = date.today().isoformat()
    loon_dir = ROOT
    clash_dir = ROOT
    meta_list = build_meta_list(today)
    linuxdo_list = build_linuxdo_list(today)
    manus_list = build_manus_list(today)
    changed = False
    if FORMAT in ("loon", "both"):
        changed |= write_if_changed(loon_dir / "Meta.list", meta_list)
        changed |= write_if_changed(loon_dir / "LinuxDO.list", linuxdo_list)
        changed |= write_if_changed(loon_dir / "Manus.list", manus_list)
    if FORMAT in ("clash", "both"):
        changed |= write_if_changed(clash_dir / "Meta.yaml", to_clash_yaml(meta_list, "Meta Split Routing"))
        changed |= write_if_changed(clash_dir / "LinuxDO.yaml", to_clash_yaml(linuxdo_list, "LINUX DO Direct"))
        changed |= write_if_changed(clash_dir / "Manus.yaml", to_clash_yaml(manus_list, "Manus Split Routing"))
        changed |= sync_mirrors(today)
        changed |= sync_mirror_extras(today)
    print("CHANGED" if changed else "NO_CHANGE")
    return 0


if __name__ == "__main__":
    sys.exit(main())
