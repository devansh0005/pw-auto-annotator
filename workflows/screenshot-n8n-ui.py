#!/usr/bin/env python3
"""Screenshot the n8n UI for the Auto-Annotator run recording.
Authenticates with the n8n-auth session cookie, dismisses the first-run
onboarding modal, then captures:
  1. the workflow canvas (all 9 nodes)
  2. the executions list (two successful runs)
  3. the execution detail (green checkmarks on every node)
"""
import os, sys
from playwright.sync_api import sync_playwright

BASE = 'http://localhost:5678'
OUT = '/home/hatch/workspace/pw-annotation-assignment/workflows/n8n-run'
COOKIE = open('/tmp/n8n-cookie-value.txt').read().strip()
os.makedirs(OUT, exist_ok=True)

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    ctx = browser.new_context(viewport={'width': 1920, 'height': 1200})
    ctx.add_cookies([{
        'name': 'n8n-auth', 'value': COOKIE,
        'domain': 'localhost', 'path': '/', 'httpOnly': True, 'secure': False,
    }])
    page = ctx.new_page()

    def dismiss_modals():
        # first-run modals, in order: "Customize n8n to you", then the
        # free-license upsell ("Get paid features for free"). Both need
        # dismissing before the canvas is visible.
        try:
            modal = page.locator('text=Customize n8n to you')
            modal.wait_for(timeout=5000)
            for i in range(5):
                try:
                    page.locator('text=Select...').nth(i).click(timeout=2000)
                    page.wait_for_timeout(400)
                    page.locator('.el-select-dropdown__item, [role="option"]').first.click(timeout=2000)
                    page.wait_for_timeout(300)
                except Exception:
                    pass
            page.locator('text=Get started').click(timeout=3000)
            page.wait_for_timeout(1500)
            print('onboarding dismissed')
        except Exception:
            print('no onboarding modal')
        try:
            skip = page.locator('text=Skip')
            skip.first.wait_for(timeout=4000)
            skip.first.click(timeout=3000)
            page.wait_for_timeout(1200)
            print('license modal skipped')
        except Exception:
            print('no license modal')

    # 1. workflow canvas
    page.goto(f'{BASE}/workflow/Y7EL1ndBpvCF2YBK', wait_until='networkidle')
    page.wait_for_timeout(3000)
    dismiss_modals()
    page.wait_for_timeout(2000)
    page.screenshot(path=f'{OUT}/01-canvas.png')
    print('01-canvas.png')

    # 2. executions list
    page.goto(f'{BASE}/executions', wait_until='networkidle')
    page.wait_for_timeout(3000)
    try:
        page.locator('text=Got it').click(timeout=3000)
    except Exception:
        pass
    page.screenshot(path=f'{OUT}/02-executions.png')
    print('02-executions.png')

    # 3. execution detail (green nodes) — direct route
    page.goto(f'{BASE}/workflow/Y7EL1ndBpvCF2YBK/executions/6', wait_until='networkidle')
    page.wait_for_timeout(4000)
    print('execution detail url:', page.url)
    page.screenshot(path=f'{OUT}/03-execution-detail.png')
    print('03-execution-detail.png')

    browser.close()
print('done')
