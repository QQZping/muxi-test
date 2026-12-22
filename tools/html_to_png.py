import asyncio,sys
from playwright.async_api import async_playwright
async def main(html, out):
    async with async_playwright() as p:
        b=await p.chromium.launch(headless=True, executable_path='~/.cache/ms-playwright/chromium-1259/chrome-linux64/chrome', args=['--no-sandbox'])
        pg=await b.new_page(viewport={'width':1450,'height':900})
        await pg.goto('file://'+html); await pg.wait_for_timeout(500)
        await pg.screenshot(path=out, full_page=True)
        await b.close()
asyncio.run(main(sys.argv[1], sys.argv[2]))
