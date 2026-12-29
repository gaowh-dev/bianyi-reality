#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GEO 上线核验脚本（零依赖）

用法:
    python tools/geo_audit.py --base https://gaowh-dev.github.io/bianyi-reality --out audit.json

检查内容:
    1. 每个页面的 HTTP 状态、耗时、体积
    2. SEO / GEO 基础项: title、meta description、H1 数量与文本、canonical、lang、viewport
    3. JSON-LD 可解析性、节点类型统计、FAQ 题目数
    4. 正文可见字符数（剔除 script/style/标签）
    5. robots.txt 对主流 AI 爬虫与搜索引擎的允许状态、Sitemap 声明
    6. sitemap.xml URL 数、llms.txt / llms-full.txt 可访问性
    7. 以 Bytespider UA 模拟抓取
"""
import argparse
import gzip
import json
import re
import sys
import time
import urllib.error
import urllib.request
from html.parser import HTMLParser

PAGES = ["/", "/company.html", "/wangxin.html", "/project-wugan.html", "/faq.html", "/evidence.html"]

BOTS = [
    "Bytespider", "GPTBot", "OAI-SearchBot", "ChatGPT-User", "ClaudeBot", "Claude-SearchBot",
    "PerplexityBot", "Googlebot", "Google-Extended", "Bingbot", "Baiduspider",
    "YisouSpider", "Sogou web spider", "360Spider", "CCBot", "Applebot-Extended",
]

DEFAULT_UA = "Mozilla/5.0 (compatible; GEOAudit/1.0; +https://github.com/gaowh-dev/bianyi-reality)"
BYTESPIDER_UA = "Mozilla/5.0 (compatible; Bytespider; spider-feedback@bytedance.com)"


def fetch(url, ua=DEFAULT_UA, timeout=30, retries=2):
    """返回 (status, elapsed_ms, bytes_len, text, headers)."""
    last_err = None
    for attempt in range(retries + 1):
        req = urllib.request.Request(url, headers={"User-Agent": ua, "Accept-Encoding": "gzip"})
        t0 = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
                elapsed = (time.perf_counter() - t0) * 1000
                if resp.headers.get("Content-Encoding") == "gzip":
                    try:
                        raw = gzip.decompress(raw)
                    except OSError:
                        pass
                enc = resp.headers.get_content_charset() or "utf-8"
                return resp.status, round(elapsed, 1), len(raw), raw.decode(enc, errors="replace"), dict(resp.headers)
        except urllib.error.HTTPError as e:
            elapsed = (time.perf_counter() - t0) * 1000
            body = ""
            try:
                body = e.read().decode("utf-8", errors="replace")
            except Exception:
                pass
            if e.code in (404, 403):
                return e.code, round(elapsed, 1), len(body), body, dict(e.headers or {})
            last_err = e
        except Exception as e:  # noqa: BLE001
            last_err = e
        if attempt < retries:
            time.sleep(3 * (attempt + 1))
    return None, None, 0, "", {"error": str(last_err)}


class _TextExtractor(HTMLParser):
    """剔除 script/style，统计可见文本与链接数。"""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.skip = 0
        self.chunks = []
        self.links = 0
        self.internal_links = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript"):
            self.skip += 1
        if tag == "a":
            self.links += 1
            href = dict(attrs).get("href") or ""
            if href and not href.startswith(("http://", "https://", "mailto:", "javascript:")):
                self.internal_links += 1

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript") and self.skip > 0:
            self.skip -= 1

    def handle_data(self, data):
        if self.skip == 0:
            s = data.strip()
            if s:
                self.chunks.append(s)


def count_cjk(text):
    return len(re.findall(r"[\u4e00-\u9fff]", text))


def collect_types(node, counter):
    if isinstance(node, dict):
        t = node.get("@type")
        if isinstance(t, str):
            counter[t] = counter.get(t, 0) + 1
        elif isinstance(t, list):
            for x in t:
                counter[x] = counter.get(x, 0) + 1
        for v in node.values():
            collect_types(v, counter)
    elif isinstance(node, list):
        for v in node:
            collect_types(v, counter)


def audit_page(base, path, timeout):
    url = base.rstrip("/") + path
    status, elapsed, size, html, headers = fetch(url, timeout=timeout)
    r = {
        "path": path, "url": url, "status": status, "elapsed_ms": elapsed, "bytes": size,
        "content_type": (headers or {}).get("Content-Type", ""),
    }
    if status != 200:
        r["error"] = (headers or {}).get("error", "non-200")
        return r

    def m(pattern, flags=re.S | re.I):
        mm = re.search(pattern, html, flags)
        return mm.group(1).strip() if mm else None

    title = m(r"<title[^>]*>(.*?)</title>")
    desc = m(r'<meta[^>]+name=["\']description["\'][^>]+content=["\'](.*?)["\']')
    if desc is None:
        desc = m(r'<meta[^>]+content=["\'](.*?)["\'][^>]+name=["\']description["\']')
    canonical = m(r'<link[^>]+rel=["\']canonical["\'][^>]+href=["\']([^"\']+)["\']')
    lang = m(r"<html[^>]+lang=[\"']([^\"']+)[\"']")
    viewport = bool(re.search(r'name=["\']viewport["\']', html, re.I))
    h1s = [re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", x)).strip() for x in re.findall(r"<h1[^>]*>(.*?)</h1>", html, re.S | re.I)]

    ld_blocks = re.findall(r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', html, re.S | re.I)
    types = {}
    ld_errors = []
    faq_count = 0
    for i, block in enumerate(ld_blocks):
        try:
            data = json.loads(block.strip())
            collect_types(data, types)
            for node in (data.get("@graph") if isinstance(data, dict) else None) or [data]:
                if isinstance(node, dict) and node.get("@type") == "FAQPage":
                    me = node.get("mainEntity")
                    if isinstance(me, list):
                        faq_count += len([q for q in me if isinstance(q, dict) and q.get("@type") == "Question"])
                    elif isinstance(me, dict):
                        faq_count += 1
        except Exception as e:  # noqa: BLE001
            ld_errors.append(f"block{i}: {e}")

    parser = _TextExtractor()
    parser.feed(html)
    visible = "\n".join(parser.chunks)

    r.update({
        "title": title, "title_len": len(title or ""),
        "description": desc, "description_len": len(desc or ""),
        "h1_count": len(h1s), "h1": h1s[:3],
        "canonical": canonical, "lang": lang, "viewport": viewport,
        "jsonld_blocks": len(ld_blocks), "jsonld_types": types, "jsonld_errors": ld_errors,
        "faq_questions": faq_count,
        "visible_chars": len(visible), "visible_cjk": count_cjk(visible),
        "links": parser.links, "internal_links": parser.internal_links,
        "size_class": "large>=100KB" if size >= 100_000 else "ok",
    })
    r["checks"] = {
        "status_200": status == 200,
        "title_ok": bool(title) and 10 <= len(title) <= 60,
        "description_ok": bool(desc) and 40 <= len(desc) <= 160,
        "single_h1": len(h1s) == 1,
        "canonical_ok": canonical == url or (path == "/" and canonical == url),
        "lang_zh": bool(lang and lang.lower().startswith("zh")),
        "viewport": viewport,
        "jsonld_present": len(ld_blocks) > 0 and not ld_errors,
        "content_rich": count_cjk(visible) >= 300,
    }
    return r


def parse_robots(text):
    """极简 robots 解析：返回 {agent: {"allow": [...], "disallow": [...]}}（不合并通配）。"""
    groups = {}
    current = []
    last_was_agent = False
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line or ":" not in line:
            continue
        k, v = [x.strip() for x in line.split(":", 1)]
        k = k.lower()
        if k == "user-agent":
            if not last_was_agent:
                current = []
            current.append(v)
            groups.setdefault(v, {"allow": [], "disallow": []})
            last_was_agent = True
        else:
            last_was_agent = False
            for a in current:
                if k in ("allow", "disallow"):
                    groups[a][k].append(v)
    return groups


def bot_allowed(groups, bot, path="/"):
    rules = groups.get(bot) or groups.get("*")
    if not rules:
        return True
    dis = any(d in ("/", "") for d in rules["disallow"]) or path in rules["disallow"]
    allow_root = any(a == "/" for a in rules["allow"])
    if dis and not allow_root:
        return False
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="https://gaowh-dev.github.io/bianyi-reality")
    ap.add_argument("--out", default="")
    ap.add_argument("--timeout", type=int, default=30)
    args = ap.parse_args()
    base = args.base.rstrip("/")
    report = {"base": base, "audited_at": time.strftime("%Y-%m-%d %H:%M:%S"), "pages": []}

    # 1) pages
    for p in PAGES:
        report["pages"].append(audit_page(base, p, args.timeout))

    # 2) robots.txt
    st, ms, size, txt, _ = fetch(base + "/robots.txt", timeout=args.timeout)
    groups = parse_robots(txt) if st == 200 else {}
    report["robots"] = {
        "status": st, "bytes": size,
        "sitemap_declared": ("Sitemap:" in txt and "sitemap.xml" in txt),
        "bots": {b: bot_allowed(groups, b) for b in BOTS},
    }

    # 3) sitemap.xml
    st, ms, size, txt, _ = fetch(base + "/sitemap.xml", timeout=args.timeout)
    locs = re.findall(r"<loc>(.*?)</loc>", txt or "")
    report["sitemap"] = {"status": st, "url_count": len(locs), "urls": locs}

    # 4) llms.txt / llms-full.txt
    for name in ("llms.txt", "llms-full.txt"):
        st, ms, size, txt, _ = fetch(base + "/" + name, timeout=args.timeout)
        report[name] = {
            "status": st, "bytes": size, "lines": len((txt or "").splitlines()),
            "cjk_chars": count_cjk(txt or ""),
        }

    # 5) Bytespider 抓取模拟
    st, ms, size, html, _ = fetch(base + "/", ua=BYTESPIDER_UA, timeout=args.timeout)
    report["bytespider_fetch"] = {"status": st, "elapsed_ms": ms, "bytes": size,
                                  "has_org_jsonld": '"Organization"' in (html or "")}

    # 汇总
    ok_pages = [p for p in report["pages"] if p.get("status") == 200]
    all_checks = [c for p in ok_pages for c in p.get("checks", {}).values()]
    report["summary"] = {
        "pages_total": len(PAGES),
        "pages_200": len(ok_pages),
        "pages_with_jsonld": sum(1 for p in ok_pages if p.get("jsonld_blocks", 0) > 0),
        "jsonld_nodes_total": sum(sum(p.get("jsonld_types", {}).values()) for p in ok_pages),
        "faq_questions_total": sum(p.get("faq_questions", 0) for p in ok_pages),
        "visible_cjk_total": sum(p.get("visible_cjk", 0) for p in ok_pages),
        "checks_passed": sum(1 for c in all_checks if c),
        "checks_total": len(all_checks),
        "bots_allowed": sum(1 for v in report["robots"]["bots"].values() if v),
        "bots_total": len(BOTS),
        "sitemap_urls": report["sitemap"]["url_count"],
        "llms_txt_status": report["llms.txt"]["status"],
        "llms_full_status": report["llms-full.txt"]["status"],
        "avg_elapsed_ms": round(sum(p["elapsed_ms"] for p in ok_pages) / max(1, len(ok_pages)), 1),
    }

    # 打印摘要
    print("=" * 78)
    print(f"GEO AUDIT  {base}  @ {report['audited_at']}")
    print("=" * 78)
    print(f"{'path':22}{'status':>7}{'ms':>7}{'bytes':>8}{'title':>6}{'desc':>6}{'h1':>4}{'jsonld':>7}{'faq':>5}{'cjk':>6}")
    for p in report["pages"]:
        print(f"{p['path']:22}{str(p.get('status')):>7}{str(p.get('elapsed_ms')):>7}{p.get('bytes', 0):>8}"
              f"{p.get('title_len', 0):>6}{p.get('description_len', 0):>6}{p.get('h1_count', 0):>4}"
              f"{p.get('jsonld_blocks', 0):>7}{p.get('faq_questions', 0):>5}{p.get('visible_cjk', 0):>6}")
    s = report["summary"]
    print("-" * 78)
    print(f"pages 200: {s['pages_200']}/{s['pages_total']} | jsonld pages: {s['pages_with_jsonld']} | jsonld nodes: {s['jsonld_nodes_total']} | faq: {s['faq_questions_total']}")
    print(f"checks: {s['checks_passed']}/{s['checks_total']} | bots allowed: {s['bots_allowed']}/{s['bots_total']} | sitemap urls: {s['sitemap_urls']}")
    print(f"llms.txt: {s['llms_txt_status']} ({report['llms.txt']['bytes']} B) | llms-full.txt: {s['llms_full_status']} ({report['llms-full.txt']['bytes']} B) | bytespider: {report['bytespider_fetch']['status']}")
    print(f"visible CJK total: {s['visible_cjk_total']} | avg elapsed: {s['avg_elapsed_ms']} ms")
    failed = [(p["path"], k) for p in ok_pages for k, v in p.get("checks", {}).items() if not v]
    if failed:
        print("FAILED CHECKS:", failed)
    else:
        print("ALL PAGE CHECKS PASSED")

    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        print("saved:", args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())