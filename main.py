import feedparser
import requests
import os
import datetime
from bs4 import BeautifulSoup
from openai import OpenAI

# ===== 配置（从 GitHub Secrets 读取）=====
API_KEY = os.getenv("LLM_API_KEY")
API_BASE_URL = os.getenv("LLM_BASE_URL", "https://api.deepseek.com")
MODEL_NAME = os.getenv("LLM_MODEL", "deepseek-chat")
PUSHPLUS_TOKEN = os.getenv("PUSHPLUS_TOKEN")

# AI 新闻 RSS 源（可自行增减）
RSS_FEEDS = [
    {"name": "机器之心", "url": "https://www.jiqizhixin.com/rss"},
    {"name": "量子位", "url": "https://www.qbitai.com/feed"},
    {"name": "36氪 AI", "url": "https://36kr.com/feed"},
]

HEADERS = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36"}


def fetch_ai_news():
    """抓取过去24小时的AI新闻"""
    news_content = ""
    now = datetime.datetime.now(datetime.timezone.utc)
    one_day_ago = now - datetime.timedelta(hours=24)

    for feed in RSS_FEEDS:
        try:
            d = feedparser.parse(feed["url"])
            count = 0
            for entry in d.entries:
                published_time = None
                if hasattr(entry, 'published_parsed'):
                    published_time = datetime.datetime(
                        *entry.published_parsed[:6], tzinfo=datetime.timezone.utc
                    )
                if (published_time and published_time > one_day_ago) or (
                    not published_time and count < 3
                ):
                    news_content += f"- [{feed['name']}] {entry.title}: {entry.link}\n"
                    count += 1
                if count >= 5:
                    break
        except Exception as e:
            print(f"解析 {feed['name']} 失败: {e}")

    return news_content


def fetch_github_top10():
    """抓取 GitHub Trending 页面，取 Star 数最高的前10个项目"""
    try:
        resp = requests.get("https://github.com/trending", headers=HEADERS, timeout=15)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        results = []

        for article in soup.select("article.Box-row"):
            title_tag = article.select_one("h2 a")
            if not title_tag:
                continue
            full_name = " ".join(title_tag.get_text().split()).replace(" / ", "/")
            desc_tag = article.select_one("p")
            desc = " ".join(desc_tag.get_text().split()) if desc_tag else "暂无描述"
            # 获取总 Star 数
            star_link = article.select_one("a[href$='/stargazers']")
            star_count = star_link.get_text().strip() if star_link else "N/A"

            results.append({
                "name": full_name,
                "description": desc,
                "stars": star_count,
            })

        # 按 Star 数排序，取前10
        def parse_stars(s):
            s = s.replace(",", "").replace("k", "000").replace(" ", "")
            try:
                return int(s)
            except:
                return 0

        results.sort(key=lambda x: parse_stars(x["stars"]), reverse=True)
        top10 = results[:10]

        lines = []
        for i, item in enumerate(top10, 1):
            lines.append(
                f"{i}. **[{item['name']}](https://github.com/{item['name']})** "
                f"⭐ {item['stars']}\n   {item['description']}"
            )
        return "\n".join(lines)

    except Exception as e:
        print(f"GitHub 抓取失败: {e}")
        return "GitHub Trending 抓取失败"


def summarize_with_ai(news, github_top10):
    """调用大模型生成总结文案"""
    client = OpenAI(api_key=API_KEY, base_url=API_BASE_URL)

    prompt = f"""你是一位资深AI行业分析师。请根据以下信息，生成一份简洁有力的「AI日报」。

## AI 最新动态：
{news}

## GitHub 今日 Star 最高的 10 个项目：
{github_top10}

## 输出要求：
1. 用 Markdown 格式输出
2. 分为「🔥 AI 前沿动态」和「⭐ GitHub 热门项目」两个板块
3. AI 动态筛选最有价值的 5 条，每条一句话点评
4. GitHub 项目保留 Top 10，每个项目一句话说明亮点
5. 最后加一段「📌 今日总结」，用 2-3 句话概括今天的 AI 行业风向
6. 全文控制在 800 字以内，语言精炼专业
"""

    response = client.chat.completions.create(
        model=MODEL_NAME,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.7,
    )
    return response.choices[0].message.content


def send_to_wechat(content):
    """通过 PushPlus 推送到微信"""
    url = "http://www.pushplus.plus/send"
    data = {
        "token": PUSHPLUS_TOKEN,
        "title": f"📅 AI日报 | {datetime.date.today()}",
        "content": content,
        "template": "markdown",
    }
    resp = requests.post(url, json=data)
    print(f"推送结果: {resp.json()}")


if __name__ == "__main__":
    # 1. 抓取 AI 新闻
    print("📰 正在抓取 AI 新闻...")
    news = fetch_ai_news()

    # 2. 抓取 GitHub Top 10
    print("⭐ 正在抓取 GitHub Top 10...")
    github_top10 = fetch_github_top10()

    # 3. AI 总结
    print("🤖 正在 AI 总结...")
    summary = summarize_with_ai(news, github_top10)

    # 4. 推送到微信
    if PUSHPLUS_TOKEN:
        print("📲 正在推送到微信...")
        send_to_wechat(summary)
    else:
        print("未配置 PUSHPLUS_TOKEN，直接输出：")
        print(summary)
