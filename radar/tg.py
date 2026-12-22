"""Telegram alerts. Needs TELEGRAM_BOT_TOKEN; TELEGRAM_CHAT_ID can be found with `python3 -m radar.tg`."""
import json, os, urllib.request, urllib.parse


def _call(method, **params):
    token = os.environ["TELEGRAM_BOT_TOKEN"]
    data = urllib.parse.urlencode(params).encode()
    with urllib.request.urlopen(f"https://api.telegram.org/bot{token}/{method}", data=data, timeout=20) as r:
        return json.load(r)


def enabled():
    return bool(os.environ.get("TELEGRAM_BOT_TOKEN") and os.environ.get("TELEGRAM_CHAT_ID"))


def send(text):
    return _call("sendMessage", chat_id=os.environ["TELEGRAM_CHAT_ID"], text=text,
                 parse_mode="HTML", disable_web_page_preview="true")


def _liq(v):
    return "unknown" if v is None else f"${float(v):,.0f}"


def format_alert(row, dashboard_url=""):
    m = row["metrics"]
    lines = [f"<b>{row['score']:.0f}/100</b> {row['name']}",
             *[f"• {r}" for r in row["reasons"]],
             f"{m['n_buyers']} buyers, {m['n_trades']} trades, liq {_liq(row.get('liq_usd'))}",
             f"https://www.geckoterminal.com/solana/pools/{row['pool']}"]
    if dashboard_url:
        lines.append(dashboard_url)
    lines.append("Data: CoinGecko")
    return "\n".join(lines)


if __name__ == "__main__":
    # send /start to your bot first, then run this to see chat ids
    for u in _call("getUpdates").get("result", []):
        chat = (u.get("message") or {}).get("chat") or {}
        if chat:
            print(chat.get("id"), chat.get("username") or chat.get("title"))
