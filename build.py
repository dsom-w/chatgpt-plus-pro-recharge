#!/usr/bin/env python3
"""Build the GitHub Pages site.

  README.md      -> index.html            (home)
  pages/<x>.md   -> <slug>/index.html     (one page per search intent)

Run `python3 build.py` after editing any .md, then commit. Pages serves the committed HTML from the main branch (no Actions workflow), so
always run it and commit the generated files.
Requires: pip install markdown
"""
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
import glob
import html
import json
import os
import re
import unicodedata
from datetime import date

import markdown
from markdown.extensions.toc import TocExtension

SITE_URL = "https://dsom-w.github.io/chatgpt-plus-pro-recharge/"
REPO_URL = "https://github.com/dsom-w/chatgpt-plus-pro-recharge"
# 访问统计（自建 Umami）与导流来源名：每个站用自己的 utm_source，OKAI66 那边才能按站区分。
UMAMI_ID = "bffe97ab-ec82-450f-9aa1-faa82bce9e54"
REPO = "05"
UTM_SOURCE = "dsom-pro-recharge"
OG_IMAGE = SITE_URL + "images/chatgpt/1-1-plans.webp"
PUBLISHED = "2026-11-11"

HOME = {
    "slug": "",
    "nav": "ChatGPT 充值入口",
    # Google shows roughly 30 CJK characters of a title; keep the front loaded.
    "title": "ChatGPT 充值入口与教程 2026：Plus / Pro 支付宝微信 4 步开通",
    "description": (
        "ChatGPT 怎么充值？国内用支付宝、微信给自己的账号充值 ChatGPT Plus / Pro 的入口和 4 步流程，"
        "附实测截图与人民币价格；按 OpenAI 官方定价页对比 Free、Go、Plus、Pro 各档区别，"
        "并整理充值没到账、校验失败、付款未获批准等常见问题的解决办法。"
    ),
    "keywords": (
        "ChatGPT 充值, ChatGPT 充值入口, ChatGPT 充值教程, ChatGPT Plus 充值, ChatGPT Pro 充值, "
        "ChatGPT Plus 和 Pro 区别, ChatGPT Go Plus Pro 区别, ChatGPT Plus 多少钱, "
        "ChatGPT 充值 支付宝, ChatGPT 充值 微信, GPT 充值, ChatGPT 国内充值"
    ),
    "cta": "支付宝 / 微信充值 ChatGPT Plus / Pro · 查看实时价格与开通流程",
    "cta_url": "https://okai66.com/?utm_source=github&utm_medium=pages&utm_campaign=recharge-sticky-home",
}


# ---------- helpers ----------

def github_slug(text: str) -> str:
    """Mimic GitHub's heading anchors so README links keep working."""
    text = unicodedata.normalize("NFKC", text).strip().lower()
    text = re.sub(r"[^\w\s-]", "", text)
    return text.replace(" ", "-")


def parse_front_matter(src: str):
    m = re.match(r"^---\n(.*?)\n---\n", src, re.S)
    if not m:
        return {}, src
    meta = {}
    for line in m.group(1).splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip()
    return meta, src[m.end():]


def convert_alerts(md: str) -> str:
    """GitHub `> [!TIP]` blockquotes -> <div class="alert tip">."""
    out, i, lines = [], 0, md.split("\n")
    while i < len(lines):
        m = re.match(r"^> \[!(NOTE|TIP|IMPORTANT|WARNING|CAUTION)\]\s*$", lines[i])
        if not m:
            out.append(lines[i]); i += 1; continue
        kind = m.group(1).lower()
        body = []
        i += 1
        while i < len(lines) and lines[i].startswith(">"):
            body.append(re.sub(r"^> ?", "", lines[i])); i += 1
        out.append(f'<div class="alert {kind}" markdown="1">')
        out.append(f'<p class="alert-title">{m.group(1).title()}</p>')
        out.extend(body)
        out.append("</div>")
    return "\n".join(out)


