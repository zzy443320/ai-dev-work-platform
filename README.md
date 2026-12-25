# ONES 前端研发助手

面向前端日常研发的一体化 AI 助手。核心安全契约：**AI 只产出「提案 / 产出物」，不直接修改目标仓库——只有人工点「采纳」才把改动写入工作区（不 commit、不 push），由你自己确认后提交。**

## 功能

| 模块 | 输入 | 产出 |
|---|---|---|
| 问答 | 一句提问 / 一段报错 | 带文件行号引用的回答；要改代码时附改动提案 |
| 缺陷修复 | ONES 工单 | agentic 修复循环（改 → 沙箱真跑 → 读报错 → 再改）+ 带验证轨迹的补丁提案 |
| 需求开发 | 需求原文或 md/txt/pdf 文档 + Figma 链接（可选）+ 自由文本注意事项 | 四阶段流水线：分诊（变更类型 / 要不要设计稿 / 影响面）→ 定位代码（仓库工具找真实文件与锚点）→ 生成改动（逐文件 find/replace，服务端预演通过才收下）→ 自检（需求覆盖度 + 残留问题）；技术栈由 AI 读仓库自动识别（不手选），填了 Figma 链接自动拉稿；产出可采纳补丁，需要设计稿时给设计说明并交接给「Figma 转代码」 |
| Figma 转代码 | Figma 设计稿 + 需求描述 | 组件代码 + 实现计划 + checklist |
| 接口联调 | 接口文档（Swagger/Markdown/curl） | 对接方案 + 请求封装 + mock 数据 |
| 代码测试 | 目标源文件 | 可运行的单元测试文件 |
| 自测 | ONES 工单（「测试情况」关联用例）/ 手贴用例 + 需求文档 + Figma 链接 + 本地环境地址 | 逐条判定表（通过 / 不通过 / 无法判断）：测试用例执行、需求验收点对照、设计稿字号字重颜色宽度比对；只读采证，不写仓库 |
| UI 走查 | 线上页面地址 + Figma 设计稿链接（+ 视口 / 走查项） | 「双生对位」走查表：左 Figma 渲染图 / 右线上截图，偏差钉在截图对应元素上；按文本锚点比字号·字重·颜色·宽度，hover 实测交互（Figma 有交互规格才判一致/偏差，静态稿写「无法判断」）；一致 / 偏差 / 无法判断逐条可忽略、转缺陷、导出 Markdown；只读采证，不调模型 |
| 长任务作业 | 重构 / 迁移等大任务 | 多子 Agent 协作产出（计划 + 逐项改动 + 测试 + 复核） |
| 资源汇总 | 需求文档链接、各环境地址 | 分组便签板：点条目在新页签打开（存本地 `resources.json`，不接 AI、不碰仓库） |
| 日志 | 无（自动采集） | 事件追踪：服务端异常 / AI 调用失败 / ONES・Figma 拉取失败 / 任务・自测・长任务・采纳失败、关键动作与前端报错均落到本机 `logs/events.jsonl`；报错优先概览 + 按级别/来源/时间/关键词筛选 + 同链路时间线 + 导出 JSONL / 清空轮转备份 |

## 亮点

- **人工审批兜底**：所有改动先出提案，审 diff 后点采纳才落盘；写盘前有硬拦截（分支一致、工作区干净、补丁与当前内容重新匹配），失败可整体回滚。
- **缺陷修复是闭环 agent，不是一次性问答**：模型自己查代码、交候选补丁、在**仓库外的临时沙箱**里真跑验收命令、读真实报错、再改下一版——直到跑绿或明确认输转人工。提案里附完整验证轨迹（每一轮的真实退出码与输出原文）。
- **SEARCH/REPLACE 补丁引擎**：模型输出逐字匹配原文的补丁块，杜绝"整文件覆写丢内容"。
- **四层验收闸门**：沙箱真跑（打在补丁上）→ 自定义命令 → package.json scripts → 语法兜底，未通过的提案默认置灰，强制采纳需显式确认风险。
- **长任务多 Agent 协作**：决策官 / 编码 / 测试 / 复核四个子 Agent 串行流水线，支持追问、纠偏、重规划、暂停、跳过、终止，全程 SSE 实时可见。
- **知识库沉淀**：一个缺陷一张卡，同类缺陷自动聚成「模式」，复发次数与可复用改法一目了然。
- **模型接入全配置化**：Anthropic / OpenAI / 中转站 / 本地 Ollama/vLLM，改配置就能接，不写死厂商、不用装 SDK。
- **用量统计**：每次真实调用自动记账，按天/任务类型/模型聚合，哪个工单最费 token 一眼可见。
- **界面操作**：Web UI 覆盖全部流程（审提案、看板、回放、配置），CLI 故意不提供绕过审阅的审批入口。

