import os
import random
import string
import requests
import urllib3
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
from urllib.parse import urlparse

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

base_dir = os.getcwd()

domain_file = os.path.join(base_dir, "domain.txt")
title_file = os.path.join(base_dir, "title.txt")
html_check_file = os.path.join(base_dir, "html.txt")

no_log_file = os.path.join(base_dir, "no.txt")
yes_log_file = os.path.join(base_dir, "yes.txt")

# 初始化日志文件
open(no_log_file, "w", encoding="utf-8").close()
open(yes_log_file, "w", encoding="utf-8").close()

write_lock = Lock()

headers = {
    "User-Agent": "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"
}

# 默认不走代理
proxies = None

# 如果你需要走本地代理，就启用下面这个
# proxies = {
#     "http": "http://127.0.0.1:7890",
#     "https": "http://127.0.0.1:7890"
# }


def read_lines_safely(filepath):
    if not os.path.exists(filepath):
        return []

    for enc in ["utf-8", "utf-8-sig", "gbk", "latin1"]:
        try:
            with open(filepath, "r", encoding=enc) as f:
                return [
                    line.strip().lstrip("\ufeff")
                    for line in f
                    if line.strip()
                ]
        except Exception:
            continue

    return []


def clean_domain(line):
    """
    支持：
    example.com
    www.example.com
    http://example.com
    https://example.com/abc
    """
    line = line.strip().lstrip("\ufeff")

    if not line:
        return ""

    if not line.startswith(("http://", "https://")):
        line = "http://" + line

    parsed = urlparse(line)
    host = parsed.netloc.lower().strip()

    # 去掉末尾 /
    host = host.strip("/")

    return host


def safe_keyword(keyword):
    """
    简单处理关键词，避免 URL 里出现空格和特殊符号
    """
    keyword = keyword.strip().lower()
    keyword = keyword.replace(" ", "-")
    keyword = keyword.replace("_", "-")

    allowed = string.ascii_lowercase + string.digits + "-"
    keyword = "".join(ch for ch in keyword if ch in allowed)

    keyword = keyword.strip("-")

    return keyword if keyword else "virtual"


def random_slug():
    """
    /virtuals/ 后面随机使用其中一种：
    1. 随机关键词
    2. 1-8 位随机数字
    3. 8 位随机字母
    """
    choices = []

    # 随机关键词
    if keywords:
        keyword = safe_keyword(random.choice(keywords))
        choices.append(keyword)

    # 1-8 位随机数字
    digits = "".join(
        random.choices(
            string.digits,
            k=random.randint(1, 8)
        )
    )
    choices.append(digits)

    # 8 位随机字母
    letters = "".join(
        random.choices(
            string.ascii_lowercase,
            k=8
        )
    )
    choices.append(letters)

    return random.choice(choices)


def build_url(scheme, domain):
    slug = random_slug()
    return f"{scheme}://{domain}/virtuals/{slug}/"


def check_url(url):
    try:
        resp = requests.get(
            url,
            headers=headers,
            proxies=proxies,
            timeout=60,
            verify=False,
            allow_redirects=True
        )

        html = resp.text or ""

        found = any(frag in html for frag in html_fragments)

        if found:
            return True, resp.status_code, url
        else:
            return False, resp.status_code, url

    except Exception:
        return False, None, url


def write_line(filepath, line):
    with write_lock:
        with open(filepath, "a", encoding="utf-8") as f:
            f.write(line + "\n")


def check_domain(domain):
    http_url = build_url("http", domain)
    https_url = build_url("https", domain)

    http_ok, http_code, http_checked_url = check_url(http_url)
    https_ok, https_code, https_checked_url = check_url(https_url)

    # http 和 https 都成功，只保留 https
    if http_ok and https_ok:
        print(f"{domain} ✅ http/https 都匹配，保留 https")
        print(f"  HTTP : {http_checked_url}")
        print(f"  HTTPS: {https_checked_url}")
        write_line(yes_log_file, f"https://{domain}")
        return

    # 只有 https 成功
    if https_ok:
        print(f"{domain} ✅ https 匹配")
        print(f"  HTTPS: {https_checked_url}")
        write_line(yes_log_file, f"https://{domain}")
        return

    # 只有 http 成功
    if http_ok:
        print(f"{domain} ✅ http 匹配")
        print(f"  HTTP: {http_checked_url}")
        write_line(yes_log_file, f"http://{domain}")
        return

    # 都失败
    print(f"{domain} ❌ 不匹配 http={http_code} https={https_code}")
    print(f"  HTTP : {http_checked_url}")
    print(f"  HTTPS: {https_checked_url}")
    write_line(no_log_file, domain)


# 读取关键词
keywords = read_lines_safely(title_file)

# 读取 HTML 匹配片段
html_fragments = read_lines_safely(html_check_file)

if not html_fragments:
    print("⚠️ html.txt 为空，没有匹配片段，程序停止")
    exit()

# 读取域名并去重
raw_domains = read_lines_safely(domain_file)

domains = set()

for line in raw_domains:
    domain = clean_domain(line)
    if domain:
        domains.add(domain)

domains = sorted(domains)

if not domains:
    print("⚠️ domain.txt 为空，没有可检测域名")
    exit()

print(f"读取到 {len(domains)} 个唯一域名")
print(f"读取到 {len(html_fragments)} 条 HTML 匹配片段")
print(f"读取到 {len(keywords)} 条关键词")
print("开始检测...\n")

with ThreadPoolExecutor(max_workers=20) as executor:
    executor.map(check_domain, domains)

print("\n✅ 检测完成")
print(f"成功结果写入：{yes_log_file}")
print(f"失败结果写入：{no_log_file}")