def extract_faq(md: str):
    faq = []
    sec = md.split("## 常见问题 FAQ", 1)
    if len(sec) < 2:
        return faq
    body = sec[1].split("\n## ", 1)[0]
    for q, a in re.findall(r"### Q：(.+?)\n+(.+?)(?=\n### |\Z)", body, re.S):
        a = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", a)
        a = re.sub(r"[*`]", "", a).strip()
        faq.append({"@type": "Question", "name": q.strip(),
                    "acceptedAnswer": {"@type": "Answer", "text": a}})
    return faq


def render_markdown(body_md: str, depth: int) -> str:
    # GitHub starts a list right after a paragraph line; python-markdown needs a blank line.
    body_md = re.sub(r"(?m)^(?![\s>*\-]|\d+\.)(.+)\n(?=(?:[-*]|\d+\.) )", r"\1\n\n", body_md)
    md = markdown.Markdown(extensions=[
        "tables", "fenced_code", "md_in_html", "sane_lists",
        TocExtension(slugify=lambda v, s: github_slug(v), toc_depth="2-3"),
    ])
    out = md.convert(convert_alerts(body_md))
    # External links open in a new tab; our own links stay dofollow.
    out = re.sub(r'<a href="(https?://[^"]+)"', r'<a href="\1" target="_blank" rel="noopener"', out)
    # Links to the GitHub Pages site itself: make them relative so they work in any deploy.
    out = out.replace(f'href="{SITE_URL}"', 'href="' + ("../" * depth or "./") + '"')
    out = re.sub(r'href="' + re.escape(SITE_URL) + r'([a-z0-9-]+)/" target="_blank" rel="noopener"',
                 lambda m: 'href="' + ("../" * depth) + m.group(1) + '/"', out)
    out = re.sub(r'href="' + re.escape(SITE_URL) + r'" target="_blank" rel="noopener"',
                 'href="' + ("../" * depth or "./") + '"', out)
    # A bold line whose link starts with 👉 is a call to action -> button.
    out = re.sub(r'<p><strong>👉 ?<a ([^>]*)>(.*?)</a></strong>(.*?)</p>',
                 r'<p class="cta-wrap"><a class="cta" \1>\2 →</a>\3</p>', out, flags=re.S)
    out = re.sub(r'<strong>👉 ?<a ([^>]*)>(.*?)</a></strong>',
                 r'<a class="cta" \1>\2 →</a>', out, flags=re.S)
    out = out.replace("<table>", '<div class="table-wrap"><table>').replace("</table>", "</table></div>")
    out = re.sub(r'<img ', '<img loading="lazy" decoding="async" ', out)
    if depth:
        out = out.replace('src="images/', 'src="' + "../" * depth + 'images/')
    return out


# ---------- build ----------

# Only public destinations may be included in telemetry. /order is a lookup form,
# never an order detail URL. A new destination must be classified before publication.
MERCHANT_PATHS = {"/", "/chatgpt-plus", "/plus-price", "/order", "/help", "/guide",
                  "/faq", "/codex", "/purchase-credits", "/blog/codex-login-phone-verify"}
UTM_KEYS = {"utm_source", "utm_medium", "utm_campaign", "utm_content"}


def link_position(section, in_table, button, sticky, footer, slug):
    if sticky:
        return "sticky"
    if footer:
        return "footer"
    if section.startswith("常见问题"):
        return "faq"
    if section.startswith("资料来源"):
        return "sources"
    if section == "关于本文":
        return "disclosure"
    if section == "english-summary":
        return "other"
    if button:
        if not section:
            return "article_top" if slug else "home_hero"
        return "article_end" if section == "一句话总结" else "article_mid"
    # Includes the quote link in the note immediately below a price table.
    if any(term in section for term in ("价格速查", "价格表", "充值价格", "订阅费用对比")):
        return "price_table"
    if in_table:
        return "quick_table" if section.startswith("按你当前") else "table"
    return "body"


def link_intent(path, position, button, slug, campaign, label):
    # Support overrides even source citations, buttons and stale campaign names.
    if path == "/order":
        return "order"
    if path == "/help":
        return "help"
    if position in {"sources", "disclosure", "footer"} or path.startswith(("/guide", "/faq", "/blog/")):
        return "reference"
    if path in {"/codex", "/purchase-credits"}:
        return "codex"
    if button and slug in {"renew", "cancel-refund"}:
        return "renew"
    if campaign in {"recharge-quick", "recharge-step1", "recharge-pro-mid", "recharge-sticky-pro"}:
        return "plans"
    if path == "/plus-price" or campaign == "recharge-sticky-home" or "报价" in label:
        return "price"
    if "查看当前套餐" in label:
        return "plans"
    return "open" if button or path == "/chatgpt-plus" else "reference"