## 环境要求

- Python 3.10+
- 可选：Playwright Chromium（页面截图验证；不装也能跑，验证会标记 skipped）
- AI：任一 OpenAI/Anthropic 兼容端点（官方 API、中转站或本地推理均可），界面或配置文件里填地址与密钥
- ONES：接入真实工单需要 ONES 地址与令牌（没有也能先跑演示模式）

## 快速开始

```bash
# 1. 安装依赖
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt
.venv/Scripts/playwright install chromium   # 可选

# 2. 不接 ONES 先看效果：造一个 mock 目标仓库，跑一条演示工单
.venv/Scripts/python.exe tests/make_mock_repo.py
.venv/Scripts/python.exe run.py --demo --limit 1

# 3. 开 Web 界面审阅 diff → 采纳
.venv/Scripts/python.exe -m web.server      # → http://127.0.0.1:8765

# 4. 接自己的项目：复制配置模板，填仓库路径 / ONES / 模型 / 验收命令
cp config.yaml.example config.yaml
.venv/Scripts/python.exe run.py --config config.yaml --limit 3
```

- 没有 ONES 令牌：`--demo` 注入一条固定演示工单，走与真实工单相同的流水线。
- 没配模型密钥：走 mock 模式，界面会明确标出 `AI: mock`，只用于验证链路。
- 端口默认 8765，可用 `PORT` 环境变量覆盖。

**自测发现没修好？点「没修好，重修」。** 提案详情底部那个按钮不是一个备注框：选一个判据（现象完全没变 / 有变化但没修对 / 引出别的问题 / 环境无法自测）+ 写一句你实际看到的现象，后端按顺序做四件事——**撤销采纳**（否则新版补丁会叠在你已收进工作区的旧补丁上，SEARCH 基准就不是原始代码；撤销失败就整体中止，不留半套状态）→ 把反馈结构化记进提案（`rework.verdict/detail/at`）→ 拒绝旧提案 → 带着这条反馈重跑该工单。重跑时它作为**最高优先级判据**进 prompt：复现用例必须能把你说的那条现象跑红（做不到就写清卡在哪，不许交一份只让命令变绿的补丁了事），旧版被拒的改法会以「本工单上一次尝试」的身份出现在先例里，明令不许重演。返工记录也因此可统计：`rework` 字段就是返工率的数据源。

## 缺陷修复的「沙箱真跑」怎么用

修复循环的产物仍然是一份**等人工审批的提案**，区别在于提案里带的结论是可核对的证据，而不是模型的说法。每一轮都会把候选补丁落到系统临时目录里的一份仓库副本上（`git worktree` 或逐文件拷贝，含未提交改动），在那里真跑你在「验收闸门」里配的命令，把**真实输出**回灌给模型继续改；你的工作区在修复阶段一个字节都不会被写。

提案里的结论徽标按可信度分档，界面与 JSON 里都用同一个 `agent.conclusion`：

