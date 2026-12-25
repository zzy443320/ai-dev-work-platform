"""验证缺陷修复页（ui-v19 方案 A「指挥中枢」）的版式与折叠功能：

1. 顺序：pane-defect 里面板的 **DOM 顺序** 为 待审批提案 → 分类统计 → 知识库；
2. 版式（1440 视口、容器 1193px ≥ 1080）：任务带横在最上（通栏）→ 三栏
   「待审批提案队列 | 实况（提案详情 + AGENT 直播 + 复现用例）| 今日裁决 + 分类统计」
   → 通栏知识库；队列与实况列同行并排、中间留正间隙；
3. 任务带内容不溢出；运行 / 试运行按钮在任务带里；
4. 运行参数收进右侧抽屉（#defect-params-drawer）：默认收起，点「运行参数」滑出，
   Esc / 点「完成」收起；抽屉里就是那四条参数（#opt-mine / #opt-limit / …）；
5. 折叠：点击 fold-btn 后面板 body 隐藏（collapsed class），再点恢复；
6. 记忆：折叠状态写入 localStorage，页面刷新后保持。

⚠️ 顺序为什么量 DOM 而不是量 getBoundingClientRect().top：
   三栏版式下「待审批提案」在左列、统计在右列、知识库在下面，视觉 top 本来
   就不是递增的 —— 用 top 断言等于把版式钉死成单列，每次动版式都要来改这里。
   用例锁的是「面板没被搬乱」，那正是 DOM 顺序。

用法：python tests/check_panel_fold.py（需 web 服务已在 8765 运行）
"""
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from playwright.sync_api import sync_playwright  # noqa: E402

# 面板 DOM 源顺序（折叠记忆、无障碍树都依赖它）：提案 → 统计 → 知识库。
ORDER = ["proposal-panel", "stats-panel", "kb-panel"]


def panel_dom_order(page):
    """面板在文档里的先后顺序（从前往后）。"""
    return page.evaluate("""ids => {
      const els = ids.map(id => document.getElementById(id));
      if (els.some(e => !e)) return null;
      els.sort((a, b) => (a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING) ? -1 : 1);
      return els.map(e => e.id);
    }""", ORDER)


def cockpit_cols(page):
    """三栏生效的判据：任务带通栏在最上；队列在左、实况列（AGENT 直播）在右、同行并排。"""
    return page.evaluate("""() => {
      const r = sel => { const e = document.querySelector(sel); return e ? e.getBoundingClientRect() : null; };
      const hero = r('#defect-hero'), tower = r('#proposal-panel'), live = r('.dh-console'),
            side = r('#today-verdict');
      if (!hero || !tower || !live || !side) return null;
      return {
        bandAbove: Math.round(tower.top - hero.bottom),
        bandSpan: Math.round(hero.right - side.right),          // 任务带右边对齐到最右列
        hero: hero.left, tower: tower.left, live: live.left,
        gap: live.left - tower.right,
        three: tower.left + 4 < live.left && live.left - tower.right >= 12,
      };
    }""")


