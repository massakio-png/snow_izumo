import asyncio, json
from playwright.async_api import async_playwright
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); pg = await b.new_page()
        logs=[]; pg.on("console", lambda m: logs.append(m.type+": "+m.text[:300]))
        await pg.goto("https://massakio-png.github.io/snow_izumo/drift/?v=31", wait_until="networkidle", timeout=120000)
        await pg.wait_for_timeout(25000)
        r = await pg.evaluate("""()=>({sun: SUN? {ds:SUN.ds,pd:SUN.pd,sunH:SUN.sunH,res:SUN.res}:SUN, note: (document.getElementById('sunnote')||{}).innerText, list:[...document.querySelectorAll('#plist li')].map(li=>li.innerText.replace(/\\n/g,' | '))})""")
        print("R", json.dumps(r, ensure_ascii=False))
        print("LOGS", json.dumps([l for l in logs if 'error' in l.lower()][:10], ensure_ascii=False))
        await b.close()
asyncio.run(main())