| 结论 | 含义 | 该怎么处理 |
|---|---|---|
| `verified` | 基线红的命令，打完补丁绿了，且没有新增失败项 | 证据最强，正常审 diff 即可 |
| `checks_pass` | 所有命令全绿，但基线本来就全绿 | 证明没改坏构建，**缺陷本身是否修好还要看页面** |
| `unverified` | 补丁能构建，但这个仓库没有任何可跑的验收命令 | 当"AI 的下一版尝试"看，必须人工跑一遍 |
| `symptom_persists` | 命令全绿，但在沙箱里把页面跑起来后**现象仍在** | 闸门直接判未通过（提案停在 `gate_failed`），要采纳必须勾选强制采纳 |
| `backend_issue` | 判为后端 / 接口 / 数据问题，且**有可核查证据** | 不产出前端补丁；证据与交接话术整理好，可一键回写工单评论 |
| `backend_issue_unverified` | 模型说是后端问题，但两次都拿不出可核查证据 | 不能当定论，需要人工先核实归因 |
| `adapted_pending_backend` | 前端兼容层已写好并跑绿，但根因在上游契约 | 可以采纳，同时记着"上游修好后这段该撤"（cleanup 里写着撤点） |
| `not_converged` / `budget_exhausted` | 同一错误连续 3 次或轮次/时间用尽 | 认输转人工，看轨迹里最后一次的真实报错 |
| `local_fix_verified` | 工作区里你未提交的改动经沙箱验证有效（复现红→绿 / 页面 gone），模型判定正确 | 无需采纳新补丁，正常提交你本地这份改动即可 |
| `local_fix_unverified` | 已审阅本地改动，但只有命令级证据（页面没跑成 / 没构造复现） | 人工在页面上确认一遍 |
| `local_fix_insufficient` | 本地改动被判定不充分/不正确，且模型没交出增量补丁 | 按审阅结论里的遗漏点改，或重跑让它出增量补丁 |

**先立判据，再动手修。** 光让 `lint` / `tsc` 从红变绿，证明的是「没改坏构建」，不是「这条缺陷修好了」。所以循环在改代码之前要先交一个**针对工单现象的复现用例**：它被写进沙箱、在**未修复**的代码上跑一次，**必须红**——现在就绿说明它测的根本不是这条缺陷，会被打回重写（默认允许重写 2 次，仍复现不出就放弃这一环节并在提案里如实写明）。判据成立之后，每一轮补丁的验证都会带上这个用例一起跑，它转绿 + 验收命令不新增失败，才是 `verified` 里最强的那一档。为防止「改温度计说退烧」，**补丁里出现复现用例的路径会被直接拒绝**。

跑器按这个顺序探测：配置里显式给的 `agent.repro.command` → `package.json` 里的测试脚本 → `node_modules/.bin` 里的 vitest/jest/mocha → 都没有就退化成**可执行断言脚本**（读被测源码做机械断言）。退化要认清：断言脚本绿了只说明「该改的地方改了」，不说明页面现象消失，所以 `verified` 会标清证据来源：

| `verified_via` | 靠什么验出来的 | 强度 |
|---|---|---|
| `repro-test` | 针对工单现象的单测从红转绿 | 最强，最接近「缺陷被修好了」 |
| `repro-assert` | 可执行断言脚本从红转绿 | 机械判据，仍需看页面 |
| `gate-command` | 只有 lint / tsc / build 从红转绿 | 只证明没改坏构建 |

**看到绿之后，还要看一眼页面。** 第一次拿到绿时，循环会在**打了补丁的沙箱**里起一次 dev server（自动挑空闲端口，不抢你自己开着的那个），按工单同一套复现操作再拍一张图，把修复前/修复后两张图一起交给模型判「现象消失了没有」，结论分 `gone / same / unclear`，外加 console 报错的前后差集。三条硬规矩：判读 `same` → 这次的绿**不算收敛**，降级成 `symptom_persists` 并把判读原文回喂给模型继续改，下一版想翻案必须重新复验（一条缺陷最多起 2 次服务）；服务起不来 / 页面白屏 / 缺后端接口 → 标 `unusable` 并写进提案说明，这是**证据缺席**不是通过，也不会覆盖上一版「现象仍在」的结论；剩余时间预算不够等端口就绪 → 直接跳过，不做半吊子检查。技术栈差异靠 `sandbox_server_command` 覆盖（monorepo 常用 `pnpm --filter demo-app dev --port {port}`）；`package.json` 里没有 `dev`/`start`/`serve` 或用的是探测不认识的 runner 时，复验自动跳过而不是瞎猜。

**不许拿容错代码代替查证。** 首批真实工单里实测到三种"把后端问题当缺陷修"的动作，现在都被代码拦下（不是提示词里的愿望）：

- **改请求契约要有旁证**：补丁新增/改写请求字段名、URL 形状或 `params.x =` 赋值时，那个名字必须在仓库里另有出处（DTO、typings、别处调用都算，但被本次改动覆盖的文件本身不算）。找不到就当轮未构建退回，并给两条出路：拿接口真相，或改判 `backend_issue`。
- **禁止"全都兼容一遍"**：一次新增 ≥3 个响应字段读取（把 `list`/`rows`/`items` 全列进候选）会被拒绝，除非本次会话里有一次成功的接口探测证实了这些字段，或给出了仓库内 `路径:行号` 引用 —— **引用会真去读那一行**，编的路径当场被戳穿。
- 用 `as any` / 交叉类型断言 / `@ts-ignore` 绕过 typings 不一致，会列进提案的「契约核查」给审批人看。
- 反过来，只补两个字段、普通 UI 配置、数组方法**都不拦**：误拦的代价是模型学会绕检查，比漏拦更贵。

