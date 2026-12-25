# -*- coding: utf-8 -*-
"""Installed Vue bundle, module navigation and workspace smoke checks."""
from playwright.sync_api import expect, sync_playwright

from temp_server import launch_chromium, serve


MODULES = {
    'stats': '统计', 'chat': '问答', 'defect': '缺陷修复', 'team': '长任务作业',
    'req': '需求开发', 'reqdev': 'Figma 转代码', 'apidebug': '接口联调', 'codetest': '代码测试',
    'selftest': '自测', 'uiwalk': 'UI 走查', 'resources': '资源汇总',
    'extensions': '扩展能力', 'config': '配置', 'logs': '日志',
}


def install_fixtures(page):
    def respond(path, data):
        page.route(f'**/api/{path}', lambda route: route.fulfill(json=data))

    respond('chat/sessions', {'sessions': [{'id': 'chat-1', 'title': '会话线索测试'}]})
    respond('chat/sessions/chat-1', {'session': {'messages': [{
        'role': 'assistant', 'content': '[审批规则](支付/DEF-1001.md)',
        'meta': {'artifact': 'chat-output', 'artifactTitle': '本会话提案'},
    }]}})
    respond('proposals', [{'id': 'fix-1', 'title': '审批筛选', 'status': 'pending'}])
    respond('proposals/fix-1', {'id': 'fix-1', 'status': 'pending', 'defect': {'title': '审批筛选'}})
    respond('team/runs', [{'id': 'run-1', 'title': '审批回归', 'status': 'done'}])
    respond('team/runs/run-1', {'id': 'run-1', 'title': '审批回归', 'status': 'done', 'artifact': 'team-output'})
    respond('figma/fetch', {'file_name': 'Approval', 'node_count': 2, 'tree': 'Approval / Toolbar', 'nodes': [
        {'id': '1:2', 'name': 'Frame', 'bounds': {'x': 0, 'y': 0, 'width': 300, 'height': 240}},
        {'id': '1:3', 'name': 'Toolbar', 'bounds': {'x': 4, 'y': 4, 'width': 100, 'height': 32}},
    ]})
    respond('artifacts?type=selftest', [{'id': 'selftest-1', 'type': 'selftest'}])
    respond('artifacts/selftest-1', {'type': 'selftest', 'verdict_counts': {'pass': 1, 'fail': 1}, 'verdicts': [
        {'id': 'a', 'lane': 'req', 'title': '审批结果回显', 'status': 'pass'},
        {'id': 'b', 'lane': 'case', 'title': '审批部分失败', 'status': 'fail', 'reason': '状态未保留'},
    ]})
    respond('repo/file?*', {'path': 'src/approval.js', 'content': 'export const approval = true'})


