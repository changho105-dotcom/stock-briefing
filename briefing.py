import os, time, datetime, requests

ANTHROPIC_API_KEY  = os.environ["ANTHROPIC_API_KEY"]
TELEGRAM_BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
TELEGRAM_CHAT_ID   = os.environ["TELEGRAM_CHAT_ID"]

KR_STOCKS = [
    ("000660","SK하이닉스"),("000720","현대건설"),("449180","Sol미국양자컴퓨팅10"),
    ("005380","현대차"),("005935","삼성전자우"),("006800","미래에셋증권"),
    ("010120","LS일렉트릭"),("449800","Kodex미국광통신네트워크"),("034020","두산에너빌리티"),
    ("009540","한화오션"),("069500","TIGER 200"),("103590","일진전기"),
    ("200470","에이디테크놀로지"),("229200","TIGER 코스닥150"),("267260","HD현대일렉트릭"),
    ("396500","Kodex신재생에너지액티브"),("459580","ACE 원자력Top10"),("462900","Kodex 로봇액티브"),
    ("468300","Plus K방산"),("474220","Hanaro전력설비투자"),("475560","DRAM"),
]

US_STOCKS = [
    ("GE","GE"),("GEV","GE Vernova"),("IONQ","IonQ"),("SOXL","SOXL"),
    ("SPY","SPY"),("SYY","Sysco"),("AMZN","아마존"),("GOOG","구글"),
    ("HYDR","글로벌수소 HYDR"),("NVDA","엔비디아"),("QTUM","QTUM"),
    ("RKLB","Rocket Lab"),("TQQQ","TQQQ"),
]

def fetch_kr_prices():
    from pykrx import stock as krx
    today = datetime.date.today()
    to_date = today.strftime("%Y%m%d")
    from_date = (today - datetime.timedelta(days=14)).strftime("%Y%m%d")
    results = []
    for ticker, name in KR_STOCKS:
        try:
            df = krx.get_market_ohlcv_by_date(from_date, to_date, ticker)
            if df is None or len(df) < 2:
                results.append({"ticker":ticker,"name":name,"error":True}); continue
            latest, prev = df.iloc[-1], df.iloc[-2]
            close, prev_c = int(latest["종가"]), int(prev["종가"])
            change = close - prev_c
            rate = round(change / prev_c * 100, 2)
            results.append({"ticker":ticker,"name":name,"market":"KR","price":close,"change":change,"rate":rate})
            print(f"  ✓ {name}: {close:,}원 ({rate:+.2f}%)")
        except Exception as e:
            print(f"  ✗ {name}: {e}")
            results.append({"ticker":ticker,"name":name,"error":True})
        time.sleep(0.4)
    return results

def fetch_us_prices():
    import yfinance as yf
    results = []
    for ticker, name in US_STOCKS:
        try:
            hist = yf.Ticker(ticker).history(period="5d")
            if hist is None or len(hist) < 2:
                results.append({"ticker":ticker,"name":name,"error":True}); continue
            close = round(float(hist["Close"].iloc[-1]), 2)
            prev_c = round(float(hist["Close"].iloc[-2]), 2)
            change = round(close - prev_c, 2)
            rate = round(change / prev_c * 100, 2)
            results.append({"ticker":ticker,"name":name,"market":"US","price":close,"change":change,"rate":rate})
            print(f"  ✓ {name}: ${close} ({rate:+.2f}%)")
        except Exception as e:
            print(f"  ✗ {name}: {e}")
            results.append({"ticker":ticker,"name":name,"error":True})
        time.sleep(0.2)
    return results

def stock_line(d):
    if d.get("error"): return f"  • {d['name']}({d['ticker']}): 데이터 오류"
    if d["market"] == "KR":
        sign = "▲" if d["change"]>0 else ("▼" if d["change"]<0 else "—")
        return f"  • {d['name']}: {d['price']:,}원 {sign}{abs(d['rate']):.2f}%"
    else:
        sign = "▲" if d["change"]>0 else ("▼" if d["change"]<0 else "—")
        return f"  • {d['name']}({d['ticker']}): ${d['price']} {sign}{abs(d['rate']):.2f}%"

def generate_briefing(kr_data, us_data):
    kst = datetime.datetime.utcnow() + datetime.timedelta(hours=9)
    today_str = kst.strftime("%Y년 %m월 %d일")
    kr_text = "\n".join(stock_line(d) for d in kr_data)
    us_text = "\n".join(stock_line(d) for d in us_data)
    prompt = f"""오늘({today_str}) 주식 포트폴리오 브리핑을 작성해주세요.

🇰🇷 한국 종목
{kr_text}

🇺🇸 미국 종목
{us_text}

아래 형식으로 작성하세요:

📊 오늘의 시장
(전반적 흐름 2문장)

📈 주목 종목
(상승/하락 두드러진 종목 위주, 종목당 1문장)

🏷 섹터 흐름
반도체 | 방산 | 에너지/원전 | ETF | 미국 성장주

💡 오늘의 인사이트
(투자자 관점 포인트 2문장)

⚠️ 본 브리핑은 정보 제공 목적이며 투자 권유가 아닙니다."""
    resp = requests.post(
        "https://api.anthropic.com/v1/messages",
        headers={"x-api-key":ANTHROPIC_API_KEY,"anthropic-version":"2023-06-01","content-type":"application/json"},
        json={"model":"claude-opus-4-5","max_tokens":2000,"messages":[{"role":"user","content":prompt}]},
        timeout=60,
    )
    resp.raise_for_status()
    return resp.json()["content"][0]["text"]

def send_telegram(text):
    MAX = 4000
    chunks = []
    while len(text) > MAX:
        cut = text[:MAX].rfind("\n\n")
        if cut < 100: cut = text[:MAX].rfind("\n")
        if cut < 0: cut = MAX
        chunks.append(text[:cut])
        text = text[cut:].lstrip("\n")
    chunks.append(text)
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    for i, chunk in enumerate(chunks):
        prefix = f"({i+1}/{len(chunks)}) " if len(chunks)>1 else ""
        r = requests.post(url, json={"chat_id":TELEGRAM_CHAT_ID,"text":prefix+chunk,"disable_web_page_preview":True}, timeout=15)
        if r.status_code == 200:
            print(f"  ✓ 텔레그램 전송 완료 ({i+1}/{len(chunks)})")
        else:
            print(f"  ✗ 오류: {r.status_code} {r.text}")
        time.sleep(0.5)

def main():
    kst = datetime.datetime.utcnow() + datetime.timedelta(hours=9)
    print(f"📈 주식 브리핑 시작: {kst:%Y-%m-%d %H:%M} KST")
    print("\n[1/3] 🇰🇷 한국 주가 수집...")
    kr_data = fetch_kr_prices()
    print("\n[2/3] 🇺🇸 미국 주가 수집...")
    us_data = fetch_us_prices()
    print("\n[3/3] 🤖 AI 브리핑 생성...")
    briefing = generate_briefing(kr_data, us_data)
    header = f"📈 주식 브리핑 — {kst:%m/%d %H:%M} KST\n\n"
    send_telegram(header + briefing)
    print("\n✅ 완료!")

if __name__ == "__main__":
    main()