**接口真相（只读探测）**：模型可用 `api_probe` 打一次真实接口，三道约束写死 —— 只允许 GET/HEAD；只允许被测应用域名（额外主机要显式填 `agent.api_probe_hosts`）；**只回字段名与类型，响应体不落盘、不进提案、不进知识卡片**。判契约不匹配需要的是 `data.list: array` 这种形状，不是列表里的真实数据。探不到就如实报"拿不到证据"，允许据此改判后端问题。

**后端交接**：归因结论会排成一条交接说明（缺陷号、接口、期望 vs 实际、证据引用、结构摘要、以及"上游修好后前端该撤什么"）。界面上点「回写到 ONES 工单评论」才发，需要显式确认，同一提案只发一次 —— 这是整条流水线唯一会写到目标仓库之外系统的动作。不想发就点"预览"复制走。

**先例：把已经攒下的档案接回回路。** 每修一条缺陷都会在 `proposals/` 留完整档案，但循环原先从不看它们——同一模块反复出缺陷，模型每次从零猜，人工否决过的改法还会重演。现在每次开工前会按「目录段 / 关键词 / 标题」挑出最多 3 条同类历史提案注入，**连被拒绝的以及本工单自己上一次的失败尝试一起给**，并带上当时的结局（人工采纳 / 拒绝 / 强制采纳 / 采纳后撤销）与备注。三条约束：无关的先例不会因为「它被采纳过」就越权进入（结局只能修饰相关度，不能替代相关度）；注入总量默认封顶 6000 字符，超了先砍补丁正文而不是整条先例；实际注入了哪几条会记在提案的修复轨迹里，可追溯。跑完的结论（`fix_conclusion` / `evidence_via` / `human_decision` 三个字段 + 一节枚举值）会沉淀进知识卡片——只写枚举值不写模型散文，因为卡片是脱敏导出的对象，往里搬自由文本等于给脱敏流程挖一个静默漏洗的坑。

**工作区里已经有你改好的代码？** 流水线不会把你的未提交改动当成基线（那会让模型以为仓库已经修好、只能认输）。定位后检测到工作区有未提交改动时，会把它们当作**待审补丁**：沙箱基线回退到 HEAD（未修复状态），`local_change_check` 把本地改动套进沙箱真跑验收命令 + 复现用例 + 页面复验，模型再给结构化审阅结论（是否解决现象、是否最小改动、遗漏点与代码引用）。结论分三档：`local_fix_verified`（验证成立，无需新补丁）、`local_fix_unverified`（只有命令级证据或页面没跑成，需人工确认）、`local_fix_insufficient`（判定不充分且没交出增量补丁）；判定 partial/wrong 时会被要求基于当前工作区原文给增量 SEARCH/REPLACE 补丁，走原有采纳流程。提案状态为「本地改动已审阅」（`local_fix`，没有待采纳 diff）。

复现用例**不进提案补丁**（补丁引擎不支持新建文件），它会自动挂成一份 `type=repro` 的**产出物**，在「缺陷修复 → 复现用例」面板里单独点采纳才会进仓库——想留作回归防护就采纳，不想留就不点，同一份内容重跑也不会堆出重复件。

**要让上面这些结论有意义，仓库里得有可执行的验收命令**。很多团队仓库（尤其是没配 `type-check` / `lint` / `test` 脚本的老多包仓）拿不到 `verified`，因为压根没有命令可跑。两种起步方式：

```yaml
# 有脚本就照实写
gate:
  commands:
    - name: typecheck
      cmd: npm run type-check
    - name: test
      cmd: npm run test:unit -- --run

# 没脚本但装了工具链，直接借 node_modules/.bin 里的现成检查器
gate:
  commands:
    - name: typecheck
      cmd: npx vue-tsc --noEmit
    - name: lint
      cmd: npx eslint . --ext .js,.jsx,.ts,.tsx,.vue
```