def tag_outbound(page: str, slug: str) -> str:
    """Annotate generated HTML without rewriting article text, IDs or unrelated links."""
    section = ""
    in_table = footer = False
    used = set()

    def fix(m):
        nonlocal section, in_table, footer
        token = m[0]
        if token.startswith("<h2"):
            heading = re.search(r'\sid="([^"]+)"', token)
            section = heading[1] if heading else "other"
            return token
        if token.startswith(("<table", "</table")):
            in_table = not token.startswith("</")
            return token
        if token.startswith(("<footer", "</footer")):
            footer = token.startswith("<footer")
            return token

        tag, label = token.split(">", 1)
        href = re.search(r'\shref="([^"]+)"', tag)
        if not href:
            return token
        parts = urlsplit(html.unescape(href[1]))
        if parts.scheme != "https" or parts.netloc != "okai66.com":
            return token
        pairs = parse_qsl(parts.query, keep_blank_values=True)
        q = dict(pairs)
        if (parts.path not in MERCHANT_PATHS or parts.fragment or len(pairs) != len(q)
                or set(q) - UTM_KEYS or any(not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", v) for v in q.values())):
            raise ValueError(f"Unexpected merchant path or parameters: {slug or 'home'}")
        classes = re.search(r'\sclass="([^"]+)"', tag)
        button = bool(classes and "cta" in classes[1].split())
        position = link_position(section, in_table, button, 'data-sticky' in tag, footer, slug)
        campaign = q.get("utm_campaign", slug or "home")
        intent = link_intent(parts.path, position, button, slug, campaign, label)
        if slug == "not-active" and intent not in {"order", "help"}:
            raise ValueError("not-active must only link to order lookup or support")

        # Strip only our GitHub-specific namespace. Keep legacy Pages campaigns
        # (some describe a slot rather than the slug) and any explicit content.
        prefix = f"r{REPO}_"
        entry = q.get("utm_content", "")
        if q.get("utm_medium") == "readme" and entry.startswith(prefix):
            entry = entry[len(prefix):]
            if not re.fullmatch(f"{position}_{intent}(_[0-9]+)?", entry):
                raise ValueError(f"README attribution disagrees with layout: {entry}")
        if not entry:
            entry = stem = f"{position}_{intent}"
            n = 1
            while entry in used:
                n += 1
                entry = f"{stem}_{n}"
        if entry in used:
            raise ValueError(f"Duplicate entry in {slug or 'home'}: {entry}")
        used.add(entry)
        tags = dict(utm_source=UTM_SOURCE, utm_medium="pages", utm_campaign=campaign, utm_content=entry)
        url = html.escape(urlunsplit(parts._replace(query=urlencode(tags))))
        attrs = (f'data-entry="{entry}" data-position="{position}" data-intent="{intent}" '
                 f'data-to="{parts.path}" data-campaign="{campaign}" href="{url}"')
        return tag.replace(f'href="{href[1]}"', attrs) + ">" + label

    # Only the builder's h2 ids, context boundaries and complete anchors are needed.
    return re.sub(r'<h2\b[^>]*>|</?(?:table|footer)\b[^>]*>|<a\b[^>]*>.*?</a>', fix, page, flags=re.S)


def build_page(meta, body_md, all_pages, tpl):
    depth = 1 if meta["slug"] else 0
    url = SITE_URL + (meta["slug"] + "/" if meta["slug"] else "")
    rel_root = "../" * depth or "./"

    h1 = re.search(r"^# (.+)$", body_md, re.M).group(1).strip()
    body_md = re.sub(r"^\s*# .+\n", "", body_md, count=1)
    upd = re.search(r"最后更新：(\d{4}) 年 (\d{1,2}) 月 (\d{1,2}) 日", body_md)
    modified = date(*map(int, upd.groups())).isoformat() if upd else date.today().isoformat()

    content = render_markdown(body_md, depth)

    nav = "".join(
        f'<a href="{rel_root}{p["slug"] + "/" if p["slug"] else ""}"'
        + (' aria-current="page"' if p["slug"] == meta["slug"] else "")
        + f'>{html.escape(p["nav"])}</a>'
        for p in all_pages)

    ld = [{
        "@context": "https://schema.org", "@type": "Article",
        "headline": h1, "description": meta["description"], "inLanguage": "zh-CN",
        "image": OG_IMAGE, "datePublished": meta.get("published", PUBLISHED), "dateModified": modified,
        "author": {"@type": "Person", "name": "dsom-w", "url": "https://github.com/dsom-w"},
        "mainEntityOfPage": url,
    }]
    faq = extract_faq(body_md)
    if faq:
        ld.append({"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": faq})
    if depth:
        ld.append({"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": HOME["nav"], "item": SITE_URL},
            {"@type": "ListItem", "position": 2, "name": meta["nav"], "item": url}]})

    sticky_path = urlsplit(meta["cta_url"]).path
    sticky_label = {"/order": "查原订单", "/help": "查看帮助"}.get(sticky_path, "去看看")
    page = tpl.replace("{{STICKY_LABEL}}", sticky_label)
    for k, v in {
        "TITLE": html.escape(meta["title"]), "H1": html.escape(h1),
        "DESCRIPTION": html.escape(meta["description"]), "KEYWORDS": html.escape(meta["keywords"]),
        "URL": url, "SITE_URL": SITE_URL, "REPO_URL": REPO_URL, "OG_IMAGE": OG_IMAGE,
        "MODIFIED": modified, "NAV": nav, "CTA": html.escape(meta["cta"]), "CTA_URL": html.escape(meta["cta_url"]),
        "REPO": REPO, "PAGE": html.escape(meta["slug"] or "home"), "FROM": urlsplit(url).path,
        "JSONLD": json.dumps(ld, ensure_ascii=False, indent=1), "CONTENT": content,
        "ROOT": rel_root, "UMAMI_ID": UMAMI_ID, "HOST": urlsplit(SITE_URL).netloc,
    }.items():
        page = page.replace("{{" + k + "}}", v)
    page = tag_outbound(page, meta["slug"])

    out_dir = meta["slug"] or "."
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "index.html"), "w", encoding="utf-8") as f:
        f.write(page)
    return {"url": url, "modified": modified, "h1": h1, "faq": len(faq), **meta}