def main() -> int:
    failures = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        # `?view=classic` 是本轮图谱工作台带来的显式分层入口：默认视图已是
        # 图谱（/ 打开是图谱），而本文件断言的是经典层的面板布局。
        page.goto("http://127.0.0.1:8765/?view=classic", wait_until="networkidle")
        page.evaluate("() => localStorage.removeItem('panel-fold-state')")
        page.reload(wait_until="networkidle")
        # 页面默认落在第一个页签（统计面板），本用例断言的是缺陷修复页，显式切换。
        page.evaluate("() => switchTab('defect')")
        page.wait_for_timeout(400)

        # 1) DOM 顺序
        order = panel_dom_order(page)
        if order is None:
            failures.append(f"面板缺失: {ORDER}")
        elif order != ORDER:
            failures.append(f"DOM 顺序错误 {order}（期望 {ORDER}）")
        else:
            print(f"[order] {order}")

        # 2) 1440 视口三栏版式必须生效（阈值：容器 ≥1080；1440 视口下 .col-main 只有 1193）
        cols = cockpit_cols(page)
        if not cols:
            failures.append("三栏判据取不到面板位置")
        elif not (cols["three"] and cols["bandAbove"] >= 6 and abs(cols["bandSpan"]) <= 2):
            failures.append(
                "1440 视口下缺陷页没出「任务带 + 三栏」版式"
                f"（塔台 {cols['tower']:.0f} / 实况 {cols['live']:.0f} / 间隙 {cols['gap']:.0f}"
                f" / 带与三栏间距 {cols['bandAbove']} / 任务带右缘差 {cols['bandSpan']}）")
        else:
            print(f"[cockpit] 任务带 + 三栏生效 tower={cols['tower']:.0f} "
                  f"live={cols['live']:.0f} gap={cols['gap']:.0f}")

        # 2b) 任务带内容不许溢出面板（阶段轨 / 动作按钮 / chips 都必须在 hero 边界内）
        fit = page.evaluate("""() => {
          const hero = document.getElementById('defect-hero').getBoundingClientRect();
          const box = sel => { const e = document.querySelector(sel); return e ? e.getBoundingClientRect() : null; };
          const over = (r) => r && (r.right > hero.right + 1 || r.left < hero.left - 1 || r.bottom > hero.bottom + 1);
          const stage = box('.dh-band-stage'), ops = box('.dh-ops'), flow = box('#stage-flow');
          return { heroLeft: hero.left, heroRight: hero.right,
                   stageRight: stage && stage.right, opsRight: ops && ops.right,
                   bad: [over(stage) && 'stage', over(ops) && 'ops', over(flow) && 'flow'].filter(Boolean) };
        }""")
        if fit["bad"]:
            failures.append(f"任务带内容溢出面板边界: {fit}")
        else:
            print(f"[hero-fit] 无溢出 hero={fit['heroLeft']:.0f}~{fit['heroRight']:.0f}")

        # 2c) 运行 / 试运行在任务带上（点一下不用滚）；参数收进抽屉，抽屉默认收起、
        #     点「运行参数」滑出、Esc 与「完成」都能收；抽屉里是那四条参数
        band = page.evaluate("""() => {
          const hero = document.getElementById('defect-hero');
          const run = document.getElementById('btn-run'), probe = document.getElementById('btn-probe');
          const pbtn = document.getElementById('btn-defect-params');
          const dr = document.getElementById('defect-params-drawer');
          return {
            heroHasOps: !!(run && probe && pbtn && hero && hero.contains(run) && hero.contains(probe) && hero.contains(pbtn)),
            drawer: !!dr,
            drawerOpen: !!(dr && dr.classList.contains('on')),
            optsInDrawer: !!(dr && dr.querySelector('#opt-mine') && dr.querySelector('#opt-limit')
                             && dr.querySelector('#opt-skip-verify') && dr.querySelector('#opt-defect')),
          };
        }""")
        if not (band["heroHasOps"] and band["drawer"] and band["optsInDrawer"] and not band["drawerOpen"]):
            failures.append(f"任务带 / 参数抽屉结构不对: {band}")
        else:
            print("[band] 运行/试运行/运行参数在任务带里；参数默认收起在抽屉（四条参数齐全）")
            page.click("#btn-defect-params")
            page.wait_for_timeout(350)
            opened = page.evaluate("() => document.getElementById('defect-params-drawer').classList.contains('on')")
            page.keyboard.press("Escape")
            page.wait_for_timeout(350)
            closed_esc = page.evaluate("() => !document.getElementById('defect-params-drawer').classList.contains('on')")
            page.click("#btn-defect-params")
            page.wait_for_timeout(350)
            page.click("#defect-params-drawer .df-dr-done")
            page.wait_for_timeout(350)
            closed_done = page.evaluate("() => !document.getElementById('defect-params-drawer').classList.contains('on')")
            if not (opened and closed_esc and closed_done):
                failures.append(f"参数抽屉开合异常 opened={opened} esc={closed_esc} done={closed_done}")
            else:
                print("[drawer] 点开滑出 / Esc 收起 / 点完成收起 全通")

        # 3) 折叠交互（以待审批提案为例）
        h_before = page.eval_on_selector(
            "#proposal-panel", "el => el.offsetHeight")
        page.click("#proposal-panel .fold-btn")
        page.wait_for_timeout(150)
        collapsed = page.eval_on_selector(
            "#proposal-panel", "el => el.classList.contains('collapsed')")
        h_after = page.eval_on_selector(
            "#proposal-panel", "el => el.offsetHeight")
        if not collapsed or h_after >= h_before:
            failures.append(f"折叠未生效: collapsed={collapsed} h {h_before}->{h_after}")
        else:
            print(f"[fold] 待审批提案折叠成功 {h_before}->{h_after}px")

        saved = page.evaluate("() => localStorage.getItem('panel-fold-state')")
        if not saved or '"proposal-panel":true' not in saved.replace(" ", ""):
            failures.append(f"折叠状态未写入 localStorage: {saved}")

        # 4) 刷新后记忆保持
        page.reload(wait_until="networkidle")
        page.evaluate("() => switchTab('defect')")   # 刷新会回到默认页签，需切回来
        page.wait_for_timeout(300)
        still = page.eval_on_selector(
            "#proposal-panel", "el => el.classList.contains('collapsed')")
        if not still:
            failures.append("刷新后折叠状态丢失")
        else:
            print("[fold] 刷新后折叠状态保持")

        # 再点一次展开，并清掉测试写入的状态
        page.click("#proposal-panel .fold-btn")
        page.evaluate("() => localStorage.removeItem('panel-fold-state')")
        expanded = page.eval_on_selector(
            "#proposal-panel", "el => !el.classList.contains('collapsed')")
        if not expanded:
            failures.append("二次点击未展开")
        if errors:
            failures.append(f"页面有 pageerror: {errors[:2]}")
        browser.close()

    if failures:
        for f in failures:
            print(f"FAIL: {f}")
        return 1
    print("PASS: 面板顺序 + 指挥中枢三栏 + 参数抽屉 + 折叠 + 状态记忆全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())