没配命令时，循环会去 `node_modules/.bin` 里看有哪些检查器可用，并把建议原样写进提案说明——照抄一行就能让「验证通过」这件事真正成立。

**仓库的基线本来就是红的怎么办？** 很常见：`tsconfig` 的 `"types"` 里指了没装的包（`@types/jest`）、仓库自带一堆 lint 错。这类命令打什么补丁都不会变绿，所以 `verified` 的判据不是「所有命令全绿」，而是 **没有新增失败项 + 这条缺陷自己的复现判据从红转绿**（`verified_via` 会如实标成 `repro-*`，那些历史红项列在 `baseline_still_red` 里，不与回归混为一谈）。没有复现判据时保守处理：宁可只给 `checks_pass` 以下的结论。当然，把基线修绿更划算——一条 `yarn add -D @types/jest` 就能让 type-check 从"永久红"变成真正的回归防线。

预算与开关都在配置 `agent:` 段（界面「配置 → Agentic 修复」同字段）：`max_rounds: 8`（一次"交补丁 + 拿验证"算一轮）、`deadline_seconds: 360`、`max_stall: 3`（同一验证结果连续出现即认输，不再烧 token）、`sandbox: auto|worktree|copy`、`sandbox_dir`（临时副本放哪）、`link_node_modules`（把源仓依赖目录链进沙箱，关掉会有一大片"找不到模块"的假失败）、`page_read`（让模型看修复前截图与 console 报错）、`repro: auto|on|off` 与 `repro_command`（自定义复现命令，`{file}` 是用例路径，monorepo 常用 `npx vitest run --root packages/xxx {file}`）、`repro_max_rewrite: 2`（复现失败允许重写几次）、`sandbox_server: auto|on|off` 与 `sandbox_server_command` / `sandbox_server_cwd` / `sandbox_server_ready_timeout` / `sandbox_server_max_checks`（页面复验那一路）、`precedents: 3` 与 `precedents_chars: 6000`（同类历史缺陷先例注入）、`api_probe: auto|on|off` 与 `api_probe_hosts` / `api_probe_timeout`（只读接口探测，判后端归因要有真相）。开复现时轮次预算会自动 +2，因为写用例与修代码抢的是同一份轮次。

沙箱里的命令执行受白名单约束：只放行 npm/npx/node/tsc/eslint/vitest/pytest/git diff 这类**读取与检查**动作；删除类、外发类（curl/ssh）、发布类（npm publish）、改 git 状态类（push/reset/clean）以及解释器内联代码（`python -c` / `node -e`）一律拒绝，并把拒绝原因回给模型。命令超时会被杀整棵进程树（避免 dev server 类常驻进程挂住流水线）。

## 测试

`tests/` 下的用例是**脚本式**的（`check()` 打印结果 + `sys.exit(1)`），本身不是 pytest 用例。
pytest 只当收编器：`tests/suite_pytest.py` 用子进程跑筛过的安全子集并按退出码判定，
收集范围由 `pyproject.toml` 的 `python_files` 收窄到一个文件（不这么做的话，默认收集会把
`test_*.py` 在导入阶段全部跑完并抛 SystemExit）。

```bash
.venv/Scripts/python.exe -m pip install -r requirements-dev.txt
.venv/Scripts/python.exe -m pytest                 # 安全子集，约 1 分钟，纯离线
.venv/Scripts/python.exe -m pytest -k origin       # 只跑同源闸门
```

推送前扫一遍载荷（本仓库有公开远端，而它日常处理内网工单与私有仓库路径）：

```bash
.venv/Scripts/python.exe tools/prepush_scan.py            # 扫 origin/main..HEAD 的新增行
.venv/Scripts/python.exe tools/prepush_scan.py --worktree # 扫未提交改动
```

命中即非零退出（可直接挂 pre-push 钩子）。查的是密钥、`C:Users<真实用户名>`、含中文的绝对路径、内网 IP、32 位 hex 指纹与真实工单号形状。**这是提示不是判决**：合成串（`EXAMPLEid0000001`）也会命中形状，要看着去重清单人工确认。脱敏导出管的是知识卡片，而提交说明、CHANGELOG、代码注释里的散文没有那道流程 —— 所以要有这个机械的最后一道。

想手工跑单个用例也完全可以（不依赖 pytest）：