def main():
    tpl = open("template.html", encoding="utf-8").read()
    pages = []  # (meta, body)
    pages.append((HOME, open("README.md", encoding="utf-8").read()))
    for path in sorted(glob.glob("pages/*.md")):
        meta, body = parse_front_matter(open(path, encoding="utf-8").read())
        for k in ("slug", "title", "nav", "description", "keywords", "cta", "cta_url"):
            assert meta.get(k), f"{path}: missing front matter `{k}`"
        pages.append((meta, body))
    metas = [m for m, _ in pages]

    built = [build_page(m, b, metas, tpl) for m, b in pages]

    with open("sitemap.xml", "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n'
                '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n')
        for i, b in enumerate(built):
            f.write(f'  <url><loc>{b["url"]}</loc><lastmod>{b["modified"]}</lastmod>'
                    f'<changefreq>weekly</changefreq><priority>{"1.0" if i == 0 else "0.8"}</priority></url>\n')
        f.write('</urlset>\n')
    with open("robots.txt", "w", encoding="utf-8") as f:
        f.write(f"User-agent: *\nAllow: /\n\nSitemap: {SITE_URL}sitemap.xml\n")
    with open("llms.txt", "w", encoding="utf-8") as f:
        f.write(f"# {HOME['nav']}\n\n> {HOME['description']}\n\n## 页面\n\n")
        for b in built:
            f.write(f"- [{b['h1']}]({b['url']}): {b['description']}\n")
        f.write(f"\n## 来源\n\n- 仓库：{REPO_URL}\n- 内容许可：CC BY-NC-SA 4.0\n")

    for b in built:
        print(f"{b['url']:<60} FAQ={b['faq']} lastmod={b['modified']}")


if __name__ == "__main__":
    main()
