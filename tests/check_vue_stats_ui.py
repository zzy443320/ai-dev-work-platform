# -*- coding: utf-8 -*-
"""Check the displayed usage figures against a real temporary ledger."""
import json
from datetime import datetime

from playwright.sync_api import expect, sync_playwright

from temp_server import launch_chromium, serve


def seed(server):
    timestamp = datetime.now().isoformat(timespec='seconds')
    data = [
        ('defect', 'deepseek-flash', 1200, 800, 3.2, True, False),
        ('defect', 'deepseek-flash', 400, 260, 1.8, True, True),
        ('chat', 'deepseek-flash', 900, 1500, 5.5, True, False),
        ('team', 'deepseek-pro', 3000, 0, 30, False, False),
    ]
    records = [
        {'ts': timestamp, 'kind': kind, 'model': model, 'title': kind,
         'input_tokens': incoming, 'output_tokens': outgoing, 'total_tokens': incoming + outgoing,
         'seconds': seconds, 'ok': ok, 'estimated': estimated}
        for kind, model, incoming, outgoing, seconds, ok, estimated in data
    ]
    (server.root / 'usage/usage.jsonl').write_text('\n'.join(map(json.dumps, records)) + '\n', encoding='utf-8')


def main():
    with serve() as server, sync_playwright() as playwright:
        seed(server)
        browser = launch_chromium(playwright)
        try:
            page = browser.new_page()
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(server.base + '/?module=stats')
            work = page.locator('#usage-workspace')
            expect(work.locator('.workspace-metrics strong')).to_have_text(['4', '8,060', '75%', '10.1s'])
            expect(work.get_by_role('listitem', name='8,060 tokens', exact=False)).to_have_count(1)
            work.get_by_role('button', name='按模型').click()
            expect(work.get_by_role('progressbar', name='deepseek-pro')).to_have_attribute('value', '37.2')
            expect(work.get_by_text('成功 · 估算', exact=True)).to_be_visible()
            expect(work.get_by_text('失败', exact=True)).to_be_visible()
            with page.expect_response('**/api/usage/report?days=7&granularity=day'):
                work.get_by_role('button', name='近 7 天').click()
            expect(work.get_by_role('listitem')).to_have_count(7)
            with page.expect_response('**/api/usage/report?days=7&granularity=week'):
                work.get_by_label('趋势粒度').select_option('week')
            expect(work.get_by_role('listitem')).not_to_have_count(7)
            page.route('**/api/usage/report?days=90&granularity=week', lambda route: route.abort())
            work.get_by_role('button', name='近 90 天').click()
            expect(work.get_by_role('alert')).to_contain_text('显示上次读取的记录')
            expect(work.locator('.workspace-metrics strong')).to_have_text(['4', '8,060', '75%', '10.1s'])
            assert not errors, errors
        finally:
            browser.close()
    print('Usage aggregation, granularity, model attribution and retry state passed')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