```bash
.venv/Scripts/python.exe tests/test_safety.py      # 采纳/撤销/闸门/漂移 六场景
.venv/Scripts/python.exe tests/check_origin_guard.py  # 本机同源闸门
.venv/Scripts/python.exe tests/check_write_guard.py   # 写盘护栏
.venv/Scripts/python.exe tests/check_kb_export.py     # 知识库脱敏与泄密自检
.venv/Scripts/python.exe tests/check_vue_all.py       # 界面总入口（见下方前置条件）
```

### 失败收敛层（跑新工单前先跑这一组）

跑新工单总会撞上"这种或那种问题"，但把落盘的提案归一遍会发现**失败只有几类**。这一层就是
把"每次人肉排查"换成机制：跑一遍跑道，红一条就是"这一类问题会再犯"。

```bash
.venv/Scripts/python.exe -m pytest -k convergence   # 或者直接跑下面几条
.venv/Scripts/python.exe tests/ticket_battery.py     # 合成工单跑道：一条假工单一类失败
.venv/Scripts/python.exe tests/check_postmortem.py   # 归类判据（只有新类才该打扰人）
.venv/Scripts/python.exe tests/check_gate_baseline.py  # 基线本来就红的检查不许拦人
.venv/Scripts/python.exe tests/check_path_suggest.py   # 路径不存在时必须给出真实候选
.venv/Scripts/python.exe tests/check_route_tokens.py   # 路由里的单词段是目录钥匙；全仓 grep 要批量+排 vendor
.venv/Scripts/python.exe tests/check_side_stale.py     # 端侧（移动端/桌面端）抉择；过时路径必须自愈
.venv/Scripts/python.exe tests/check_route_entry.py    # 复现/验收路由不许丢掉「入口段」
.venv/Scripts/python.exe tests/check_locate_regression3.py  # 二次定位的「文件提示」不许被名额截掉
```

**为什么「全仓 grep」那一条值得单列**：目标仓**单次**全树 `git grep` 就要 8~13s
（8797 个文件 / 100MB，D 盘裸读只有 3.4MB/s —— 开销在**逐文件 open/read**，不在文件大小）。
逐词搜 20 次就是两三分钟，而且 `schedule` 这种关键高频词会直接撞上超时被**静默**当成
「没命中」—— 真凶所在目录一分都拿不到，读取窗口里自然没有真凶。
现在统一走 `analyzer._grep_hits()`：一次 grep 带多个 `-e`（并顺手用 `:(exclude,glob)`
排掉 `public/`、`node_modules`、`dist`、`*.min.js`、monaco 等产物目录，只为结果里不要再出现
产物噪音），实测 ≈160s → ≈7s 且一个词都不丢；真被丢掉的词也会写进提示词明说「这些词并没有
真正搜过」，不再蒙混。
⚠ **别把「排除 vendor」当成提速手段**（本仓库 2026-10-16 曾这么写过，是错的）：同日交替 A/B
实测，排掉 21MB 的 `packages/admin/public/` 后耗时**没有任何可测变化**（10760ms vs 10725ms），
因为 monaco 只有两个文件；`packages/admin` 整个包单跑只要 1.1s。提速 100% 来自「N 次扫描 →
1 次」，与排除无关。
**新增任何全仓 grep 都必须走这个入口。**