def run(page, base):
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    install_fixtures(page)
    page.goto(base + '/')
    expect(page.get_by_role('button', name='工作台首页').first).to_be_visible()
    nav = page.get_by_role('navigation', name='工作台模块')

    def module(name):
        nav.get_by_role('button', name=MODULES[name], exact=True).click()
        pane = page.locator(f'#pane-{name}')
        expect(pane).to_be_visible()
        return pane

    def press(pane, name):
        pane.get_by_role('button', name=name, exact=True).click()

    pane = module('stats')
    press(pane, '近 7 天')
    press(pane, '按模型')
    expect(pane.get_by_text('所选区间没有调用记录。')).to_be_visible()

    pane = module('chat')
    pane.get_by_text('会话线索测试', exact=True).click()
    # 「线索与产出物」面板默认收起（useChatRails.artOpen 默认 false，存 localStorage）；
    # 要点右上角的开关才会显示里面的引用与提案按钮。
    pane.locator('#btn-chat-artifacts').click()
    expect(pane.get_by_role('button', name='审批规则')).to_be_visible()
    expect(pane.get_by_role('button', name='本会话提案')).to_be_visible()

    pane = module('defect')
    pane.get_by_role('button', name='审批筛选', exact=False).click()
    expect(pane.locator('#inspector-panel')).to_be_visible()
    press(pane, '修复差异')
    expect(pane.get_by_text('验证与决策')).to_be_visible()

    pane = module('team')
    pane.get_by_role('button', name='回放作业 审批回归').click()
    expect(pane.locator('#team-run-meta')).to_contain_text('run-1')
    press(pane, '交付物')
    expect(pane.get_by_role('button', name='审阅作业产出物')).to_be_visible()

    pane = module('req')
    press(pane, '查看或上传附件')
    expect(pane.locator('#btn-rq-att')).to_be_visible()
    press(pane, '验收')

    pane = module('reqdev')
    pane.locator('#req-figma-url').fill('https://example.test/design')
    press(pane, '拉取设计稿')
    press(pane, 'Toolbar')
    expect(pane.get_by_text('100 × 32')).to_be_visible()
    press(pane, '运行日志')
    expect(pane.get_by_text('已读取 2 个节点', exact=False)).to_be_visible()
    # 填了 Figma 链接后主按钮是「自动取稿并生成」（要先连上内嵌看稿会话，这里没有），
    # 用旁边的「仅生成代码」：直接拿已拉到的设计稿结构去做代码生成。
    press(pane, '仅生成代码')
    expect(pane.get_by_role('button', name='审阅产出物')).to_be_visible()

    pane = module('apidebug')
    pane.locator('#api-doc').fill('GET /approvals：获取审批列表')
    press(pane, '生成联调方案')
    expect(pane.get_by_role('button', name='审阅产出物')).to_be_visible()
    press(pane, '联调清单')
    expect(pane.get_by_text('确认鉴权头由网关注入')).to_be_visible()

    pane = module('codetest')
    pane.locator('#test-file').fill('src/approval.js')
    press(pane, '预览文件')
    expect(pane.locator('#test-preview')).to_contain_text('export const approval')
    press(pane, '生成测试代码')
    expect(pane.get_by_role('button', name='审阅产出物')).to_be_visible()
    press(pane, '覆盖清单')
    expect(pane.get_by_text('npm run test:unit', exact=True)).to_be_visible()
    press(pane, '源码与测试')
    pane.locator('#test-file').fill('src/review.js')
    expect(pane.get_by_text('路径已改动', exact=False)).to_be_visible()

    pane = module('selftest')
    pane.get_by_role('button', name='不通过 1', exact=True).click()
    expect(pane.locator('#st-verdicts tbody tr')).to_have_count(1)
    expect(pane.get_by_text('审批部分失败')).to_be_visible()

    pane = module('resources')
    expect(pane.locator('#res-panel')).to_be_visible()

    pane = module('extensions')
    press(pane, 'MCP')
    expect(pane.locator('#mcp-list')).to_be_visible()

    pane = module('config')
    pane.locator('#cfg-repo-branch').fill('approval-test')
    expect(pane.get_by_text('有待保存修改')).to_be_visible()
    press(pane, '验收闸门')
    expect(pane.locator('#cfg-gate-commands')).to_be_visible()
    press(pane, '代码仓库')
    expect(pane.locator('#cfg-repo-branch')).to_have_value('approval-test')

    pane = module('uiwalk')
    expect(pane.locator('#uiwalk-band')).to_be_visible()
    expect(pane.locator('#uiwalk-empty')).to_be_visible()

    pane = module('logs')
    expect(pane.locator('#logs-pane')).to_be_visible()
    expect(pane.locator('#lg-stream')).to_be_visible()

    page.set_viewport_size({'width': 390, 'height': 850})
    for key in MODULES:
        page.get_by_role('combobox', name='切换工作台模块').select_option(key)
        expect(page.locator(f'#pane-{key}')).to_be_visible()
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), key
    assert not errors, errors


if __name__ == '__main__':
    with serve() as server, sync_playwright() as playwright:
        source = server.root / 'repo/src/approval.js'
        source.parent.mkdir(parents=True)
        source.write_text('export const approval = true\n', encoding='utf-8')
        browser = launch_chromium(playwright)
        try:
            page = browser.new_page(viewport={'width': 1440, 'height': 960})
            page.set_default_timeout(7000)
            run(page, server.base)
        finally:
            browser.close()
    print('14 module workspaces passed desktop and narrow-screen smoke checks')