**「模型点名的文件」比任何打分都准 —— 所以它一条都不许被名额截掉**（2026-10-16 工单 215890）：
定位阶段的模型按「宁缺勿猜」护栏拒出补丁时，会在说明里直接点名要去哪个文件。这条提示走
**强制开窗**（不参与得分排序，排到窗口外也照样进），是整条定位链里精度最高的一档信号。
但 `_model_hints` 原先把「去扩展名的路径」（正则 1，如 `…/composer/mobile/index`）整体串在
「带扩展名的完整路径」（正则 2，如 `…/composer/mobile/index.vue`）**之前**，末尾又是 `[:8]`
截断 —— 只要不带扩展名的候选攒够 8 条，带扩展名的完整路径就**一条都留不下**。实测后果：
模型写全了 `cloudpivot-ai/chat/chat-kit/components/composer/mobile/index.vue`（真实落点
`packages/…/composer/mobile/index.vue`，718 行），抽出来却是「点名文件 -」，窗口里只剩一堆
`lui/**/schedule/*.vue`；修复 agent 只能靠 grep 重新找，读到 280 行时轮次耗尽，认输转人工
（记录 `proposals/L4Zo7p9zlZYhlDQY-*155758.json`）。现在**文件提示排最前**，同路径的
「去扩展名孪生」让位给别的目录线索。
⚠ 而且**只把提示抽出来还不够**：二次定位算出的新窗口原来只在「重试拿到了补丁」时才提交，
重试没补丁就整批丢弃 —— 可「模型说『我得先看到那个文件』」正是触发重试的理由，这一路才是常态。
于是记录自相矛盾（说明里点名 composer，窗口里全是 schedule）。现在**窗口作为「信息」无条件采纳**
（补丁才是「产出」）：同一份落盘回答离线重跑整条链路，真凶文件
`packages/cloudpivot-ai/chat/chat-kit/components/composer/mobile/index.vue` 与其三个兄弟
（`composer.mixin.ts` / `composer/index.vue` / `composer-mobile-toolbar.vue`）都进了
`read_files`（修复 agent 的上下文），而改前 6 个窗口全是 `schedule/*`。
用例 `tests/check_locate_regression3.py [4][6]`（已并入 convergence；[6] 用真仓库 + 桩模型跑
完整 `analyze()`，只断言提示抽取是不够的——死因在后半段）。
**而且「拿到那个文件」还不够**：模型摸到真凶后常常发现「改法取决于它的隔壁」——第 4 趟重放的
结论就是「三处全是转发逻辑，缺陷取决于三份未被提供的文件」。所以现在还会把它**同目录 + 上一级
目录**的相关文件一起开进窗口（`_sibling_dirs` + 既有的关键词命中排序，只吃剩余预算），
点名文件的开窗上限也从 2 提到 3（模型常一次点三份）。离线复算：`read_files` = 真凶 +
`composer.mixin.ts` + `composer/index.vue` + `composer-mobile-toolbar.vue` + 原 6 个
`schedule/*`，正是它要的那三份。

看落盘提案到底卡在哪一类、下一步该做什么：

```bash
.venv/Scripts/python.exe run.py --postmortem              # 汇总：直方图 + 新类 + 需投入的类
.venv/Scripts/python.exe run.py --postmortem <提案ID>      # 单条：证据 + 下一步
```

**`pytest` 子集不含界面用例**：`check_vue_*.py` / `test_browser_*.py` 需要 Playwright 与
真实浏览器，整套 5–10 分钟，所以没并进去。跑它们的前置条件是三条：
`playwright install chromium`、先 `npm run build`（否则 `GET /` 返回 503）、
以及 `test_browser_*.py` 还需要服务已起在 8765 并准备好 mock 仓库。
这些用例自包含：纯离线的什么都不用准备，界面类自带临时实例与脱敏夹具。
会真写目标仓库的浏览器用例，第一行先过 `tests/server_guard.py` 的 `require_repo()`
（比对 `/api/health` 报的仓库，不符就在任何写操作之前中止）；
`tests/repo_guard.py` 是另一件事，只服务 `check_locate_regression*.py` 的私有仓依赖跳过。

## 前端（Vite + Vue 3）

界面已从「无构建步骤的原生 JS」**整体迁到 Vite + Vue 3**。旧的 `index.html` / `app.js` /
迁移期的 `/v2` 别名都已删除，`GET /` 直接返回 Vue 产物 —— **只有一份实现**。

```bash
cd frontend
npm install
npm run build        # = clean + vite build；产物落到 web/static/{v2.html,vue/}
npm run dev          # 开发模式（接口自动转发到 127.0.0.1:8765）
```

- 入口文件名仍是 `v2.html`（历史名，避免动后端与既有用例的选择器）；`GET /` 由后端直接返回它。
- **构建必须走 `npm run build`**（先 `clean` 再 build）。产物是带 hash 的文件名，
  直接 `vite build` 会在 `web/static/vue/` 里堆下旧 hash，`check_vue_migration.py` 会因此报错。
- 构建产物**不入库**（见 .gitignore）；只 clone 后端会拿到 503 提示「前端尚未构建」，
  跑一次 `npm run build` 即可。
- Vue 版直接复用 `web/static/style.css`（手写、共享、`clean` 脚本刻意不碰它）。
- 自检：`tests/check_vue_all.py` 是总入口 —— 拉起临时实例后跑完 Vue 系列用例 +
  仍对唯一实现成立的既有界面用例，确认零回归。

### 迁移已完成的约定（供后续维护参考）

1. 视图组件在 `frontend/src/views/<X>Pane.vue`，挂到 `App.vue` 的 `#pane-<x>`。
2. **class / id 一律沿用旧版**（`#usage-cards`、`.panel-head` 等）—— style.css 与既有 Playwright 用例才能直接命中。
3. 跨页签复用的能力在 composable：折叠状态 `useFold`（localStorage 键 `panel-fold-state`）、
   提示条 `useToast` —— 与旧版**同键同格式**。
4. 格式化函数统一放 `frontend/src/utils/format.js`。
5. 图表继续手绘 SVG（内网离线可用），不引图表库。
6. 会写目标仓库的浏览器用例，第一行先过 `tests/server_guard.py` 的 `require_repo()`
   闸门，跳过路径零副作用（见上文「测试」）。

## 知识库的备份与分享

`knowledge_base/` 是这条流水线唯一会随时间增值的资产，但它含真实工单数据、**不入库**
（见 .gitignore）——误删或换机器就归零。三条命令兜底：

```bash
.venv/Scripts/python.exe run.py --backup-kb    # 整份打成带时间戳的 zip 放 kb_backups/（也不入库）
.venv/Scripts/python.exe run.py --export-kb    # 脱敏导出到 knowledge_base_masked/（可提交）
.venv/Scripts/python.exe run.py --audit-kb     # 比对原件确认副本零残留（有残留退出码 1）
```

脱敏按规则洗内网链接与裸域名、工单记录号、绝对路径、账号凭据、邮箱与迭代号；两类词表放在
`knowledge_base/` 下（都不入库）：`mask_terms.txt` 点名要额外挡的内部标识，`keep_terms.txt`
捞回被形状规则误伤的代码线索。**导出后一定要跑 `--audit-kb`**：规则是启发式的，
「≥12 位大小写+数字混合」这种形状分不开工单号与 `getUserItems2`，所以默认保守多洗、
由白名单回捞，漏没漏只能靠比对原件知道。

## 已知限制

- 单进程串行，同一时刻只有一个写仓库类作业在跑（问答只读仓库，可并行）。
- 流式响应大多不回 token 用量，统计里标「估算」的数字是字符折算，仅供量级参考。
- 长任务的介入指令在安全边界（每次模型调用前 / 每个工作项结束）生效，不是实时抢占。
- 补丁引擎不支持新建文件（SEARCH 必须命中已存在的文件）；需要新增文件时循环会把内容和路径写进说明里交给人工，不会硬造。
- 沙箱只跑一次性命令，不起 dev server——所以「页面是否真的修好」仍然只能在**采纳之后**由修复后截图与人工确认，`verified` 说的是命令级证据。
- 沙箱副本按跟踪文件 + 工作区改动构建，被 `.gitignore` 排除的产物（如已构建的 `dist/`）不在其中；依赖靠链接 `node_modules`，链接失败的机器（Windows 未开开发者模式且 junction 失败）会看到"缺依赖"型假失败，提案说明里会点出来。
- 沙箱里的 dev server 只解决「页面能不能渲染」，不解决「后端数据从哪来」：内网应用普遍要登录与接口，起得来但拿不到数据时页面复验会标 `unusable` 而不是 `gone`。这类缺陷的最终确认仍然只能在你们联调环境里做，采纳后的「修复后截图」那一路（打真实工作区 + 配置好的 base_url）才是它的对照位置。
- 先例检索走的是文本相关度（目录段 / 关键词 / 标题），不是语义检索：改过名、挪过目录的同类缺陷可能挑不中；注入条数与字符数都有硬上限，宁少不淹没当前代码的上下文。
- **修复循环的瓶颈是「轮次」**：**每一次模型回复都算一轮**（查代码也算），所以一次模型调用慢（20~240s）就意味着几轮就吃满墙钟预算。因此提示词明确要求「一轮给 1~3 个动作」「确定是案发现场的文件一次读到尾」，并在倒数第二轮预告「下一轮不能再调工具」。若提案归类成 `rounds_starved`（顶格用尽、只查代码、0 次补丁尝试），把配置 → 修复策略 → **轮次预算**调大即可，不用改代码。
