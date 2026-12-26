# 更新日志

> 记录每次更新**改了什么、怎么改的、什么时候改的、影响是什么**。
> 界面右上角的「更新」入口读的就是这个文件，改完保存、刷新页面即可看到。

<!--
写一条新日志的格式（按时间顺序 **追加到文件末尾**）：

    ## 2026-09-24 10:30 · 新增 · 一句话说清这次改了什么
    - 内容：用户视角能感知到的变化
    - 做法：具体怎么实现的，踩过什么坑
    - 文件：web/server.py、web/static/app.js
    - 影响：需重启后端 / 刷新页面即生效 …

头部三段用 `·` 分隔：日期（必填）、时间（可省）、标签（取自 新增/改进/修复/优化/性能/重构/文档/安全）。
正文四段键名固定，中英文冒号都认；一段写不下就换行缩进两格继续写。
分点写法：带圈序号（如"① 前端渲染…；② 说明条…"）界面会自动各占一行，连着写没关系；
但正文里不要出现「①-⑳」这类字面序号区间或单独的序号举例（会被误拆成碎行），用「带圈序号」等文字表述代替。
若要写示例，请放进代码围栏或 HTML 注释（像这段一样），不会被解析成日志条目。
-->

## 2026-09-20 18:00 · 新增 · 流水线 MVP 落地

- 内容：缺陷修复五阶段闭环首次跑通——拉取 ONES 工单 → AI 定位嫌疑文件 → 生成 SEARCH/REPLACE 提案 → 闸门校验 → 知识库沉淀。
- 做法：按阶段拆成独立模块（`scripts/`），AI 集成做成可插拔：有 Key 走真实模型，没 Key 走内置关键词 mock，便于离线开发。修复阶段只做本地提交、绝不 push；dry-run 模式跳过全部写入。
- 文件：run.py、scripts/analyzer.py、scripts/fixer.py、scripts/pipeline.py、scripts/kb.py
- 影响：首次落地，仓库路径参数化，不写死任何目标仓库。

## 2026-09-21 10:20 · 修复 · 启动脚本双击一闪而过

- 内容：双击 bat 启动脚本窗口闪退，服务起不来。
- 做法：bat 里写了中文注释并带 `chcp 65001`，在 GBK 代码页下解析失败。改为纯 ASCII 内容、去掉 chcp，重命名为 `start_web.bat`；桌面启动器改为自包含脚本（自己 cd 到项目目录并用 venv 解释器启动）。
- 文件：start_web.bat
- 影响：约定——Windows bat 内容必须纯 ASCII，中文注释会导致解析失败。

## 2026-09-21 11:40 · 改进 · 大模型配置抽成独立弹窗

- 内容：侧边栏不再塞整块模型配置，只留一张摘要卡（模式 / 协议 / 模型 / 地址 / Key 状态），点开才是完整配置。
- 做法：新增独立弹窗与摘要渲染函数，摘要数据复用已缓存的服务健康信息；弹窗底部提供「测试连接 / 只校验配置 / 保存配置」三个动作。
- 文件：web/static/index.html、web/static/app.js、web/static/style.css
- 影响：纯前端，刷新页面即生效。

## 2026-09-21 13:05 · 修复 · 下拉框选项在暗色主题下几乎不可读

- 内容：暗色主题下原生下拉框展开后是白底 + 浅色文字，选项看不清。
- 做法：先试 `color-scheme` 与给 `option` 设背景变量，但浏览器对 `option` 样式支持有限，弹层始终无法与主题统一。最终改为自绘下拉组件：隐藏原生控件，插入触发器按钮 + 全局共享面板（固定定位挂在 body，避免被弹窗滚动容器裁剪），选值后回写原生控件并派发 change 事件以兼容既有逻辑。点击选项、点外部、Esc、缩放、滚动均可关闭。
- 文件：web/static/app.js、web/static/style.css
- 影响：页面全部原生下拉框外观统一由自绘组件接管。

## 2026-09-21 14:10 · 修复 · 拉取列表后模型名选不出来

- 内容：点「拉取列表」拿到可用模型后，输入框里选不中。
- 做法：原生 datalist 在各浏览器表现不一致，直接废弃，改为自绘建议面板（复用下拉组件样式）：拉取成功、输入框聚焦、继续输入时弹出，按关键字过滤，点击填入。
- 文件：web/static/app.js
- 影响：同时修掉「测试结果框关不掉」的问题（标题栏补关闭按钮）。

## 2026-09-21 15:00 · 改进 · 采纳语义改为「只写工作区、不再提交」

- 内容：采纳提案不再产生本地提交，改为直接写工作区文件；撤销按备份恢复。
- 做法：去掉采纳流程里的 `git add/commit`，改为返回各文件原始内容作为备份；撤销时先校验文件当前内容与当初写入的一致，被人工改过则拒绝覆盖并提示；脏工作区不再阻断采纳，只做标记；前端所有「本地 commit」表述同步清理。
- 文件：scripts/fixer.py、scripts/pipeline.py、web/static/app.js
- 影响：安全契约变更——工具永不提交，只写工作区。此前以提交方式采纳的旧提案，撤销需手工 `git revert`。

## 2026-09-21 15:40 · 新增 · 「试运行」能力

- 内容：不必卡在审批环节，也能单独试跑「拉取工单 + AI 定位」，先看这套工单能不能被定位到。
- 做法：新增只读探针——只拉取与分析，不建提案、不跑闸门、不写任何文件；工单拉取失败直接报错，不静默回退到 mock（否则会让人误以为真实链路通了）。接口复用运行锁防并发。
- 文件：scripts/pipeline.py、web/server.py、web/static/app.js
- 影响：排查「到底是拉取坏了还是定位坏了」有了独立入口。

## 2026-09-21 16:20 · 新增 · 「只看我负责的」过滤

- 内容：默认只拉负责人是自己的工单，不再被整个团队的工单淹没。
- 做法：服务端按当前用户过滤 + 客户端兜底；当前用户身份从登录接口或用户信息接口获取；若返回数据里根本没有负责人字段，明确报错而不是静默放开成全部。前端运行面板加开关，默认勾选。
- 文件：scripts/ones_fetcher.py、web/server.py、web/static/index.html
- 影响：运行面板新增一个开关。

## 2026-09-21 17:30 · 修复 · ONES 工单拉取接口全废，改用新通道

- 内容：原方案用的两个工单接口一个返回格式错误、一个 404，工单一律拉不到。
- 做法：逐条实测排掉所有 REST 路径后，改用团队任务查询通道。该通道服务端不支持过滤参数，一次返回整个团队数万条（约 6–15 秒 / 15–30MB），因此改为全部客户端过滤：项目 → 负责人 → 工单编号 → 天数 → 排序 → 限流。详情不再单独请求，而是从列表结果里按 编号 / UUID / 团队-编号 匹配。
- 文件：scripts/ones_fetcher.py
- 影响：拉取耗时与流量显著上升，但这是当时唯一可用的通道；超时阈值相应放宽。

## 2026-09-21 17:50 · 新增 · 升级为「ONES 前端研发助手」并新增三大任务模块

- 内容：从「缺陷自动修复」升级为研发助手，新增三个页签：需求开发（Figma 转代码）、接口联调、代码测试。
- 做法：新增 Figma 拉取模块（只读 + 结构树简化）、三个任务的 AI 编排模块（结构化契约 + mock 兜底）、产出物存储与写回模块（写工作区带备份、可撤销、不提交）。服务端新增仓库文件只读预览、Figma 拉取、任务执行、产出物审批等接口；前端加页签导航与产出物列表/详情弹窗。
- 文件：scripts/figma_fetcher.py、scripts/task_modules.py、scripts/artifact.py、web/server.py、web/static/index.html
- 影响：产出物采纳同样只写工作区、不提交、可撤销；闸门未通过需强制确认才写入。

## 2026-09-22 10:15 · 修复 · 「无法生成补丁」——定位管道失效（第一轮）

- 内容：填入工单能拉到信息，但结果永远是「无法生成补丁」。
- 做法：判定为定位管道 bug 而非刻意护栏。修正关键词分层与候选文件排序，让真正的路径线索进入检索关键词；同时把「定位为空」与「模型拒出补丁」两类失败在提示文案上分开——原来两者共用一句「无法生成补丁」，掩盖了不同病因。
- 文件：scripts/analyzer.py
- 影响：同类问题后续还会暴露更深层原因，见 09-23 的六连修。

## 2026-09-22 11:06 · 改进 · 运行结果加「放大查看」

- 内容：运行日志区域太小，长内容看不全。
- 做法：结果区加放大按钮，弹出大窗口查看完整日志。
- 文件：web/static/index.html、web/static/app.js、web/static/style.css
- 影响：纯前端，刷新页面即生效。

## 2026-09-22 12:15 · 修复 · 页面验收总报错、修复前截图是空的

- 内容：验收结果一律 error，且「修复前」截图采集失败，看起来像页面有 JS 报错。
- 做法：真因不是页面报错，而是请求处理函数里直接调用了同步版浏览器自动化——在异步上下文中阻塞了事件循环，导致整个服务卡住、截图自然拿不到。改为把重活丢到线程池执行。
- 文件：web/server.py
- 影响：所有涉及浏览器自动化的接口都不再阻塞事件循环。教训——异步处理函数里绝不能同步跑浏览器自动化。

## 2026-09-22 12:29 · 改进 · 页面验收重做为「复刻操作再比对」

- 内容：原来是打开页面就截图（经常截到白屏），根本反映不出缺陷有没有修好。
- 做法：改为结构化复现步骤 → 由模型编排成可执行动作序列 → 验收时打开对应路由、**重放同一套动作**再截图比对；并把「白屏」单列为不通过（文本内容过少即判定），不再当成正常页面。动作序列随提案一起保存，便于回溯到底点过什么。
- 文件：scripts/verifier.py、web/server.py
- 影响：验收结果从「截图存在与否」变为「操作后的页面状态」，可信度大幅提升。

## 2026-09-22 12:57 · 修复 · 知识库卡片打开后排版混乱

- 内容：卡片正文里代码块、列表、表格混在一起显示错乱。
- 做法：后端统一卡片正文结构，前端 Markdown 渲染改为块级解析（优先识别代码围栏），双端一起修。
- 文件：scripts/kb.py、web/static/app.js
- 影响：约定——改卡片渲染必须同时确认双端结构一致。

## 2026-09-22 13:08 · 修复 · 步骤条与真实进度对不上、板块之间没有间距

- 内容：①顶部步骤条显示的推进顺序与实际执行不一致；②各面板紧贴在一起，视觉上糊成一片。
- 做法：步骤条改为按真实阶段事件推进，不再按固定顺序自走；补齐面板间距变量。
- 文件：web/static/app.js、web/static/style.css
- 影响：纯前端，刷新页面即生效。

## 2026-09-22 13:15 · 改进 · 运行面板上移 + 三个面板可折叠

- 内容：①运行流水线面板移到「待审批提案」上方（动手的地方应该在前面）；②待审批提案、分类统计、知识库三个面板可折叠。
- 做法：折叠状态存本地，刷新后自动恢复。
- 文件：web/static/index.html、web/static/app.js、web/static/style.css
- 影响：折叠状态按面板记忆，换浏览器会重置。

## 2026-09-22 13:40 · 新增 · 实时看大模型的思考与输出

- 内容：运行过程中可以实时看到模型在想什么、走到哪个阶段、正在输出什么，不再跑完才一次性出现。
- 做法：打通全链路流式——网关的流式响应经队列中转后以流式协议推给浏览器；事件分为阶段、工单、模型增量、完成、致命错误五类；前端用流式读取逐块渲染，界面分三区（阶段行 / 思考 / 输出）。加心跳保活，所有异常路径都会复位「运行中」状态，避免卡死。
- 文件：scripts/ai_model.py、scripts/pipeline.py、web/server.py、web/static/app.js、web/static/style.css
- 影响：事件名是前后端契约，后续改动不得重命名。

## 2026-09-22 14:08 · 修复 · 试运行报参数错误

- 内容：流式改造后点「试运行」直接报「多了一个未知的关键字参数」。
- 做法：根因是同一文件被并行编辑时互相覆盖，导致函数体用了签名里没收的参数。补齐签名。
- 文件：scripts/pipeline.py
- 影响：教训——同一文件的多次编辑必须串行；遇到「函数体用了签名没收的参数」，先怀疑是编辑冲突。

## 2026-09-22 15:00 · 改进 · 结果区域空态就占满，不再跳动

- 内容：结果区域原来是出结果后才变大，页面会突然拉伸。
- 做法：空态即固定高度并给占位文案。
- 文件：web/static/style.css
- 影响：纯前端，刷新页面即生效。

## 2026-09-22 15:34 · 修复 · 新工单又「无法生成补丁」（定位算法四连修）

- 内容：换一条新工单，又出现定位不到、无法生成补丁。
- 做法：查出四个叠加原因并逐一修掉——关键词表在截断前没有去重（重复项吃满名额，真正的路径线索进不了检索）、路径提取没有限定 ASCII 模式（中文说明和账号名被当成路径）、目录判定只看末段（被 URL 里的动作词抢走，真目录失去优先级）、校验类语境的排序权重压在了命中得分之前（导致数百个无关表单文件碾压真正的嫌疑文件）。
- 文件：scripts/analyzer.py
- 影响：定位命中率明显提升；后续仍有余量，见 09-23 的彻底修复。

## 2026-09-22 16:41 · 改进 · 模型输出时自动滚动到最新

- 内容：模型边输出页面边滚，用户往上翻看历史时会被强行拽回底部。
- 做法：改为「仅当用户没手动上滚时才跟随」，用两层距离阈值判断是否贴底。
- 文件：web/static/app.js
- 影响：纯前端，刷新页面即生效。

## 2026-09-22 16:52 · 修复 · 知识库卡片「现象」有的分点清晰、有的挤成一团

- 内容：同一批卡片里，有的现象分点整齐，有的全挤在一行。
- 做法：两处叠加问题——现象文本的分点归一化 + 渲染端换行处理，双端一起修。
- 文件：scripts/kb.py、web/static/app.js
- 影响：历史卡片重建后一并生效。

## 2026-09-22 17:12 · 新增 · Figma 免 Token 通道 + 验收支持账号密码登录

- 内容：①没有 Figma 访问令牌也能用需求开发（转代码）；②页面验收遇到需要登录的应用，可以配账号密码自动登录。
- 做法：Figma 官方接口只认个人访问令牌、没有账号密码登录方式，所以无令牌时切换为「浏览器打开」通道（持久化浏览器配置，直接打开设计稿链接，代价是拿不到图层结构）。验收登录只在动作序列本身像登录时才认领（前两次填表命中账号/密码选择器 + 登录页语境），登录态持久化保存；不主动猜测登录页，避免误把普通表单当登录。
- 文件：scripts/figma_fetcher.py、scripts/verifier.py、web/server.py、web/static/index.html
- 影响：设置页新增「页面验证登录」的账号密码配置；Figma 无令牌时功能降级但仍可用。

## 2026-09-23 09:30 · 修复 · 定位算法六连修（彻底修复）

- 内容：反复出现「输入其他工单也定位不到」，同一类缺陷在不同工单上时好时坏。
- 做法：逐层实测定位到六个叠加缺陷并全部修掉——
  关键词截断前未去重，重复项吃满名额，真正的路径线索从未进入检索表；
  路径抽取未限定 ASCII 模式，中文短语与账号名被当成路径占满名额；
  目录判定只看末段，被 URL 里的动作词抢走，真目录失去最高优先级；
  校验类语境的排序权重压在命中得分之前，数百个无关文件碾压真凶；
  候选池提前丢弃已命名文件（第 3 个之后的全部消失）；
  定位窗口停在模板行，而真正要改的处理函数在窗口之外，模型只能判定「窗口不足」。
- 做法：同时新增三项能力——**历史先例加权**（同一文件/目录曾被采纳过则大幅提权，同模块反复出缺陷时是最强信号）、**二次定位重试**（模型拒答时，按它自己点名的文件重新开窗再问一次，把「宁缺勿猜」变成闭环）、**推理截断自愈**（推理模型把输出预算烧光时自动翻倍重试一次）。
- 文件：scripts/analyzer.py、scripts/ai_model.py、scripts/pipeline.py、tests/check_locate_regression.py
- 影响：新增定位回归测试 13 项，此后改定位算法必须跑。

## 2026-09-23 11:05 · 修复 · 路由型工单定位漂移（第二轮）

- 内容：工单里写的页面定位（形如 `admin/#/demo-skill-log`）解析出的目录候选被一条「必须含斜杠」的校验整批丢弃，导致定位漂移到毫不相关的页面。
- 做法：路由候选改为直通、不做斜杠校验（这才是页面定位的正确来源）；目录匹配支持连字符段的尾缀形态（`runtime-log` 能匹配到真实目录 `runtime-log`）；目录兜底只认真实路径、不让路由词参与位置推断（曾把另一个工单的真目录挤出优先级）；过滤测试账号、分支名、32 位追踪码、导航面包屑等噪音；定位窗口锚点跳过导入区，并按多关键词共现密度选位；检索加入未跟踪文件（新写还没提交的组件也能被搜到）；模型点名的裸文件名现在能解析成仓库里的真实路径，并排除依赖目录里的旧拷贝。
- 文件：scripts/analyzer.py、tests/check_locate_regression2.py、scripts/replay_locate.py
- 影响：新增路由型回归测试 10 项；新增离线重放工具，排查定位失败不必再消耗模型调用。

## 2026-09-23 12:20 · 修复 · 模型正确拒绝时被当成工具故障

- 内容：某工单的根因确实在后端（前端各页签共用同一套构造逻辑、没有任何分支差异），模型拒出补丁是**正确**行为，但界面显示红色「未生成可应用补丁」，看起来像工具又坏了；而且重试轮得到的结论被整体丢弃，界面停留在第一轮过时的判断上。
- 做法：重试轮即使没出补丁也采纳其根因结论（它看过强制开窗的文件，比第一轮新鲜）；强制开窗的新文件提到提示词最前（注意力优先）；给模型一条显式出路——根因在后端时输出结构化结论而不是模糊拒绝；「非前端缺陷」的判定从「依赖模型措辞」改为**服务端兜底打分**（显式结论 2 分、后端/接口/存储等线索 1 分，再叠加接口路径佐证，累计 2 分判定；有补丁时一律不判，只顺带提一次「后端」的前端缺陷也不会误判）；界面改为黄色提示「建议转后端/接口排查」并列出证据链。
- 文件：scripts/analyzer.py、web/server.py、web/static/app.js、web/static/style.css
- 影响：结果行与提案详情都能区分「根因不在前端」和「窗口不足」两种结论；历史提案按文本兜底同样生效。

## 2026-09-23 15:40 · 新增 · 知识库升级为两层结构（同类缺陷聚合）

- 内容：原来一个工单一张卡、卡片之间没有横向关联，看不出「这两条其实是同一个病」。现在在缺陷卡之上加一层「模式卡」，专门沉淀同类缺陷的共性根因与处理方式。
- 做法：新增纯规则聚类（不调模型——重建必须可复现，「复发 N 次」才有意义）：症状族词表 × 模块前缀；族内若有 ≥2 例落在同一模块，单独拆成子模式以保留「同模块反复出缺陷」的信号，跨模块的同类症状绝不拆散（否则全变成只出现一次的碎片）。模式卡里区分「✅ 已验证」（有已采纳案例支撑）与「⚠️ 待验证」（仅分析结论），不允许把未验证的判断写成结论。知识库面板加「模式 / 缺陷卡片」双层切换，模式卡里的工单编号可点回缺陷卡。
- 文件：scripts/kb_patterns.py、scripts/kb.py、web/server.py、web/static/index.html、web/static/app.js、tests/check_kb_patterns.py
- 影响：当前 10 张缺陷卡聚成 7 个模式、其中 2 个已复发；模式卡随知识库重建自动派生且幂等（旧模式文件会被清理）。

## 2026-09-23 16:30 · 新增 · 右上角「更新日志」入口

- 内容：右上角新增一个「更新」入口，点开可看到每次改动**改了什么、怎么改的、改动时间、影响是什么**；有新日志未读时入口会显示一个小圆点，并支持按标签（新增/改进/修复…）筛选。
- 做法：以项目根 `CHANGELOG.md` 为唯一数据源（界面上的记录与仓库文本一字不差，不做模型二次归纳）。新增解析模块把日志切成结构化条目——头部按日期/时间/标签解析（顺序任意、可缺省），正文支持 内容/做法/文件/影响/备注 五段及常见同义词，缩进续行并入上一字段，代码围栏与 HTML 注释一律跳过。服务端提供只读接口，按日期分组、新到旧返回。前端弹窗以时间线展示，文件列表渲染成代码小标签，命中「重启」字样的影响会高亮提醒；未读判断用内容寻址的条目 id 存本地，不依赖顺序。
- 文件：CHANGELOG.md、scripts/changelog.py、web/server.py、web/static/index.html、web/static/app.js、web/static/style.css
- 影响：静态文件刷新页面即生效；读日志走新接口，后端需重启 `python -m web.server`（未重启时入口会提示）。

## 2026-09-24 09:45 · 新增 · 长任务作业：多子 Agent 协作 + 人工随时介入

- 内容：新增第五个页签「长任务作业」，专门跑重构、组件升级迁移这类工作量大、执行时间长、覆盖面广的活。任务被派给四个各有职责的子 Agent——🧭 决策官拆工作项定方案、⌨️ 编码工程师逐项实现、🧪 测试工程师补用例找回归、🔍 复核官收口给结论。界面右侧是实时看板，每个角色一张卡，显示它此刻在做什么、计划进度、产出的文件，以及**它自己的逐字思考与输出**；发现某个子 Agent 方向跑偏，可以随时追问 / 纠偏 / 要求重规划 / 暂停 / 跳过当前项 / 终止。跑完结果汇总成一份产出物，仍走「人工审 diff → 采纳才写工作区」这条老链路，全程不碰目标仓库。
- 做法：①**介入模型按「安全边界」设计**——模型调用是不可中途打断的同步请求，硬中断只会拿到半截输出，所以指令投递后不立即生效，而是在每次模型调用前、每个工作项结束时由对应角色签收（`team_bus.checkpoint`），界面如实标注「待生效（当前步骤结束后）」，签收后才改成「已由 XX 收到」，跑完再投递直接 409，不假装送达；②编排是 plan → 逐项（编码 → 测试）→ 复核 → 有限轮返工（复核判 block 时按「最多返工轮次」重跑问题项），决策官始终参与（否则没有工作项）；③逐字输出只走 SSE、**不落盘**，只有关键事件进 `team_runs/<id>.json`，避免写放大；④踩坑：服务端每次请求新建一个 store 实例，实例级锁挡不住「HTTP 介入线程」与「worker 线程」的并发写，人工介入会被静默覆盖——改成类级共享锁才修好（同时给事件回调补上异常日志，否则这类丢数据的问题会被悄悄吞掉）；⑤踩坑：总线 `post()` 一开始忘了把消息塞进收件箱，介入全被静默丢弃，离线自检里才暴露出来；⑥SSE 结尾补了 `done` 事件（与 `/api/run`、`/api/probe` 对齐），否则前端会永远挂在连接上；⑦产出物复用 `ArtifactStore`，新增 `team` 类型，写入路径没有新增任何分支。
- 文件：scripts/team_roles.py、scripts/team_bus.py、scripts/team_store.py、scripts/team_run.py、scripts/artifact.py、web/server.py、web/static/index.html、web/static/app.js、web/static/style.css、tests/check_team.py、tests/check_team_api.py、tests/check_team_ui.py、.gitignore
- 影响：后端需重启 `python -m web.server`；新增运行时目录 `team_runs/`（已 gitignore，会累积，需定期手动清理）；新增三层自检——离线 48 项、HTTP 层 34 项、界面接线 1 个 Playwright 脚本，改这块三个都要跑。

## 2026-09-24 10:45 · 新增 · 统计面板：token 用量可视化（第一个页签）

- 内容：新增第一个页签「统计」，把 token 消耗直接画出来——顶部五张汇总卡（区间内 / 今天 / 本周 / 本月 / 累计，各自给出调用次数、均值、输入输出拆分）；主图是按天 / 按周 / 按月的消耗趋势（输入与输出堆叠柱，悬停看当天明细，没有调用的日期也留刻度，断档一目了然）；下面依次是「按任务类型」横向占比条、「按模型」环形图、「单任务消耗」排行表（哪个工单 / 哪次作业最费 token，一眼看到），最后是最近调用的逐条明细。粒度与区间（7 天 / 30 天 / 90 天 / 1 年）可切，选择记在本地，刷新保持。
- 做法：①**账本先行**——新增 append-only 的 `usage/usage.jsonl`，每次**真实**模型调用追加一行（模型、模式、输入/输出/推理 token、耗时、成功与否、工具调用次数）。不搞采样、不搞内存累计，面板上每个数字都是账本直接聚合出来的，可对账、可回溯；②**归属靠 contextvars，且在工作线程内部设置**——"这次调用属于哪个任务"必须在工作线程里进栈（`pipeline.run` / `run_task` / 团队编排本身就跑在线程池的工作线程里），不在异步 handler 里设，否则线程池是否传播上下文全看运气。团队作业额外按角色（决策官 / 编码 / 测试 / 复核）标注，所以能看出"哪个子 Agent 最费 token"；③**如实标注估算**——网关回了 usage 就是真值；流式响应大多不回 usage，此时按字符折算（CJK 约 1 字 1 token、其余约 3.5 字符 1 token）并置 `estimated=True`，界面打「估算」角标、说明区写清这是量级参考不是账单；流式请求顺带打开 `stream_options.include_usage`，网关不认（400/415/422）就自动降级并不再重试；④**mock 调用不入账**——mock 不消耗 token，记进去只会污染调用次数与均值；⑤失败的调用照记（prompt 真的发出去并烧了 token），但均值只除以成功次数；⑥图表全部手绘 SVG（堆叠柱、横向条、环形弧线），不引任何图表库——内网离线环境不能有构建步骤，也不能依赖 CDN；⑦统计是**旁路能力**：账本坏行、坏文件、目录不可写一律跳过，绝不能让一次 AI 调用因为它白跑。
- 文件：scripts/usage.py、scripts/ai_providers.py、scripts/ai_model.py、scripts/pipeline.py、scripts/analyzer.py、scripts/verifier.py、scripts/team_run.py、web/server.py、web/static/index.html、web/static/app.js、web/static/style.css、tests/check_usage.py、tests/check_usage_ui.py
- 影响：后端需重启 `python -m web.server`（静态文件刷新即生效）；新增运行时目录 `usage/`（已 gitignore，一行一次调用、会持续累积，需定期清理）；**默认落地页签从「缺陷修复」改成「统计」**，原先假设"打开就是缺陷修复页"的界面自检（面板折叠 / 分页器 / 放大弹窗 / 结果区 / 提案端到端 / 采纳闸门 / AI 配置）都已补上显式切页签——以后改默认页签要连它们一起跑；新增两层自检——离线聚合 59 项、界面 49 项（自带临时账本 + 临时服务实例，不污染真实数据）。

## 2026-09-24 11:10 · 修复 · 界面自检：会给目标仓库写文件的用例加硬闸门

- 内容：跑 `test_browser_e2e.py` / `test_browser_guards.py` 时，如果 8765 上跑的服务指向的不是测试用 mock 仓库，这两个用例会**把测试补丁真的写进那个真实仓库**——而它们的断言又只看 mock 仓库，所以现象是"一堆断言全红"，看起来像用例坏了，实际是动了不该动的文件。现在改成：进主线之前先比对服务配置的仓库路径，不符就打印对比信息并直接中止，不执行任何写操作。
- 做法：新增 `tests/server_guard.py` 的 `require_repo()`（读 `/api/health` 的 repo 字段，归一化反斜杠/大小写后比对），两个用例在 `main()` 第一行调用，不符返回 2（跳过语义，与失败区分）。顺带修掉四个让这些用例长期假红或误伤配置的独立问题：① 09-21 引入的自绘下拉把原生 `<select>` 藏了（`display:none`），`page.select_option()` 必然 30 秒超时，新增 `tests/ui_select.py` 的 `pick_select()`（写 value + 派发 change + 刷新触发器文案，等价于点自绘下拉那一项），替换 5 处调用；② 09-21 把大模型配置改成独立弹窗后，`test_browser_ai_config.py` 没跟着补「点开弹窗」这一步，而它从第 3 步起全是"需要可见"的操作，于是永远卡在 `uncheck` 上——补上 `#ai-summary-group button` 的点击；③ `check_pager.py` 里写死"真实提案数=5"（提案目录已自然增长到 28 条）改为动态断言，并把固定 `sleep` 换成"等提案卡片出现"的确定性等待；④ `test_browser_guards.py` 的清理是**清空**闸门命令而不是还原，跑一次就会把真实配置的验收命令抹掉（本次就把一条必然失败的 lint 命令留在了配置里、连带把工具留在 Mock 模式），改成进函数时先记下原值、退出时还原，并顺手把被污染的配置恢复回原始状态。
- 文件：tests/server_guard.py、tests/ui_select.py、tests/test_browser_e2e.py、tests/test_browser_guards.py、tests/test_browser_ai_config.py、tests/check_pager.py
- 影响：这两个用例现在**必须**用指向 mock 仓库的实例跑（README「测试」一节已写明），跑错实例时会明确告诉你"服务指向 A、期望 B"并跳过，而不是悄悄写别人的仓库；`test_browser_ai_config.py` 改用 `pick_select()` 并补上开弹窗步骤后，从"卡在第一步"恢复到能跑完整条链路。教训：**用例改完必须真跑一遍**——`test_browser_e2e` 从"卡在 select_option"到"跑完整条链路"，正是这次真跑才暴露了它其实会写真实仓库。

## 2026-09-24 11:30 · 修复 · 写仓库自检：跳过时不再碰全局配置；清掉误产的测试残留

- 内容：上一轮给两个「会写目标仓库」的用例加了硬闸门，但闸门加在了 `main()` 里、而切 Mock 模式发生在 `main()` 之前——于是「明明跳过了，工具的模型模式却被改成 Mock、验收命令也被换成了必然失败的 lint」这种残留又出现了一次（进程被外部掐断时清理代码不执行）。现在把仓库判定提到最前面：服务没指向 mock 仓库就立刻退出，**全程一个设置字段都不改**。同时把之前误写进真实仓库那轮留下的测试残留从知识库里清干净。
- 做法：①两个用例的 `__main__` 改为先 `require_repo()` 再 `force_mock()`，跳过路径不再产生任何副作用（同时保留 `main()` 内的第二道判定做纵深防御）；②清理误产残留：删掉 4 份 `TEST-1001` 提案与对应缺陷卡（删除前整份备份到 `.workbuddy/backup/20260924-test-residue/`），再跑 `scripts/rebuild_kb_cards.py` 重刷派生视图——INDEX / _stats / 模式卡的 `_meta.json` 一并重建，只有这一例支撑的「校验缺失」模式卡被自动剪掉（8 个模式卡 → 7 个，剩 `validate_missing_schedule`），全库不再有任何文件提及该工单；③顺手确认：09-22 那批 `COMPAT-TEST-1` / `STREAM-TEST-1` 假工单**不能照删**——`check_kb_patterns.py` 直接对着真实知识库断言「同一处缺陷的不同工单（含验证用假工单）归入同一模式」，删了这条用例就红，属于「用例依赖生产数据」的既有毛病，本次原样保留并在 README 里记一笔。
- 文件：tests/test_browser_e2e.py、tests/test_browser_guards.py、knowledge_base/INDEX.md、knowledge_base/_stats.json、knowledge_base/_patterns/_meta.json、CHANGELOG.md
- 影响：跑错实例的代价从「悄悄动别人仓库 + 改坏全局配置」降为「打印一行对比信息后退出」；知识库回到只剩真实缺陷卡（11 张）与 6 个模式；回归全绿——模式聚类 17 项、用量离线 59 项、用量界面 49 项、更新日志 29 项。

## 2026-09-24 11:45 · 修复 · 待审批提案列表改为按时间倒序

- 内容：「待审批提案」面板里的卡片顺序看着忽新忽旧——刚跑出来 8 分钟、闸门未过的提案排在第 9 位，前面压着 6 条两天前的旧提案。现在整个面板一律按时间倒序（更新时间优先、创建时间兜底），最新的永远在最前面。
- 做法：原来的排序是**先按状态分组**（待审 → 闸门未过 → 无补丁 → 已定论），时间只是同组内的次序——于是只要有一条 `gate_failed`，它再新也会被所有 `pending` 压在下面；状态徽标本就显示在卡片上，状态顺序并不需要靠排序来表达。改为时间做主排序，状态只在时间完全相同时当稳定兜底。`tests/check_pager.py` 补了两条回归断言：真实数据下「DOM 前 8 = 按时间序的前 8」，注入数据下「同状态严格按时间倒序」。
- 文件：web/static/app.js、tests/check_pager.py
- 影响：静态文件刷新页面即生效；「产出物」面板仍是状态分组优先的旧排序，如需同样改成时间序说一声即可。

## 2026-09-24 12:15 · 新增 · 问答页签：不套流水线，随便问或顺手改代码

- 内容：新增「问答」页签（第 2 个，排在「统计」之后）。日常很多时候既不是修缺陷也不是做需求——就是问一句「这个配置在哪改」「这个报错什么原因」，或者顺手让 AI 改点代码，之前的四个页签都要先凑齐固定输入（工单 / 设计稿 / 接口文档 / 目标文件）才肯干活，硬套反而更慢。现在这个页签：直接提问 → AI 自己到仓库里列目录 / 读文件 / 正则搜索找证据 → 用 Markdown 回答并带上 `文件路径:行号` 引用；如果要的是改代码，它会在回答末尾附一段改动提案，落成「产出物」，**采纳才会写工作区**。会话按一问一答落盘在 `chat_sessions/`，可切换、清空、删除，刷新不丢。
- 做法：①新增 `scripts/chat.py`：`ChatStore`（会话落盘，首句提问自动当标题）、`RepoReader`（目标仓库**只读**视图，路径一律过 `safe_rel_path` 判定，越界直接拒绝；`git ls-files` 拿文件清单、拿不到就带黑名单遍历兜底；`repo_list` / `repo_read` / `repo_grep` 三个工具，二进制跳过、单文件大小上限、命中数上限）、`run_chat`（多轮 agent 循环，模型需要查仓库时只输出一个 `{"action":"call",...}` JSON，查够了再给正式回答）。②`AIModel` 新增文本模式 `complete_text()`：问答的回答是自由 Markdown，套原来的 JSON 契约会被 `_extract_json` 截到 3000 字符、正文里的代码块还容易被误判成候选；顺手把「账本记录 + 推理截断自动重试」抽成 `_call_raw()`，让 JSON 模式与文本模式共用同一条路径，用量口径不走偏。③`/api/chat/stream` 走 SSE 复用既有事件风格（stage / tool / ai_delta / done / fatal），增量按 60 字符或换行合并后再发；问答有**自己的占用标记**，与缺陷流水线互不干扰（可以一边跑流水线一边问问题），为此给 `_queue_stream` 加了 `state` 参数——原来它固定复位 `_RUN_STATE`，两条流程共用一个标记会互相误放行。④产出物面板按现有机制挂上 `chat` 类型，改动提案的详情 / diff / 采纳 / 撤销全部复用，没有新增写入路径。
- 坑：**增量缓冲必须记住 kind**——模型先吐 reasoning 再吐 content，按 kind 分批发出；最初收尾时统一按 `content` 发送，最后一截思考就被当成正文渲染进回答了。**`#amodal`（产出物详情）一直没被登记进全局 Esc 处理**，按 Esc 关不掉、弹窗还会一直挡住后续点击（自检里表现为后续点击全部超时），已改为走 `closeAModal()` 并顺带清状态。**`task_modules.py` 漏 import `MAX_TOOL_TEXT`**，MCP 工具一被调用就 `NameError`，一并补上。测试隔离升级：`SETTINGS_FILE` / `ARTIFACT_DIR` 也支持环境变量覆盖，自检实例现在把**设置 / 会话 / 产出物 / 账本 / 仓库**全部指向临时目录，从根上不会读你的真实配置、也不会往真实目录写东西。
- 文件：scripts/chat.py（新）、scripts/ai_model.py、scripts/task_modules.py、scripts/usage.py、scripts/artifact.py、web/server.py、web/static/index.html、web/static/app.js、web/static/style.css、tests/check_chat.py（新，66 项）、tests/check_chat_ui.py（新，37 项）
- 影响：需重启后端（新增接口），静态文件刷新页面即生效。安全边界不变：问答只读仓库，唯一的写入路径仍然是「采纳」；mock 模式下问答会明确标注 mock、绝不假装是真结论。回归全绿：问答离线 66 项、问答界面 37 项、用量离线 59 项、用量界面 50 项、模式聚类 17 项、更新日志 29 项，以及提案分页 / 面板折叠 / 知识库渲染 / 阶段条 / 产出物弹窗 / 长任务界面 / 实时运行界面全部通过。


## 2026-09-24 14:45 · 优化 · 更新日志与说明条排版：分点另起一行，挤在一起的地方全部加间隔
- 内容：更新日志弹窗里「做法/补充」写成带圈序号连排时全部挤成一段；问答/需求开发等页签底部的说明条多句话贴在一起，表单 label 和输入区之间也几乎没有间隔。
- 做法：① 前端渲染 `chBlock()` 在带圈序号处拆行，序号行悬挂缩进（换行后与正文对齐），分点行距加大；② 长说明条（问答/试运行说明/Figma 提示/产出说明/页面验证登录等 7 处）按句加 `<br>` 分行，行高 1.6→1.75；③ 需求开发/接口联调/代码测试三个单列表单的字段、预览区、按钮行之间补 12px 留白，问答输入区与说明条之间加间隔。
- 文件：web/static/app.js web/static/style.css web/static/index.html tests/check_layout_ui.py（新）
- 影响：纯静态展示层，刷新页面即生效，不用重启后端。新增 `tests/check_layout_ui.py`（8 项：分点拆行、说明条分行、表单留白，附三张截图），`check_changelog(.py/_ui.py)` 回归全绿。


## 2026-09-24 15:05 · 优化 · 全项目排版复查：长任务作业与统计说明条补齐间隔
- 内容：长任务作业页签的说明条四句话挤成一段、「技术栈」标签被折成「技术/栈」两行、表单块之间没间隔；统计页说明条分段之间也没有缝。
- 做法：① 说明条按句分行扩到长任务作业与两处 panel-note，行内代码两侧加缝；② `.field-inline` 标签禁止折行；③ 任务表单留白规则重写成「相邻块统一 12px、紧跟标题和自带下边距的按钮行不叠加」，并把长任务作业纳入；④ 统计说明条分段间距加到 5px；⑤ CHANGELOG 书写约定新增：正文别写字面序号区间（会被自动拆行误拆成碎行），已修掉两条这类写法。
- 文件：web/static/index.html web/static/style.css web/static/app.js CHANGELOG.md tests/check_layout_ui.py
- 影响：纯静态展示层，刷新页面即生效。`check_layout_ui` 扩到 12 项（新增统计分段间隔/长任务分行/标签不折行/长任务表单间隔），12/12 通过；`check_changelog(.py/_ui.py)` 回归全绿。

## 2026-09-24 17:05 · 改进 · 让「下载下来就能直接跑」：mock 仓库自举、知识库用例脱敏、CLI 演示工单

- 内容：把「别人克隆这个仓库能不能用」这条线补齐。三处硬伤：① 四个界面用例依赖本机写死的 mock 仓库路径和一个固定提交号，换台机器必然找不到仓库、断言必然红；② 三个知识库用例直接对**真实知识库**断言真实工单号，新克隆没有那份数据，而且为了保住这些断言，生产知识库里两条测试用假工单一直不敢删；③ 没配 ONES 时流水线拉不到任何工单，但 README 的「快速开始」写着 `--mock` 能跑出东西，实际上只会得到 0 条。现在：mock 目标仓库由 `tests/mock_repo.py` 一键生成（`tests/make_mock_repo.py --set-server` 顺手把服务指过去）；知识库用例改用 `tests/kb_fixture.py` 的脱敏夹具并自带临时实例；新增 `run.py --demo`，不接 ONES 也能把「提案 → 审 diff → 采纳」完整走一遍。
- 做法：① 收掉测试里的本机绝对路径（截图目录、relay 临时仓库一律从 `__file__` 推导），mock 仓库路径只由 `tests/mock_repo.py` 解析（`MOCK_REPO` 优先，默认与 `web/server.py` 的 `DEFAULT_REPO` 同规则），`test_browser_guards` 不再比对写死的提交号，改成「仍停在唯一那次 init 提交」的语义；② 新增 `tests/temp_server.py`：把设置文件与七个数据目录全指到临时目录、端口随机、退出即清理，界面用例照抄十几行即可完全隔离；③ `web/server.py` 把六个数据目录的环境变量开关补齐（原先只有产出物与会话目录有），端口支持 `PORT`；④ `scripts/mock_data.py` 新增 `DEMO_DEFECT`，`SAMPLE_DEFECTS` 保持空列表——演示数据**只由 `--demo` 显式注入**，拉取失败绝不回退假数据；⑤ `.gitattributes` 统一换行符（文本一律 LF 入库，bat 检出为 CRLF）。
- 文件：web/server.py、run.py、scripts/mock_data.py、tests/mock_repo.py（新）、tests/make_mock_repo.py（新）、tests/kb_fixture.py（新）、tests/temp_server.py（新）、tests/fixtures/mock_repo/（新）、tests/check_kb_patterns.py、tests/check_kb_render.py、tests/check_kb_patterns_ui.py、tests/test_browser_e2e.py、tests/test_browser_guards.py、tests/check_pager.py、tests/check_expand_modal.py、tests/test_relay_transport.py、config.test.yaml、README.md、.gitattributes（新）
- 影响：需重启后端（目录解析与端口都有改动），静态文件刷新页面即生效。知识库用例不再依赖生产数据，两条历史遗留假工单（`COMPAT-TEST-1` / `STREAM-TEST-1`）现在可按 README「已知限制」里的步骤放心清掉，模式聚类断言改为对夹具生效。回归：知识库模式聚类 18/18、知识库渲染 PASS、双层视图 PASS；另做了一次真实新克隆演练（冷启动、空知识库下的全部只读端点、mock 仓库自举、演示工单跑通、八个页签无报错）全部通过。

## 2026-09-24 17:20 · 文档 · 快速开始步骤顺序修正：指向 mock 仓库的命令要等服务起来

- 内容：README「快速开始」第 2 步把两条命令写反了——先跑 `tests/make_mock_repo.py --set-server` 再启动服务。照抄的人会看到 `[skip] 8765 上没有可用的服务`，却以为仓库已经指过去了。
- 做法：`--set-server` 本质是 `POST /api/settings`，必须服务先跑着；把「启动服务」提到前面，并注明另开一个终端执行配置命令。脚本本身的行为是对的（连不上就明确打印 skip 提示并退出 0），只有文档顺序有误导。
- 文件：README.md、CHANGELOG.md
- 影响：纯文档，不改代码。刷新页面即可看到新的更新日志条目。

## 2026-09-24 18:05 · 安全 · 发布树脱敏与裁剪：业务标识换占位，定位回归用例移出

- 内容：把「公开仓库里不该出现的东西」清干净。上一轮已确认凭据、个人标识、本机路径零命中，这轮补上业务标识：真实工单号 → `DEMO-*` / 序号占位；公司产品的包路径、内部路由与迭代号 → 中性的 `demo` / `演示` 占位（涉及包目录与路由段，此处不复述原文）。共 13 个文件 56 处，全部落在注释、文档字符串与测试夹具里，不碰任何功能代码。
- 做法：① `tests/check_locate_regression*.py` 与 `tests/fixtures/proposals/` 与真实前端单仓**结构性绑定**（要读真仓某个日程组件的具体文件、并断言其中某个处理函数的实现），产品路径没法替换——换掉之后这两条用例在本机 13/13、14/14 就不再是同一个断言了。所以它们**移出发布树**（`.gitignore` 拦截 + `git rm --cached`），文件仍留在本地磁盘照常可跑。② 顺手修掉 `tests/repo_guard.py` 的模块 docstring 未闭合（上一轮编辑吃掉了结尾的 `"""`），它会让导入这道闸门的用例直接 SyntaxError。③ README 补一句「发布出去的 `tests/` 自包含」，并说明上面两个文件为何不在其中。
- 文件：scripts/analyzer.py、scripts/chat.py、scripts/kb_patterns.py、scripts/ones_fetcher.py、scripts/pipeline.py、scripts/verifier.py、tests/check_expand_modal.py、tests/check_live_stream.py、tests/check_page_login.py、tests/check_verify_page.py、tests/kb_fixture.py、tests/repo_guard.py、web/static/app.js、.gitignore、README.md、CHANGELOG.md
- 影响：纯注释/夹具/文档，功能零变化。发布出去的 86 个文件里，凭据、个人标识、本机绝对路径、业务包路径与真实工单号均为零命中；在无 `ui_settings.json`/`proposals/`/`.venv` 的归档目录里离线用例全绿、服务能冷启动。回归：73 个 Python 文件全量 `py_compile` 通过；离线用例全绿（含本地保留的定位回归 13/13 与 14/14）。

## 2026-09-28 10:20 · 重构 · 前端 Vue 3 迁移收口：只留一份实现，步骤条回归一并修掉

- 内容：前端从「原生 HTML + app.js 与 Vue 版并存」收口为**唯一实现**——`GET /` 直接返回 Vue 构建产物，旧版 `index.html`（76KB）/ `app.js`（197KB）/ 迁移期调试桥 `debugBridge.js` 与 `/v2` 别名全部删除。迁移期靠调试桥把 Vue 内部状态伪装成旧版全局函数的做法随之作废。收口过程中查出一处**用户可见的真回归并修好**：缺陷页签顶部五步流程条（`#stage-flow`）在迁移时被写成静态标记，`useDefect` 里整套步骤状态机（`stagesRunning` / `stagesFromRunResults` / `stagesFromProbeResults`）算出来却没接到 DOM 上，导致五步永远不带 `active/done/warn/fail/off`，`style.css` 里 `.stage.done`/`.stage.fail` 等状态样式形同虚设。现已用 `:class="stageStates[i]"` 绑定，跑完一轮后实测为 `['done','warn','fail','fail','done']`，与后端返回结果一致。
- 做法：① `web/server.py` 的 `GET /` 改指 `VUE_ENTRY`（`v2.html`，缺失时返回 503「前端尚未构建」），删掉 `/v2` 路由；`App.vue` 把 `stageStates` 绑到五个 `.stage`，与 `DefectPane` 共享同一套模块级单例状态。② 界面用例去双跑化：`check_vue_settings_ui.py`、`check_vue_extensions_ui.py` 原先「旧版 `/` 与 `/v2` 各跑一遍」的循环收成单跑，前缀条件分支里的 `__setRunResult` 调试桥改成走真实链路（包一层 `window.fetch`，只给 `/api/run/stream` 的 POST 注入 mock 工单）。③ `check_vue_all.py` 的 LEGACY 清单只保留不依赖旧版全局函数的 `check_panel_fold.py` / `check_layout_ui.py`，其余六条（`check_stages_ui` / `check_live_ui` / `check_changelog_ui` / `check_expand_modal` / `check_kb_patterns_ui` / `check_kb_render`）实测均为旧版全局 `ReferenceError`，已在注释里逐条注明覆盖去向并退役。④ `tests/check_vue_defect_ui.py` 补第 4b 步「步骤条与真实结果联动」断言守住这处接线。⑤ 记一条构建纪律：产物是带 hash 的文件名，必须走 `npm run build`（先 `clean` 再 build），直接 `vite build` 会在 `web/static/vue/` 堆下旧 hash，被 `check_vue_migration.py` 的「bundle 恰好 1 个」断言拦住。
- 文件：web/server.py、frontend/src/App.vue、frontend/src/views/DefectPane.vue、frontend/src/views/TeamPane.vue、frontend/src/composables/useProposalModal.js、frontend/src/components/ProposalModal.vue、frontend/vite.config.js、frontend/scripts/clean.mjs、scripts/chat.py、tests/check_vue_settings_ui.py、tests/check_vue_extensions_ui.py、tests/check_vue_defect_ui.py、tests/check_vue_migration.py、tests/check_vue_stats_ui.py、tests/check_vue_chat_ui.py、tests/check_vue_team_ui.py、tests/check_vue_tasks_ui.py、tests/check_vue_shell_ui.py、tests/check_vue_all.py、README.md、CHANGELOG.md；删除 web/static/index.html、web/static/app.js、frontend/src/api/debugBridge.js
- 影响：需重启后端（路由有改动），并跑一次 `npm run build` 生成产物（`GET /` 在产物缺失时返回 503）。回归：`tests/check_vue_all.py` 14 个用例非零退出 0 个——Vue 系列八条全绿（含新增的步骤条断言），`check_panel_fold.py` / `check_layout_ui.py` / `check_chat.py`(88) / `check_usage.py`(59) / `check_usage_ui.py` 全绿；前端构建 68 个模块通过。

## 2026-09-28 18:40 · 修复 · 问答输入框塌缩与位置，静态资源缓存策略

- 内容：① 问答页签输入框在部分浏览器里塌缩成窄条白块（样式未生效）；② 输入区挪进聊天容器（`.chat-box`）内部底部，与消息区视觉一体；③ 治根：`/static` 增加缓存策略，改样式后刷新即生效，不再吃浏览器启发式缓存。
- 做法：① 塌缩根因是浏览器缓存了没有 `.chat-drop` 规则的旧 style.css（拖拽上传是后加的包裹层），本地 Playwright 实测样式本就正确——故治缓存而非改样式：`/static/vue/`（带 hash 的构建产物）返回 `max-age=31536000, immutable`，其余（style.css、v2.html）返回 `no-cache` 每次协商缓存；② 模板上把 `.chat-input` 移入 `.chat-box`（`.chat-live` 状态行之后），CSS 间距从面板级 margin 改为容器内 `margin: 10px 12px 12px`。
- 文件：web/server.py、frontend/src/views/ChatPane.vue、web/static/style.css、scripts/changelog.py（docstring 示例路径更新）
- 影响：需重启后端（中间件有改动）+ 刷新页面；已构建 68 模块（新 bundle `app.2ahB7EtX.js`）。回归：实测 `/static/style.css` → no-cache、`/static/vue/*.js` → immutable；`chat-input` 在 `.chat-box` 内（`contains` 为真）；`tests/check_vue_all.py` 14 个用例非零退出 0 个。

## 2026-09-29 10:10 · 改进 · 统计页图表升级 ECharts，带动效与交互

- 内容：① 「消耗趋势」堆叠柱与「按模型」环形图改由 ECharts 绘制：柱子依次长出的入场动画、切粒度/区间时的平滑过渡、hover 高亮 + 跟随光标的富 tooltip（替代原来的 SVG \<title\>）、环形图 hover 扇区放大；② 图例变为可点击——趋势图可隐藏输入/输出任一系列，环形图可临时隐藏某个模型；③ 新增图表通用壳组件，后续加图直接复用。
- 做法：按需引入 echarts/core（Bar/Pie + Grid/Tooltip + SVGRenderer），并以 defineAsyncComponent 异步加载——ECharts 单独成一个 chunk（505KB，gzip 178KB），不撑大首屏 app.js（292KB，gzip 105KB）。ECharts 不认 CSS 变量，新增 utils/chartTheme.js 在渲染时把 --c-in/--c-out/--border 等解析成具体色值，主题切换即重算重绘；空槽用低透明度底色保留「有记录但 0 token」的存在感。tooltip 文案改为组件先算成 rows[].tip 再由 formatter 原样吐出（文案只有一处来源）；环形图中心总量改 HTML 覆盖层（.usage-donut-total 保留，配色跟主题）。
- 文件：frontend/src/components/EChart.vue（新）、utils/chartTheme.js（新）、UsageTrendChart.vue、UsageDonut.vue、views/StatsPane.vue、web/static/style.css、frontend/package.json（+echarts@6）
- 影响：刷新页面即生效（构建产物已随仓库提交，用户侧无需装依赖；重新构建需要 npm i）。回归：tests/check_vue_stats_ui.py 与 check_usage_ui.py 的图表断言改为读图表宿主节点契约（__probe / __ec.getOption()），语义等价（空桶在、tooltip 文案、轴刻度、扇区数=模型数）；顺手修掉 stats 用例写死日期（09-28）跨天必挂的问题；tests/check_vue_all.py 14 个用例非零退出 0 个。

## 2026-09-29 10:30 · 重构 · 界面组件全量迁移 Element Plus，新增五套可切换配色风格

- 内容：① 自研 UI 原语全部换成 Element Plus——按钮、输入框、下拉、开关、折叠面板、标签、表格、分页、步骤条、六个弹窗、空态、页签、消息提示；② 顶栏新增「风格」下拉：靛青 / 海蓝 / 松石 / 琥珀 / 玫瑰五套强调色，与明暗模式正交组合，localStorage 各自记忆，切换时按钮、页签、滑块、焦点环、图表高亮整套跟着变；③ 构建产物把 element-plus / vue 拆成独立 chunk：入口 app.js 从 572KB 降到 235KB（gzip 180→80KB），element-plus 单独成块（gzip 304KB），业务改动不再打穿组件库缓存。
- 做法：unplugin-auto-import + unplugin-vue-components 自动按需引入（模板零 import，命令式 ElMessage 也由插件注入）；新增 styles/theme.css 把 Element 变量桥接到项目变量（明暗双写 [data-theme] 与 html.dark，只设一个会出现「面板暗、按钮亮」）；五套风格各只存「主色 + 次色」，6 个派生色按 Element 官方混色比例在运行时算，改一个主色整套生效。踩过的坑：① el-dialog 内容体首次打开前不渲染，弹窗外要套常驻 div 承载稳定 id 与 hidden 语义，但 overlay 是 position:fixed 不撑父盒、壳的盒子恒为 0 高——用例判「弹窗打开」要看壳内的 .el-dialog，不能判壳可见；② el-select 把透传的 id 绑在内层 input 上（点它会被后缀图标判「pointer events 被拦截」直到超时），且选项不渲染 value，要按 input 的 aria-controls 指向的 listbox 定位选项；③ el-pagination 的页大小必须是常量，用「当前页切片长度」推导会让末页总页数与「下一页」禁用态全乱；④ el-tag 是原子行内级盒子，innerText 会在它前面插一个换行（截图核实视觉仍在同一行，textContent 也紧邻）；⑤ el-table 的 prop 列不会渲染「%」这类后缀，占比列要显式写插槽。
- 文件：frontend/vite.config.js、main.js、styles/theme.css（新）、composables/useTheme.js、useToast.js、App.vue、components/ 下 18 个组件（弹窗/表格/分页/卡片/消息条）、views/ 下全部 9 个页签、frontend/package.json（+element-plus@2.14.6、@element-plus/icons-vue、unplugin-auto-import、unplugin-vue-components）、web/static/style.css、tests/ui_select.py、tests/check_vue_migration.py、check_vue_shell_ui.py、check_vue_defect_ui.py、check_vue_stats_ui.py、check_usage_ui.py、check_layout_ui.py、tests/test_browser_e2e.py、test_browser_guards.py、test_browser_ai_config.py
- 影响：刷新页面即生效（构建产物随仓库走，用户侧无需装依赖；本机重新构建需先 npm i）。回归：tests/check_vue_all.py 14 个用例非零退出 0 个、check_layout_ui 12/12；五套风格与明暗模式实机截图核实（_tmp_shots/style_*.png）。两个退役用例（check_chat_ui / check_page_login_ui / check_pager）不在执行清单里，仍引用旧版 .tab / .pg-num 选择器，未随本次迁移更新。

## 2026-09-29 · 修复 · 输入框样式统一：暗色不再糊成黑块，聚焦有主色光环
- 内容：全部输入框（侧栏配置、长任务表单、大模型弹窗、问答输入区、筛选下拉等）描边统一走 --input-border：暗色从几乎不可见的 9% 白提到 17%（悬停 30%），亮色 20%；聚焦时加一圈主色软光环；原生输入框/下拉与 Element 控件的圆角统一为 10px；暗色输入底色微抬一档（5%→7%）。
- 做法：新增 --input-border / --input-border-hover 两个主题令牌（style.css 明暗两块各一份），theme.css 里 el-input/el-textarea/el-select 的描边、悬停、聚焦全部改读令牌；原生 .field input/select、.field-inline input、.filter-wrap select、.chat-input textarea 同步对齐。顺手修了一个真 bug：GET / 之前没有 Cache-Control，浏览器启发式缓存旧入口 HTML 后会引用已被构建清掉的旧 hash 产物（表现为「改了样式看不到/界面缺一块」），现在入口与 style.css 一样永远 no-cache——若仍见旧样式请 Ctrl+F5 强刷一次。
- 文件：web/static/style.css、frontend/src/styles/theme.css、web/server.py
- 影响：样式刷新页面即生效；server.py 的缓存头改动需重启后端。回归：tests/check_vue_all.py 14 个用例非零退出 0 个；明暗双主题输入框/聚焦态/弹窗/问答/需求页实机截图核实（_tmp_shots/in2_*.png、chk_*.png）。

## 2026-09-29 12:20 · 修复 · 最后 4 个原生下拉迁到 el-select；el-select 宽度契约（选中值不再被裁）
- 内容：长任务作业的「技术栈 / 只看 / 发给」与缺陷页的「筛选」4 个原生 <select> 全部换成 el-select（至此应用里不再有原生下拉，CsSelect.vue 死代码一并删除）；修掉 el-select 选中值不显示的宽度问题——顶栏风格选择器被压到 40px（只剩半个字）、表单里的下拉没有宽度契约。
- 做法：el-option 全部补 data-value 供用例确定性选值；#team-filter 改 :model-value + @update:model-value；宽度契约三条——.field-inline .el-select（170-240px 弹性）、.filter-wrap .el-select（150px）、顶栏 .top-actions > .el-select.style-picker（98px，**必须抬权重到 0-3-0**：style.css 在 element-plus.css 之前加载，Element 基础规则 .el-select{width:var(--el-select-width)}（默认100%）同为 0-1-0 但靠后，同权重写 width 会被盖掉，这是这次最贵的坑）；.field/.field-inline 的原生 input 规则补 :not(.el-select__input) 防止「框里套框」复发（el-select 内层也有原生 input 且 id 绑在它上面）。
- 文件：frontend/src/views/TeamPane.vue、DefectPane.vue、web/static/style.css、tests/ui_select.py（新增 el_select_values 助手）、tests/check_vue_defect_ui.py、tests/check_vue_team_ui.py、删 frontend/src/components/CsSelect.vue
- 影响：刷新页面即生效。回归：check_vue_all.py 14 个用例非零退出 0 个；技术栈下拉选值回显、风格选择器 98px、筛选联动（applied→空态→回全部）实机探针核实。
## 2026-09-30 09:35 · 修复 · 问答 repo_grep 大仓静默截断：只找到 $t() 引用、找不到语言包定义（类问题修复）
- 内容：真实案例——用户让问答改一条 i18n 文案，AI 断言「全仓只有 3 处引用、没有定义」，实际定义在语言包目录里的某个 `<模块>.zh-CN.ts`（另两份 zh-TW/en-US 也要一起改）。根因：目标仓 8000+ 个文件，语言包文件排在 `git ls-files` 序的 6000 截断线之后，而 `RepoReader.grep()` 在第 6000 个文件处静默截断——模型拿到的是「文件列表前缀的命中」却当成了全仓结论。按类问题修，不只补这一个 case。
- 做法：① 引擎层——`repo_grep` 优先走 `git grep -nI --untracked`（无扫描上限、跳二进制、遵守 .gitignore，正则先试 -P 再试 -E，均不兼容或非 git 仓才退 Python 兜底扫描；glob 转 pathspec：`.ts`→`*.ts`、`src/**`→`:(glob)src/**`，命令加 `-c core.quotePath=false` 防中文路径转义）；② 诚实化——Python 兜底截断时必须报「仓库共 N 个文件、只覆盖文件列表前缀、不要当成全仓结论」（上限提成常量 `GREP_SCAN_CAP`）；③ 提示词层——工具规则新增「找定义而不是只找到引用」一节：`$t('a.b.c')` 是引用，定义在 locales/i18n/lang 目录、点分 key 末段才是文件内字段名、多语言每份都要改；常量/配置同理；带截断提示的结果不得当全仓结论。
- 文件：scripts/chat.py（TOOL_SPECS、TOOL_RULES、GREP_SCAN_CAP、RepoReader._glob_pathspecs/_git_grep/_scan_grep/grep）、tests/check_chat.py（[3b] 节 9 条回归 + [6] 节提示词断言）
- 影响：需重启后端生效。真实仓验证：`grep personalizationSaved` 由 3 条（只有引用）变为 6 条（3 引用 + zh-CN/zh-TW/en-US 3 份定义）；glob 过滤、无命中、兜底截断提示均实测。回归：tests/check_chat.py 100/100。

## 2026-09-30 11:20 · 改进 · 问答页签：对话区吃满高度，产出物 / 使用说明改浮窗

- 内容：① 对话区不再下方留一大条空白——高度按视口算，窗口越高对话区越高（高分屏最多多出约 250px 可视区）；② 使用说明从常驻右栏搬进浮窗：标题栏多了「使用说明」按钮，点开是居中浮窗，关掉不占地方；③ 产出物同样改成右侧浮窗抽屉：标题栏「产出物」按钮带数量角标，点开从右侧滑入，卡片终于放得下了；④ 右栏取消后对话区变宽，会话历史仍可收起成一条竖排按钮；⑤ 标题栏常驻一句「只读仓库 · 改动要人工采纳才写入」，边界不再只藏在说明里。
- 做法：`.chat-grid` 从三栏收敛成两栏，高度由 `clamp(560px, calc(100vh - 250px), 980px)` 改为 `clamp(560px, calc(100vh - 174px), 2200px)`——174px 是在 1440x920 / 1920x1080 / 2560x1400 三档实测出来的固定占位（顶栏 76 + 页签条 41 + 留白 43），旧值的 250px 预留远超实际占位、980px 上限又卡住了高分屏。两个浮层都用 position:fixed 挂在问答页签内：页签切走时 el-tab-pane 本身 display:none，浮层跟着隐藏不会串页签；关着时用 display:none 而不是缩到屏幕外，免得隐藏文案混进页面可见文本；打开动效靠 CSS animation（display:none 切回可见会重新触发）。产出物面板新增 emptyHint 参数，其他页签的空态文案保持不变。
- 文件：frontend/src/views/ChatPane.vue、frontend/src/composables/useChatRails.js、frontend/src/components/ArtifactsPanel.vue、web/static/style.css、tests/check_vue_chat_ui.py（新增 6 条浮层断言）
- 影响：纯前端，刷新页面即生效。回归：check_vue_chat_ui.py 35 项全过（含浮层开关、Esc/点遮罩关闭、切页签不串），check_vue_shell_ui.py 全过；明暗双主题实机截图核实。

## 2026-09-30 11:40 · 修复 · 问答页占满一屏后不该能滚 + 左导航固定 + 浮窗留出内边距

- 内容：① 问答页「填满一屏」之后页面仍能往下滚，改成真正的一屏装下；② 侧边工作台布局里左侧菜单不再跟着页面滚走，吸顶停在顶栏下方；③ 产出物浮窗的内容不再贴着边框，留出统一内边距；④ 三种布局、多档窗口尺寸（含矮窗口与窄窗口）都验过，页面既不空留也不多滚动条。
- 做法：先做真实几何探针再定常量，别凭感觉调数字。滚动的真凶不是 `.chat-grid` 本身：右栏配置表单固有 2272px，作为 `.layout` 这一行 grid 的内容把行高顶到 2272，实测问答页 `docH` 恒为 2412、与视口高度无关（可滚 1012~1612px）；其次旧公式的 174px 只算到「网格底边贴视口底边」，漏了 body 的 48px 下留白，所以永远能再滚 48px。改法：把「一屏」的三段留白抽成 `--fit-chat` / `--fit-chat-side` / `--fit-col` 三个变量（在 1280x800 / 1440x920 / 1920x1080 / 2560x1400 四档实测完全一致），网格高度与右栏限高共用；右栏改成 `position: sticky` + 限高内滚（限高正好与网格底边对齐），`.layout-side` 的抽屉态补 `max-height: none` 免得被截短；左导航吸顶从 `top: 20px` 改成 88px（顶栏 76 + 呼吸 12）并限高，旧值会让导航滚上去躲进顶栏里；浮窗内边距加在 `.chat-drawer` 本体上，标题栏/分隔线/滚动条一起内缩。窄屏单列回退不再用 `height: auto`（否则窄窗口下方会白留一大条），改为单列 + `auto minmax(0,1fr)` 两行，仍走一屏公式。
- 文件：web/static/style.css、tests/check_vue_chat_ui.py（新增 7 条几何断言）
- 影响：纯前端，刷新页面即生效。回归：check_vue_chat_ui.py 42 项全过，check_vue_settings_ui.py 47/47、check_vue_tasks_ui.py 38/38、check_vue_stats_ui.py 与 check_vue_shell_ui.py 全过、check_layout_ui.py 12/12；实机量过三布局 × 六档视口 `overflow` 全为 0。注意：窗口极窄（<1100px）且用三栏经典布局时，右栏配置会折到主列下方，那种堆叠排版本来就是可滚的。

## 2026-09-30 14:25 · 优化 · 缺陷修复步骤条收进模块内；长任务作业 / 需求开发 / 接口联调 / 代码测试 / 扩展能力五个模块布局改版

- 内容：① 缺陷修复的五步流水线步骤条从「顶栏下方的整页横条」移进模块内部（`#pane-defect` 顶部），侧边工作台布局里左侧菜单不再被它压下去；② 需求开发、接口联调、代码测试三个页签从「单列铺满」改成宽屏两栏：大文本区（设计稿结构 / 接口文档 / 文件预览）占左、参数占右，预览区不再是空态时一条 40px 的深色细条；③ 长任务作业页从六个面板单列直落约 2270px 压到约 1670px——作业表单收成「左参数右任务描述」，工作项与实时时间线、人工介入与历史作业两两并排，看板四张角色卡从 3+1 排成整行四张；④ 扩展能力的「技能」与「MCP 服务」并排；⑤ 模块里的说明条从带框小卡片降级成左侧引线式脚注，浅色主题下说明文字改用 `--text-dim` 保证对比度。
- 做法：先用探针量几何再改，不凭手感。步骤条用 `DefectPane` 的具名插槽承载：`el-steps` 仍写在 `App.vue`（`id="stage-flow"` 字面量与 `.stage` 状态类都是界面用例的契约），`v-show` 留在 `el-steps` 自己身上——`check_vue_shell_ui` 读的就是它自身的 computed display，外面再包一层会让「非缺陷页签不显示流程条」失效。两栏布局按各页契约分两种实现：需求开发与长任务作业的 `.field` 必须是面板的**直接子元素**（`check_layout_ui` 的 `:scope > .panel > .field` 断言），所以给面板本体套 CSS Grid 并逐个子元素写死 `grid-area`（自动排布的游标从第 1 行开始扫，会把裸在外面的 `.field` 塞进标题行右侧的空格）；接口联调与代码测试没有这条约束，直接用包一层的 `.mod-main` / `.mod-side`。双栏默认走 `@media (min-width: 1200px)`，窄窗口落回单列。两栏顶端原本差 12px——紧跟 `.panel-head` 的子块被那条「相邻子块 12px」通配规则清成了 0 外边距，补回来时选择器要写到两级 id 才压得过它。看板网格 `auto-fit` 的最小宽从 290px 降到 200px：1130px 宽下原值只切 3 列，四张卡排成 3+1，降下来后空轨道被折叠、四张卡平分一行。
- 文件：frontend/src/App.vue、frontend/src/views/DefectPane.vue、ReqdevPane.vue、ApiDebugPane.vue、CodeTestPane.vue、TeamPane.vue、web/static/style.css、CHANGELOG.md
- 影响：纯前端，`web/static/style.css` 运行时直读（CSS 改动刷新即生效），Vue 模板改动用 `npm run build` 产出新产物。回归：`tests/check_vue_all.py` 14 个用例非零退出 0 个（含 LEGACY 的 `check_panel_fold` / `check_layout_ui`）；七档视口（1600/1400/1280/1200/1100/1024/900）页面与各 pane 横向溢出全为 0，双栏在 1200px 仍成立、1100px 及以下回落单列。

## 2026-09-30 15:10 · 改进 · 顶部导航布局：页签搬进顶栏（标题右侧），装不下时两端出箭头

- 内容：① 切到「顶部导航」时，页签不再单独占主列顶上的一行——搬进顶栏、紧贴「ONES 前端研发助手」右侧，主列直接从内容开始（白省一行约 56px 高度）；② 9 个页签在窄窗口装不下时改为横向滚动，两端浮出左右箭头，且只在真的还能往那个方向滚时才出现（停在最左就没有左箭头）；③ 切页签后活动页签会自动滚进可视区，不会被浮动箭头压住；④ 三栏经典与侧边工作台布局一个字没变。
- 做法：① 顶栏里那套页签是自己渲染的一组按钮，不是把 Element 的页签头搬上去（el-tabs 不提供头部插槽位置），点击仍走同一个 `switchTab`，`#tabs` / `#pane-*` / `window.switchTab` 三个既有契约原样保留；`top` 布局下只把主列的 `#tabs > .el-tabs__header` 藏掉——pane 内容在 `.el-tabs__content` 里，整表藏会把内容藏空（与 side 布局同一条注意）。② 箭头做成绝对定位的浮层、**不占布局宽度**：占位的话「箭头出现 → 条变窄 → 更该出现」会单向自锁，反向又在阈值附近反复翻，ResizeObserver 会被自己触发成死循环；浮层化之后显隐不改变任何盒模型，回路从根上没了。③ 溢出判定只用 `scrollWidth > clientWidth` 与 `scrollLeft` 的两端位置，滑动方向那一枚天然自动隐藏；切页签 / 换布局后等一次 `nextTick` 重量并把活动页签带回可视区（限方向内缩 30px 避开箭头）。④ 视觉沿用主列页签那一套「凹槽 + 浮起胶囊」与既有变量，没有另起配色；两端用容器伪元素做渐隐，被切掉的半个页签读起来是「后面还有」而不是「字被切了」。
- 文件：frontend/src/App.vue、web/static/style.css、tests/check_vue_topbar_tabs.py（新，28 项）、tests/check_vue_all.py（清单 +1）
- 影响：纯前端，`web/static/style.css` 运行时直读、Vue 模板改动用 `npm run build`（新产物 `app.DLANzzq3.js`）。回归：新增用例 28/28；`check_vue_shell_ui` / `check_vue_migration` / `check_vue_chat_ui`（含三布局「问答页一屏装下」）全过；1440 / 1760 / 1100 三档视口页面横向溢出均为 0；`check_vue_all.py` 执行清单由 14 条增至 15 条。

## 2026-09-30 16:40 · 改进 · 删掉三栏经典布局；问答与配置的高度改成「链式自适应」

- 内容：① 整体布局从三种减为两种——只留「侧边工作台」（新默认）与「顶部导航」，三栏经典连同它的常驻右栏、竖排展开条一起删除；配置栏在两种布局下统一成右侧抽屉（顶栏齿轮开合，遮罩点击与 Esc 都能关，从抽屉跳「配置」页签时自动收抽屉）。② 问答模块不再用写死的高度：占满主列剩余空间，视口多高就多高，矮到 360px 地板以下才整页滚。③ 配置模块跟其它模块一致——按内容自然流、整页滚动，不再有只有这一页才出现的内层滚动条。
- 做法：① 高度不再靠「100vh − 实测常量」。旧实现把顶栏/页签条/留白量成 `--fit-chat: 176px`、`--fit-chat-side: 121px`、`--fit-col: 108px` 三个常量去减，换布局就对不上——顶部导航把页签条藏了却仍按 176 减，实测问答网格下方白留 55px。改成一条真实的高度链：`#app`(flex 列, min-height 100vh) → `.topbar`(flex:none) → `main.layout`(flex:1, grid 行 1fr) → `.col-main`(行 1fr) → `#tabs` → `.el-tabs__content`(行 1fr) → `.tabpane.active` → 面板。两个坑必须记住：a) 轨道只写 `1fr`（= minmax(auto,1fr)）不能写 `minmax(0,1fr)`，auto 最小值才会把内容固有高度往上传、让长页面正常顶长出滚动条；b) Element 给 `.el-tabs__content` 自带的 `overflow:hidden` 会让自动最小尺寸归零、长内容直接被裁掉，必须显式改回 `visible`。另外 `.tabpane.active` 补 `align-content: start`，压住 grid 默认的 stretch——否则 pane 被拉到一屏高之后多余空间会摊给每条 auto 行，内容不长的模块里每张卡片都被拉高、中间全是空白。② 三栏的常驻右栏之所以要单独限高内滚，是因为它和问答网格必须底边对齐；抽屉不参与页面高度之后这组约束整体消失，三个常量和 `.col-side` 的 sticky 一起删。③ 窄屏（<1100）侧边导航收成顶部横排带并转 `static`：sticky 的活动范围是它自己的 grid 区域，行高 auto 时区域和自身一样高，吸了也挪不动。④ 两种布局都由自己的导航承担切页签，`.el-tabs__header` 恒为 `display:none`，但 DOM 保留——`#tabs` / `#pane-*` / `.el-tabs__item` 是一批界面用例的选择器契约。
- 文件：frontend/src/App.vue、frontend/src/composables/useLayout.js、useConfigDrawer.js（新，替代 useSidebar.js 已删）、frontend/src/views/SettingsPanel.vue、ConfigPane.vue、ChatPane.vue、web/static/style.css、tests/check_vue_chat_ui.py、check_vue_settings_ui.py、check_vue_shell_ui.py、check_vue_topbar_tabs.py
- 影响：纯前端，`npm run build` 后刷新即生效。老用户 localStorage 里存的 `ui-layout=tri` 会被识别为废弃值并回落到侧边工作台。回归：`check_vue_chat_ui` 全过（含两布局「一屏装下 + 网格占满剩余高度」与抽屉开合/内滚/Esc 四组新断言）、`check_vue_settings_ui` 56/56（含「配置面板内没有第二条滚动条」）、`check_vue_shell_ui` 15/15、`check_vue_topbar_tabs` 33/33；另用探针量过 7 档视口 × 2 布局 × 9 个模块：问答页 1280×800 至 2560×1400 页面溢出均为 0 且网格底边贴内容区底边，全模块无内容被裁、无横向溢出。

## 2026-09-30 17:13 · 修复 · 全模块响应式体检：双栏断点改按主列宽度判定等五项

- 内容：① 需求开发 / 接口联调 / 代码测试 / 长任务作业 / 扩展能力这五个模块的双栏，现在看的是**主列实际多宽**而不是屏幕多宽——1280 笔记本用侧边工作台时不再被劈成两个 ~480px 的窄栏，而是自动落回单列；② 问答与弹窗正文里的 markdown 表格有了自己的横向滚动容器，宽表不再把整条消息流撑出一条横向滚动条；③ 产出物详情弹窗宽度补齐（原来是 Element 默认的 50%，1600 视口只有 800px 看不了 diff），与另外四个弹窗同口径；④ 长任务角色卡的「职责」文案被两行截断后可以悬停读全文（原来没有任何找回途径）；⑤ 720 宽时缺陷修复筛选行溢出 5px、页面多一条横向滚动条，已消除。
- 做法：① 双栏阈值原来是 `@media (min-width: 1200px)`，但侧边工作台会先吃掉左导航 212 + 间距 18 + 页面留白 56 = 286px，按视口判定的话 1200~1460 这一段全都「断点说够宽、实际不够」。改成给 `.col-main` 加 `container-type: inline-size; container-name: main`，两处断点换成 `@container main (min-width: 1120px)`——侧边布局要视口 ≥1406 才双栏，顶部布局 ≥1176 即可。上容器查询前先实测确认过一件事：`contain: layout` 在 Chromium 下**不会**把 `position: fixed` 的后代改成元素内定位（问答页的产出物抽屉与遮罩仍以视口为基准，`right` 间距 28、遮罩宽 1440），否则这批浮层会全部错位——这条务必留意，换成 `contain: paint` 就会踩雷。② 表格滚动容器由 markdown 渲染器直接套一层 `.md-scroll`（`format.js` 手写的渲染器，不引第三方库），比 `table { display: block }` 稳——后者会让表格按可用宽度重新收缩，反而不溢出也不滚。消息流本身有 `overflow-wrap: anywhere` 兜着，真正会溢出的是没有这条规则的弹窗正文，一处改动两边都覆盖。③ 窄屏那条 `@media (max-width: 860px)` 只放宽「行内标签可折 + 长字段独占一行 + 输入框 min-width 归零」，不动 `.run-form` 已有的 flex-wrap。
- 文件：web/static/style.css、frontend/src/utils/format.js、frontend/src/components/ArtifactModal.vue、TeamAgentCard.vue、tests/check_layout_ui.py（+2 项双栏断点用例）、tests/check_vue_tasks_ui.py（+1 项弹窗宽度）、tests/_tmp_resp_audit.py（新，体检探针）
- 影响：纯前端，`npm run build` 后刷新即生效（新产物 `app.Dkpqied9.js`）。容器查询要求 Chrome 105+ / Safari 16+ / Firefox 110+，本项目跑在桌面浏览器与 Playwright Chromium 上，满足。回归：`check_vue_all.py` 15 个用例全过（`check_layout_ui` 由 12 项增至 14 项）；高度链探针 7 档视口 × 2 布局 × 9 模块仍 ALL-OK（问答页零溢出、无内容被裁）；响应式体检复量 6 档宽度 × 2 布局，横向溢出仅剩 0 处（此前 720 宽缺陷页 1 处）。

## 2026-09-30 17:33 · 修复 · 大屏下模块面板与产出物面板之间的大空洞（高度链过度生效）

- 内容：需求开发 / 接口联调 / 代码测试这类模块里，「表单面板」和下面的「产出物面板」之间空出一整块空白，屏幕越大越夸张——2560×1400 实测 603px、2000×890 实测 93px、1440×900 也有 103px，看上去就像模块内部间距失控。现在两块面板恒定 18px 相邻，多余空间留在页面最下方（与其它模块一致的自然流）。
- 做法：这是上一条「高度链」改造留下的副作用，根因两条，都得记住。① `.col-main` 的第一行写成了 `grid-template-rows: 1fr`，本意是让问答页吃满剩余高度，但它对**所有**页签生效——`#tabs` 被拉到整屏高，而产出物面板 `#artifact-panel` 在 `.col-main` 里是 `#tabs` 的**兄弟节点**（不是 pane 的后代），于是被推到那一行的最底部，中间全是 `#tabs` 自己的空高度。`.tabpane.active` 上的 `align-content: start` 只把空洞从「卡片之间」挪到「pane 内容下方」，并没有消掉它。改法是把「占满」变成显式名单：`tabs.js` 新增 `FILL_TABS = ['chat']`，App.vue 据此给 `.col-main` 挂 `pane-fill` 类；基础态干脆**不写** `grid-template-rows`（隐式行按内容高 + `align-content: start`），只有 `.pane-fill` 才给 `1fr`。② `#artifact-panel` 自带 `margin-top: 18px`，和 `.col-main` 的 `gap: 18px` 叠成 36px，去掉。
- 文件：frontend/src/components/tabs.js、frontend/src/App.vue、web/static/style.css、tests/check_layout_ui.py（+2 项：大屏无空洞、问答页仍占满）
- 影响：纯前端，`npm run build` 后刷新即生效（新产物 `app.BTnUuet0.js`）。⚠️ 以后再加「占满型」模块只要往 `FILL_TABS` 里加名字；反过来，任何给 `.col-main` / `#tabs` 整行加 `1fr` 的改动都会把这个空洞带回来，`check_layout_ui` 的那条断言就是拦这个的。回归：`check_vue_all.py` 15 个用例全过（`check_layout_ui` 由 14 项增至 16 项）；高度链探针 7 档视口 × 2 布局 × 9 模块仍 ALL-OK，问答页在 2560×1400 下依旧占满 1262px、页面零溢出。

## 2026-10-01 19:30 · 改进 · 六个任务模块改版：输入进右侧参数抽屉，主区只放过程与产物

- 内容：缺陷修复 / 长任务作业 / 需求开发 / 接口联调 / 代码测试 / 扩展能力这六个模块，主体内容改成只展示**大模型的处理过程与最终产物**（运行日志、设计稿结构、文件预览、子 Agent 看板、时间线、提案与产出物列表），一次性输入（工单范围、作业参数、Figma 链接与需求描述、接口文档、目标文件路径、技能与 MCP 表单）整体搬进右侧**参数抽屉**，主区顶部留一条「参数摘要 + 修改参数」入口。① 抽屉**默认打开**（第一次进模块时主区还没有产物，此时要填的就是参数），点「运行 / 生成 / 开始作业 / 拉取设计稿」后自动收起，让过程和产物占满整宽；② 摘要条把关键参数摊成 chip，没填的项起告警色，不开抽屉也能看清这次要跑什么、也看得出漏了什么；③ 长任务的「暂停 / 继续 / 重规划 / 跳过 / 终止」刻意留在主区（是对着看板用的运行中控制，不是输入参数），且空闲时整行隐藏；④ 扩展能力的两块列表成为主体，注册表单只在点「新增 / 编辑」时以抽屉出现。
- 做法：① 新增 `useModuleParams`（模块级单例）+ `ParamDrawer`（抽屉外壳）+ `ParamBar`（摘要条）三件套。抽屉 key 支持 `页签名` 或 `页签名:槽位`（扩展能力 = `extensions:skill` / `extensions:mcp`），**同页签内互斥**——它们占的是同一个右侧位置；外壳只按 `anyOpenFor(页签)` 判断要不要让位，一个页签里有几个抽屉、叫什么名字都不需要改外壳。② **抽屉默认打开，所以必须做成非模态**：模态浮层默认打开等于常年盖住半屏。宽屏下不铺遮罩，改由 `.col-main.params-open { padding-right: 436px }` 让出空间，过程与产物始终可见；视口 ≤1100px 让不出这 436px 才退回「遮罩 + 浮层」的模态形态（点遮罩可关）。③ 显隐走项目既有的 `.hidden` 契约而不是配置抽屉那套 `visibility + transform`：关着的抽屉不该留在可访问性树里抢 Tab 序，而打开时的滑入动画靠 `animation` 在 `display:none → 显示` 时天然重播，效果一样。④ 扩展能力沿用 `useExtensions` 里已有的 `skillFormVisible` / `mcpFormVisible` 作为唯一事实来源，加**双向 watcher** 与抽屉同步——只连单向会卡死：用户直接关抽屉时表单仍是 visible，下次点「新增」值没变化、watcher 不触发，抽屉再也打不开。⑤ 顺手修掉改版暴露的两处：主列被抽屉让位后窄了 436px，看板四张角色卡里的角色名被右侧阶段徽标挤成一字一行（「决/策/官」竖排），给 `.team-agent-name` 补 `flex: none` 并把让位责任交给可省略号截断的徽标；产出物空态与长任务空态里「填**左侧**信息点」的指路文案改成指向参数抽屉。⑥ 上一轮为「左输入 / 右参数」双栏写的那套样式（`#req-panel` / `#api-panel` / `#test-panel` / `#team-run-panel` 的 grid-area、`.mod-main` / `.mod-side` / `.grow-area` / `.team-params`）整体删除——输入不在主区了，留着就是没人认领的死样式；容器查询现在只服务长任务的 12 栏谱系与扩展能力的两块并排。
- 文件：frontend/src/composables/useModuleParams.js、frontend/src/components/ParamDrawer.vue、ParamBar.vue、frontend/src/views/{DefectPane,TeamPane,ReqdevPane,ApiDebugPane,CodeTestPane,ExtensionsPane}.vue、frontend/src/components/ArtifactsPanel.vue、web/static/style.css、tests/check_layout_ui.py、tests/check_vue_extensions_ui.py
- 影响：纯前端，`npm run build` 后刷新即生效（新产物 `app.Czx7_4X7.js`）。⚠️ 两个契约变了：① 保存/取消按钮从 `#skill-form` 内部搬进抽屉动作条，用例不再用 `#skill-form button.btn-primary` 这种结构选择器，改用新增的 `#btn-skill-save` / `#btn-mcp-save`；② 长任务的干预按钮组空闲时带 `.hidden`，用例要在跑起来之后才点它们。`#skill-form` / `#mcp-form` 的 `hidden` 类契约原样保留。回归：`check_vue_all.py` 15 个用例全过（`check_layout_ui` 新增「主区无输入字段 / 抽屉默认打开 / 让位 436px / 干预按钮留在主区且空闲隐藏」等 6 项，`check_vue_extensions_ui` 45/45）；探针实测 1440 / 2560 / 1000 三档宽度 × 六个模块：无横向溢出、无内容被裁，让位在宽屏 436px、≤1100 归 0 并出遮罩。

## 2026-10-08 16:00 · 新增 · 缺陷修复改成 agentic 闭环：补丁在仓库外的沙箱里真跑验收，读真实报错后自己改下一版

- 内容：缺陷修复不再是「捞六个文件窗口 → 让模型一次吐出补丁 → 跑一个和补丁无关的静态闸门」。现在修复阶段是一个闭环 agent：模型自己用 `repo_grep` / `repo_read` 查代码、交候选补丁，系统把补丁落到**仓库外的临时副本**里真跑验收命令（lint / tsc / 测试），把**真实输出**连同一份「相比基线转绿了哪些、新弄坏了哪些」回灌给它继续改，直到跑绿或认输。默认预算 8 轮 / 6 分钟，同一验证结果连续出现 3 次即判定不收敛、停止烧 token 转人工。提案里带完整修复轨迹（每轮的文件、退出码、输出原文），界面用四种结论徽标区分「沙箱已验证 / 全绿但基线本就绿 / 未经验证 / 未收敛」。安全契约不变：人工审批仍是唯一写仓库入口。
- 做法：① 新增 `scripts/sandbox.py`。后端两条：有 git 用 `git worktree add --detach` + 把**工作区未提交改动/未跟踪文件**覆盖上去（否则补丁的 SEARCH 基准不是用户当下看到的代码；未跟踪**目录** git 只报一条 `src/deep/`，要自己摊成文件），非 git 或建不出来时退回按 `git ls-files` 逐文件拷贝。`node_modules` 不拷，改链接（Windows 用 `mklink /J` junction，普通权限即可；链接失败要在说明里点明「缺依赖型失败与补丁无关」，否则模型会照着假报错去改代码）。命令执行两条硬规矩：白名单 + **输出重定向到临时文件而不是管道**（`capture_output=True` 超时只杀直接子进程，npm→node→tsc 的孙进程仍握着管道，`communicate` 永远等不到 EOF——这是本项目踩过的 80 分钟挂死）。超时杀整棵进程树。② 新增 `scripts/fix_agent.py`。工具协议沿用问答那套（中转站不一定支持原生 function calling），但**交补丁不走 JSON**——直接输出 SEARCH/REPLACE 块由 `patch_engine.parse_blocks` 识别，省掉让模型把代码转义进 JSON 这一步（`chat._as_tool_call` 的 3000 字符上限也撑不住真实补丁）。每轮验证结果压成「错误指纹」（ANSI 清掉、数字归一为 N、盘符统一），这是判断「卡在同一个错误上」的唯一依据；`max_stall` 到点即停。最终结论取**历史最好的一次**而不是最后一次：预算耗尽前跑绿过的补丁不能因为最后一轮更差就说成失败。③ 接线：`pipeline._process_one` 里定位阶段降级为「种子线索」（结论 + 嫌疑文件 + 未验证的候选补丁都进 prompt，但明确标注以模型自己查到的为准），页面截图与 console 报错**前置**到动补丁之前，成为循环唯一能拿到的运行时证据；`verifier.describe()` 新增多模态截图判读。④ 顺手修掉一个原先说不出口的问题：旧闸门的 layer-1 命令是 `cwd=目标仓库` 跑的，而补丁此时只在内存里——所谓「闸门通过」证明的是「仓库现状通过」，与这份补丁改了什么无关。现在拿得到沙箱结果时闸门直接采用沙箱（`gate.level = "sandbox"`），拿不到才退回旧路径。⑤ 沙箱不撒谎：建不出来 → `sandbox_unavailable`；没有可跑命令 → `unverified` 并去 `node_modules/.bin` 里找出可配的检查器写成建议（云枢那批没有 type-check/lint 脚本的多包仓就是这种情况，缺的只是把 `npx vue-tsc --noEmit` 填进 gate.commands）。
- 文件：scripts/sandbox.py、scripts/fix_agent.py（均新增）、scripts/pipeline.py、scripts/proposal.py、scripts/verifier.py、web/state.py、web/routers/{config,pipeline}.py、frontend/src/{utils/labels.js,utils/proposalRender.js,composables/useDefect.js,composables/useSettings.js,components/ProposalCard.vue,components/ProposalModal.vue,views/ConfigPane.vue}、web/static/style.css、config.yaml.example、README.md、tests/check_fix_agent.py（新增，11 组）
- 影响：需重启后端 + 刷新页面。① agentic 循环按工单计费，token 是原来的数倍（8 轮上限，跑绿即提前收口），配置 `agent.enabled: false` 可整体退回旧链路，Mock 模式下本来就不会进循环；② 提案 JSON 多了 `agent` 段（轨迹可能上百 KB），老提案没有该字段时界面显示「来自旧的一次成型链路」；③ 新增 `SANDBOX_DIR` / `AGENT_ENABLED` 环境变量，沙箱副本落在系统临时目录、跑完回收；④ 白名单额外拦掉解释器内联代码（`python -c` / `node -e`）——放行它等于白名单形同虚设。⚠️ 一个被集成用例抓到的真 bug 值得记住：`_try_patch` 原先漏了 `attempt["checks"] = checks` 这一行（现已回写），而单元用例当时全绿——断言都打在 `verification` 上，没人在 `checks` 上较真，于是回喂给模型的反馈照「没有可跑的验收命令」分支发了一句假提示、闸门也静默退回旧路径。第 11 组 pipeline 接线用例就是为堵这类「模块自己对了、接线接错」而加的。回归：`pytest` 安全子集 11/11（新增 `check_fix_agent`）；`frontend` eslint 0 error、`vite build` 通过。

## 2026-10-08 17:00 · 新增 · 复现环节：修代码之前先写用例跑红，`verified` 从此分三档证据强度

- 内容：上一条的「沙箱真跑」有个没说透的问题——`lint` / `tsc` 从红变绿证明的是「没改坏构建」，不是「这条缺陷修好了」。现在修复循环在动代码之前必须先交一个**针对工单现象的复现用例**：它被写进沙箱、在**未修复**的代码上跑一次，**必须红**；现在就绿会被打回重写（默认 2 次，仍复现不出就放弃该环节并在提案里如实写明）。判据成立后，每一轮补丁的验证都带上它一起跑，转绿才算最强的那一档。`verified` 现在标清来源：`repro-test`（单测从红转绿）> `repro-assert`（机械断言脚本从红转绿）> `gate-command`（只有验收命令从红转绿）。跑器探测顺序：配置的 `agent.repro.command` → package.json 测试脚本 → `node_modules/.bin` 里的 vitest/jest/mocha → 退化成可执行断言脚本。复现用例不进提案补丁（补丁引擎不支持新建文件），自动挂成 `type=repro` 的产出物，在「缺陷修复 → 复现用例」面板单独采纳；界面还新增复现用例原文、每一次运行的真实输出、以及证据强度提示。
- 做法：① 新增 `scripts/repro.py`：跑器探测、命令模板渲染、用例落点校验、以及**三态判定**——`red` / `green` / `broken`。`broken`（Cannot find module、No test files found、SyntaxError、npm ERR!、被白名单拒绝）不算红：一个 import 都失败的文件永远是红的，拿它当判据会得到「永远修不好」的假结论。② 两条硬闸门写在代码而不是提示词里：**现在就绿的用例必须打回**；**补丁里出现复现用例路径直接拒绝**（防「改温度计说退烧」，模型确实会为了拿绿去改用例）。基线折算时显式补 `repro=False`——用例是基线跑完之后才创建的，不补这一笔红→绿的比较会把它当成「基线就绿」，`fixed` 里永远不含它。③ 复现要占轮次，开启时 `max_rounds` 自动 +2，否则等于把修代码的机会全让给写用例。④ 产出物那条路：`ArtifactStore.create` 的 id 只精确到秒，两条工单同一秒各挂一份会**静默覆盖**（覆盖掉的是用户可能审了半天的一份文件正文），改成在类级锁内探测 + 加 `-2` 后缀避让；探测与写入必须同锁，分两步并发双方都挑中同一个 id。⑤ 重跑去重按「路径 + 正文」比对，只回看最近 200 份（`list` 已按新→旧排），别为了去重读遍全量。⑥ DefectPane 挂 `ArtifactsPanel(id-suffix="repro")` 并自己 `loadArtifacts('repro')`：App.vue 的全局面板按 `ARTIFACT_TAB_LABEL` 决定显隐，defect 页签不在表里，不自己拉就永远是空的。
- 文件：scripts/repro.py（新增）、scripts/fix_agent.py、scripts/pipeline.py、scripts/artifact.py、web/state.py、web/routers/config.py、frontend/src/{utils/proposalRender.js,composables/useSettings.js,views/ConfigPane.vue,views/DefectPane.vue}、config.yaml.example、ui_settings.example.json、README.md、tests/check_repro.py（新增，7 组）
- 影响：需重启后端 + 刷新页面。① 缺陷修复的 token 再涨一档（多用例那 1~2 轮）；`agent.repro: off` 可整体退回上一条的行为；② `artifacts/` 目录会开始收到 `type=repro` 的产出物，不采纳就不进仓库；③ `ArtifactStore.create` 的 id 规则变了（同秒冲突时带 `-2` 后缀），按 `<kind>-<时间戳>` 精确匹配 id 的脚本要注意；④ 云枢那批没有测试跑器的仓库会走「可执行断言脚本」退化路径，界面明确标成弱证据——它不是单测，别当单测信。⚠️ 复现命令走沙箱白名单：配置 `agent.repro.command` 时别写内联代码（`python -c` / `node -e` 一律被拒）。回归：`check_repro.py` 7 组全过、`check_fix_agent.py` 12 组全过（为保持轮次断言确定性，那批显式 `repro: off`）；`pytest` 安全子集全绿；`check_panel_fold` / `check_vue_defect_ui` / `check_vue_settings_ui` 全过（新面板插在提案与统计之间，四面板相对顺序不变）；eslint 0 error。

## 2026-10-08 17:40 · 新增 · 页面复验（在沙箱里起 dev server 看现象消失没有）+ 同类历史缺陷先例注入

- 内容：两条补齐「命令级证据 ≠ 修好了」的缺口。① **页面复验**：第一次拿到绿之后，循环会在**打了补丁的沙箱**里起一次 dev server（自动挑空闲端口，不抢用户自己开着的 3000/5173），按工单同一套复现操作再拍一张图，把修复前/修复后两张图一起交给模型判 `gone / same / unclear`，外加 console 报错的前后差集。判读 `same` 时这次的绿**不算收敛**——结论降级成新的 `symptom_persists`（徽标「命令全绿，但页面现象仍在」，标需人工），并把判读原文回喂给模型继续改，下一版必须重新复验（一条缺陷最多起 2 次服务）。服务起不来 / 白屏 / 缺后端接口 → 标 `unusable` 并写进提案说明，算证据缺席而不是通过。提案详情新增第三格截图（补丁后·沙箱里）与页面复验分区（起的命令、URL、判读依据、新增/消失的报错、服务日志尾部）。② **同类历史缺陷先例**：每次开工前按目录段/关键词/标题挑出最多 3 条历史提案注入，**连人工拒绝过的和本工单上一次的失败尝试一起给**，带当时结局与备注；注入了哪几条记进提案可追溯。知识卡片新增「修复循环结论」分区与 `fix_conclusion` / `evidence_via` / `human_decision` 三个 frontmatter 字段（`kb_version` 升到 3）。
- 做法：① `scripts/sandbox.py` 加 `spawn_server()`：与一次性 `run()` 的区别只有一件事——不等命令结束。日志同样写临时文件不走管道，环境变量给 `PORT`、命令行支持 `{port}` 占位（vite 用 `--port`、next 用 `-p`，与其猜不如让配置写明确），就绪靠轮询端口，进程提前退出就直接带退出码返回；`stop()` **等端口真的释放**才返回（不等会留下还在监听 127.0.0.1 的 dev server，也会让下一次复验抢到半死端口）。起服务同样过白名单，`python -c` / `node -e` 照样拒。`default_server_command()` 只认 vite/next/rsbuild/webpack/nuxt/react-scripts 这类能确定参数写法的技术栈，认不出就返回空 → 复验自动跳过，绝不瞎猜一个命令拿空白页当「修复后」。② 判读用 `verifier.judge_fix()`：两张图一起给，只许回答三种结论，并明写「白屏/看不出来必须 unclear 或 same」——视觉判读最容易产出的不是错判而是假自信。③ 复验次数用 `sandbox_server_max_checks`（默认 2）而不是「只跑一次」：只跑一次的话，一次误判就会永久压住后面真正修好的那一版；也不放开成每轮都跑，起一次 dev server 太贵。④ `scripts/precedents.py`：从 `proposals/*.json` 折出先例卡（当时改哪些文件、补丁原文、循环结论、人工结局与备注），按 mtime 回看最近 150 份；**结局与证据只能修饰一个已经非零的相关度**——第一版把它们当基础分加，结果「登录页图标错位」凭「被采纳过 +2」越过了门槛，被用例当场抓住。渲染封顶从最低分那条开始砍补丁正文（先例最值钱的是「当时的改法后来有没有被认」，diff 排第二）。⑤ 卡片只沉淀枚举值与计数，不搬模型散文：脱敏导出是按形状识别敏感串的（绝对路径、12 位混合 token、账号行…），往卡片里加大段自由文本等于给自检留一个静默漏洗的口子。
- 文件：scripts/sandbox.py（`ServerHandle` / `spawn_server` / `default_server_command` / `stop` 等端口释放）、scripts/fix_agent.py、scripts/pipeline.py、scripts/precedents.py（新增）、scripts/verifier.py（`judge_fix`）、scripts/kb.py、web/state.py、web/routers/config.py、frontend/src/{utils/labels.js,utils/proposalRender.js,composables/useSettings.js,views/ConfigPane.vue}、config.yaml.example、ui_settings.example.json、README.md、tests/check_repro.py（+4 组：页面复验四态、先例检索与封顶、起停与失败上报、pipeline 端到端）
- 影响：需重启后端 + 刷新页面。① token 与墙钟再涨（一次 dev server 启动最多 90s + 两次判读），不要页面复验就设 `sandbox_server: off`；② `agent.conclusion` 多了一个取值 `symptom_persists`（按未修好处理，走强制采纳通道需显式确认）；③ 知识卡片 frontmatter 新增三字段、正文多一节，老卡片是 `kb_version: 2` 且不会被回写，模式层重算后照常；④ 沙箱起服务要求仓库有可识别的 dev 脚本，云枢这类多包仓建议直接写 `sandbox_server_command: "pnpm --filter <子包> dev --port {port}"` + `sandbox_server_cwd`。⚠️ 沙箱页面复验只解决「能不能渲染」，不解决「后端数据从哪来」：内网应用要登录要接口，起得来但拿不到数据时会标 `unusable`，不会伪造成 `gone`。回归：`check_repro` 11 组、`check_fix_agent` 12 组、`pytest` 安全子集 13/13、`check_kb_patterns` 18/18、`check_kb_export` ALL PASS、`check_panel_fold` / `check_vue_defect_ui` / `check_vue_settings_ui` 全过、eslint 0 error、`vite build` 通过。

## 2026-10-08 18:10 · 修复 · 收掉两条 Vue 迁移遗留的空壳用例，断言搬进可直调的纯函数测试（顺带修好外链渲染）

- 内容：`tests/check_stages_ui.py` 与 `tests/check_kb_render.py` 是旧版原生界面时代的用例，靠 `page.evaluate()` 直调挂在 window 上的全局函数。Vue 收口时那层 debugBridge 被删，两条自此只报 `ReferenceError`，在仓库里躺了两个多月没人管——它们看着还"在"，实际什么也没守：「部分 invalid → warn、全 invalid → fail、拉取失败 → 后四步 off」这类分支判定，以及「代码块里的空行不能把 SEARCH/REPLACE 腰斩」这类渲染规则都随之失守。现在两条收掉，断言搬到 `frontend/tests/pure.test.mjs`（24 条，`npm test` 直调），并由 `tests/check_pure_js.py` 收进 pytest。顺带修掉一个用户可见的渲染缺陷：**知识卡片与问答正文里的 http(s) 外链以前根本点不动**，会原样显示成 `[文字](https://…)`。
- 做法：① 步骤条推导函数从 `useDefect.js` 抽到 `frontend/src/utils/stages.js`——它们本来就是纯函数，只是住在一个 import 了 vue 与 element-plus toast 的模块里，Node 直调会连带拉起整棵浏览器依赖树。`useDefect.js` 改成 import + 再 export（App.vue 与界面用例的取法不变）；`liveStage()` 里那份与 `stageAdvance()` 重复的推进逻辑合并成一份。⚠️ 写成 `export {…} from` 不产生本地绑定，本模块自己就调不到那几个函数（第一次改完 eslint 立刻报 `stagesRunning is not defined`）。② 空壳用例走系统回收站收掉，git 历史与回收站双通道可恢复。③ 包一层 Python 用例而不是让 pytest 直接收 .mjs：项目里 40 多个用例都是「脚本 + 退出码」的形状，照同一个形状进 suite 最省事；**缺 node 时判失败而不是退出码 2 当跳过**——静默不跑正是这两条当初烂掉的机制原因。另外断言「跑到的条数 ≥ 20」，防止有人把断言文件改空还全绿。④ 新写的渲染断言当场抓到外链那个缺陷：`renderMarkdown` 的链接正则字符类里没有 `:`，`https://` 永远匹配不上，注释写着「外链直接跳」是句空话；补上 `:` 与 `?=&%` 之后又发现整行是先 escapeHtml 再解析链接的，`&` 此时已成 `&amp;`，`;` 不在类里会让链接断在查询参数中间，一并补进字符类。转义在解析之前完成，所以引号与尖括号进不了 href，另加一条属性注入断言钉住这一点。
- 文件：frontend/src/utils/stages.js（新增）、frontend/src/composables/useDefect.js、frontend/src/utils/format.js、frontend/tests/pure.test.mjs（新增）、frontend/package.json（加 `npm test`）、tests/check_pure_js.py（新增）、tests/suite_pytest.py、tests/check_vue_all.py、tests/check_vue_defect_ui.py、tests/kb_fixture.py；收掉 tests/check_stages_ui.py、tests/check_kb_render.py
- 影响：纯前端与测试层，需 `npm run build` + 刷新页面。① 卡片/正文里的 http(s) 链接现在真的可点（外链新窗口）；② 链接字符类放宽后，「链接紧跟中文分号」这种极端写法可能把分号吃进 URL，只影响那条链接的跳转目标，不影响安全；③ 步骤条状态的单一事实来源变成 `utils/stages.js`，改状态取值要同步 style.css 的 `.stage.*` 类；④ pytest 安全子集多一条依赖 node 的用例（能构建前端就能跑）。回归：`pure.test.mjs` 24/24、`check_pure_js` 全过、`pytest` 14/14、`check_vue_all` 15 个 Playwright 用例全过、eslint 0 error、`vite build` 通过。

## 2026-10-08 18:30 · 修复 · `symptom_persists` 的提案以前闸门照判通过，采纳按钮直接可点

- 内容：上一条「页面复验」把结论降级成 `symptom_persists`（命令全绿但现象仍在），却漏了让它去影响闸门——这类提案仍停在 `pending`，「采纳」按钮亮着，只有点进去看轨迹才知道页面没过。而 README 与界面文案都写着「按未修好处理 / 走强制采纳需显式确认」，属于我自己把话说在前、代码没做到。现在这类提案落 `gate_failed`，不勾选风险确认后端直接拒。
- 做法：`pipeline._gate_of` 在拼沙箱闸门结果时，若 `agent.conclusion == "symptom_persists"` 就补一条失败项 `page-reverify`（`kind: "page"`，`output_tail` 放模型的判读原文，让「为什么没通过」在闸门区直接可见），而不是另开一套状态字段——审批矩阵、强制采纳勾选、角标口径全都自然复用。
- 文件：scripts/pipeline.py、README.md、tests/check_repro.py（第 12 组：闸门判未通过 / 提案落 gate_failed / 不勾风险后端拒且零写入 / 正常 verified 不被误伤）
- 影响：行为收紧——以前能直接点的「页面仍有现象」提案，现在要走强制采纳。回归：`check_repro` 12 组全过、`pytest` 14/14。

## 2026-10-09 09:30 · 新增 · 一键返工：自测「没修好」从此是下一次修复的硬判据，不是一条备注

- 内容：提案详情底部加「没修好，重修」按钮。选一个判据（现象完全没变 / 有变化但没修对 / 引出别的问题 / 环境或入口无法自测）+ 一句你实际看到的现象，后端按顺序做四件事：**撤销采纳**（若已采纳）→ 把反馈结构化记进提案（`rework.verdict/detail/note/at/undone`）→ 拒绝旧提案 → 带着这条反馈重跑该工单。重跑时它是**最高优先级判据**：复现用例必须能把反馈里描述的现象跑红，做不到就要在说明里写清卡在哪、需要什么信息，不许交一份「只让命令变绿」的补丁了事；旧版被拒的改法以「本工单上一次尝试」的身份进先例，明令不许重演。新提案记 `agent.rework_ref` 指回被返工的那一版，弹窗里有「人工返工判据」分区。
- 做法：① 判据做成枚举（`proposal.REWORK_VERDICTS`）而不是自由文本——这句话既进 prompt 当硬要求，又要参与返工率统计，前端下拉与它一一对应。② **顺序不能换**：先撤销采纳再重跑，否则新版补丁会叠在你已收进工作区的旧补丁上，SEARCH 基准就不是原始代码；撤销失败（漂移、分支不对、预检不过）就整体中止返工并返回 `need_undo_first`，宁可什么都不动，也不留「旧补丁还在、旧提案已拒」的半套状态。③ 重跑按**工单号回捞**最近一次返工（`pipeline.latest_rework`），而不是把参数从接口一路传进循环：命令行重跑、界面重跑、隔几天再跑，都会自动带上同一条反馈——返工记录不该只在点按钮那一次生效。④ 前端复用既有 `/api/run/stream`：返工端点只做「记账 + 撤销 + 拒绝」并立即返回，重跑由界面用现有流式通道发起，进度与实时日志全都照旧；流水线正在跑时不抢跑道（409），界面退回提示而不是排队。⑤ 顺带合并了三份重复的定位桩成 `stub_analyzer`（返工用例是第四个需要它的场景）。
- 文件：scripts/proposal.py（`REWORK_VERDICTS` / `rework_text`）、scripts/pipeline.py（`rework` / `latest_rework` / 注入返工反馈 / `_page_after_hook`）、scripts/fix_agent.py（返工判据段 + `rework_ref`）、web/routers/review.py（`POST /api/proposals/{pid}/rework`）、frontend/src/{composables/useProposalModal.js,components/ProposalModal.vue,utils/proposalRender.js}、README.md、tests/check_repro.py（第 13 组端到端返工）、tests/check_fix_agent.py（共享定位桩）
- 影响：需重启后端 + 刷新页面。① 新增的写盘动作只有「撤销采纳」这一步，且沿用撤销原有的全部前置检查（分支/漂移/预检）；② 旧提案被拒后仍完整留在 `proposals/` 与知识卡片里，返工率从此可统计；③ 「立刻带这条反馈重跑」默认勾选，会真实消耗模型额度，不想跑就在面板里取消勾选。回归：`check_repro` 13 组全过、`pure.test.mjs` 24/24、`pytest` 14/14、`check_vue_all` 15 个 Playwright 用例全过、eslint 0 error（62 条既有 warning 数不变）、`vite build` 通过。

## 2026-10-09 10:20 · 修复 · 首批真实工单暴露的四个坑：子包依赖没链上、推理截断没被认出、永久红基线让 verified 永不可达

- 内容：拿云枢 830-LUI 真实工单跑 agentic 闭环的第一批，一条都没"修好"——但原因全在管道，不在模型。四个都修了：① 沙箱只链了根 `node_modules`，`packages/*/node_modules` 全漏，`tsc` 报一片"找不到模块"，模型收到的是与补丁无关的假失败；② 中继把 `usage.completion_tokens_details` 抹平，推理模型烧光配额留下的空回答被诊断成"响应取值路径不对"，于是**加倍额度重试没触发**，整条工单白跑 600s；③ 结论只认「所有命令全绿」，而该仓 `tsconfig` 写了 `"types": ["jest"]` 却全仓没装 `@types/jest`，type-check 打什么补丁都是 rc=2 —— `verified` 在这类仓库里**永远不可达**；④ 上一版的 `_find_dep_dirs` 用 `glob('*/*/node_modules')`，会枚举 `node_modules/<每个包>/<每个包>` 几十万条目录项，慢且抛 OSError，而异常被 `except` 吞掉，表现就是"安静地少链依赖"。
- 做法：① 依赖目录扫描改成**逐层 scandir 且遇到依赖目录不下钻**（层数上限 3、每层 400 项），返回的必须是 `packages/admin/node_modules` 本身而不是父目录 —— 记成父目录会让链接步骤撞上 worktree 里已存在的源码目录（`dst.exists()` 为真）而静默跳过，这个二次 bug 是新写的 `[13]` 用例当场抓出来的。② 空回答的诊断尾巴改看两个更稳的信号：`choices[0].message` 里既无 `content` 也无 `reasoning_content`、或 `finish_reason=length`；尾巴必须带上 `_TRUNCATION_MARKERS` 的原话，否则 `ai_model` 的重试判据不匹配（有断言专门钉这条）。③ `conclusion_of` 多给一条出路：**无回归 + 复现判据从红转绿**即 verified，永久红项单列 `baseline_still_red` 且不算回归，反馈里明确告诉模型"别为了历史红项扩大改动"；没有复现判据时保持保守（不冒充 verified）。④ 该仓的 `always-fail` 场景做成用例第 [14] 组，锁住"命令从未变绿但结论可以是 verified"这条新语义。
- 文件：scripts/sandbox.py、scripts/ai_providers.py、scripts/ai_model.py（无改动，判据文本对齐）、scripts/fix_agent.py、README.md、tests/check_fix_agent.py（第 13 组）、tests/check_repro.py（第 14 组）
- 影响：需重启后端。① monorepo 的 type-check/lint 现在能真正解析到子包依赖，基线红项会显著变少；② 推理模型遇到配额烧在思考上会自动加倍重试一次（有界），不再整条白跑；③ **`verified` 的含义变了**：不再要求所有验收命令全绿，而是「不新增失败 + 复现判据转绿」，`baseline_still_red` 在提案里可见 —— 读结论时 `verified_via` 比 `verified` 这个词更重要；④ 建议顺手把基线修绿（该仓 `yarn add -D @types/jest`），type-check 就能从"永久红"变成真防线。回归：`check_fix_agent` 13 组、`check_repro` 14 组、`pytest` 14/14 全过。

## 2026-10-09 11:20 · 新增 · 后端归因成一等结论 + 契约护栏：不许拿容错代码代替查证，接口真相只读可探

- 内容：回答"会不会把后端缺陷也当前端问题硬修"——**会的**，首批真实工单里已经出现三种：① 把筛选项字段名改成推断出来的 `modelType`，并用交叉类型断言绕开 typings 不一致；② 详情接口结构与列表不一致，于是写归一化兼容层，`non_frontend` 却标成 False；③ 自己承认"沙箱内没有接口响应样本，无法确认字段"，然后把 `list/rows/items/data` 全列进候选。现在新增三个一等结论：`backend_issue`（有可核查证据，不产补丁）、`backend_issue_unverified`（拿不出证据，不能当定论）、`adapted_pending_backend`（前端兼容已跑绿、等上游契约，撤点写在 cleanup）。两条硬拦写在代码里：改请求契约必须有仓库内旁证、一次新增 ≥3 个响应字段读取必须有接口真相或引用；`as any` / `@ts-ignore` / 交叉断言会被列进提案「契约核查」给审批人看。另有只读 `api_probe`（只 GET/HEAD、只白名单主机、只回字段名与类型）与「一键回写 ONES 工单评论」的交接出口。
- 做法：① **引用会真去读那一行**：`repo_read` 把"文件不存在/越界/空文件"也当作文本返回（那是给模型看的友好提示），核查时不按前缀判无效，随手编个路径就能给"后端归因"盖章"有据"。② 旁证判定排除本次被改动的文件本身——只在自己改的文件里出现的字段名，正是"凭语义推断"的定义。③ 拦"全都兼容一遍"要按**点链整条**抓（`response.data.list` 得拿到 `list`；只匹配紧邻一个点会漏，于是最该拦的行为反而放行），同时把 `data`/`body` 这类**信封词**与数组方法一起排掉，否则"补两处 content/records"的正常改动会凑够 3 个被误拦——误拦的代价是模型学会绕检查，比漏拦更贵。④ 只认**赋值**：`_MEMBER_WRITE_RE` 原先连 `data.list` 这种读也算改契约，收窄成 `=(?!=|>)` / `+=` / `-=`。⑤ 跑绿后若这版动了契约面，循环**多花一轮专门问归因**，让"该后端改"和"前端先兼容"都有地方放，不再被挤进 `give_up` 那个筐。⑥ 探测只回字段名与类型，响应体不落盘、不进提案、不进卡片；交接评论同样只带结构与引用，必须显式 `confirm`、同一提案只发一次——这是全链路唯一写到目标仓库之外系统的动作。⑦ `adapted` 的结论映射要挪到 `best` 覆盖之后，否则会被打回 verified。
- 文件：scripts/apicontract.py（新增）、scripts/fix_agent.py、scripts/pipeline.py、scripts/proposal.py、web/routers/{review,config}.py、web/state.py、frontend/src/{utils/labels.js,utils/proposalRender.js,composables/useProposalModal.js,composables/useSettings.js,components/ProposalModal.vue,views/ConfigPane.vue}、config.yaml.example、ui_settings.example.json、README.md、tests/check_apicontract.py（新增 6 组）、tests/suite_pytest.py
- 影响：需重启后端 + 刷新页面。① `agent.conclusion` 多三个取值；② 拦下时按"当轮未构建"反馈，模型可能多耗 1~2 轮去拿证据；③ 默认 `api_probe: auto`，但没填被测应用地址就完全不发请求，介意可显式设 `off`；④ 回写工单评论是真写到 ONES，界面必须显式确认，同一提案只发一次。回归：`check_apicontract` 6 组、`check_fix_agent` 13 组、`check_repro` 14 组、`pytest` 安全子集 16/16、`check_panel_fold` / `check_kb_patterns` 18/18 / `check_vue_defect_ui` 全过、eslint 0 error、`vite build` 通过。

## 2026-10-09 12:00 · 重构 · 清掉五个临时产物：扫描器转正成 tools/，用例改写副本挪出 tests/

- 内容：仓库根与 `tests/` 下长期躺着五个 `_tmp_*` / `_rewired_*` 文件，靠 gitignore 兜着，分不清哪个是在用的。分开处理：**推送载荷扫描器转正**为 `tools/prepush_scan.py`（可复用，加了参数与退出码）；一次性脱敏脚本 `_tmp_scrub.py`（改写已落地，且文件里存着真实工单号，绝不该进仓库）与三份迁移期副本收进回收站。另改一处根因：`check_vue_all.py` 每跑一次就会在 `tests/` 里生成一批 `_tmp_rewired_*.py` 改写副本，删了还会回来。
- 做法：① 扫描器带上了 ref 范围参数与 `--worktree`，命中即非零退出，可以直接挂 pre-push；顺手修了它一个误报 —— 盘符正则原先会把 `https://…` 后跟中文识别成 `D:/云枢/...` 那样的内部路径，现在要求排除 `://`。② `check_vue_all` 的改写副本不能扔进系统临时目录：这些脚本用 `Path(__file__).resolve().parents[1]` 反推仓库根、还要 `from temp_server import ...` 拿 tests/ 夹具，扔出去两条都断。改成落在 `ROOT/.scratch/`（parents[1] 恰好还是仓库根）并显式传 `PYTHONPATH`，`.gitignore` 收一条目录规则，比散在 `tests/` 里的五个文件干净。③ 五个文件走系统回收站（可恢复），其中 `_tmp_scrub.py` 里那两条真实工单号只存在于未跟踪文件与本地 `knowledge_base/`，都已在忽略清单内。
- 文件：tools/prepush_scan.py（转正）、tests/check_vue_all.py、.gitignore、README.md；收掉 `_tmp_prepush_scan.py`、`_tmp_scrub.py`、`tests/_rewired_check_panel_fold.py`、`tests/_tmp_rewired_check_panel_fold.py`、`tests/_tmp_rewired_check_layout_ui.py`
- 影响：`tests/` 从此不再产生改写副本；跑 `check_vue_all.py` 的中间文件在 `.scratch/`（已忽略）。`tools/prepush_scan.py` 是新增的推送前检查，建议推送前跑一次。回归：`pytest` 安全子集 16/16、`check_apicontract` 全过；扫描器对当前 `origin/main..HEAD` 的命中经确认均为合成测试值（已把测试里的假内网地址换成文档段 192.0.2.10，避免自造误报）。

## 2026-10-09 11:55 · 改进 · 流水线占用从裸布尔升级成带身份的租约：看得见是谁在跑，并且停得掉

- 内容：回答"提示『已有流水线在运行』却看不到是哪条、也关不掉"这个卡了很久的死局。现在运行面板多一条**运行占用条**，实时显示「谁占着槽位」（缺陷流水线 / 试运行 / 任务 / 长任务作业）、正在处理**哪条工单**（第 i/N 条 + 标题）、**当前阶段**在做什么、**来源**（界面点的还是外部脚本发的）、**已运行多久**；右侧配「停止」按钮，请求停止后再出「强制解除占用」。顶栏状态药丸同步改成以服务端占用为准，被占着时不再显示上一次运行的成功文案误导"可以再跑"。409 的正文从一句空话变成一句可行动的说明：`已有任务在运行——试运行（拉取 + AI 定位）、当前阶段 fetch、来源 label-check、已运行 3 秒。可在运行面板点「停止」，或「强制解除占用」后重试试运行。`
- 做法：① 占用标记从 `_RUN_STATE = {"running": False}` 换成带身份字段的**租约**，新增 `_acquire_run` / `_release_run` / `_run_progress` / `_run_snapshot` / `_request_run_cancel`。顺手修掉一个真并发洞：老写法 `if running: 409` 与 `running = True` 分作两步，`/api/tasks/run` 两步之间还夹着 MCP 握手，两个请求能双双通过。② `_acquire_run` 返回的是**这一次运行专属的 `threading.Event`**，取消信号跟着租约走而不是跟着全局标记走——否则「强制解除占用」后新起的运行会被上一条流水线的僵尸线程读到同一个已置起的事件，或者反过来被它清掉占用。释放与写进度都比对事件身份，僵尸线程的收尾与进度回写全部作废。③ 取消是**协作式**的：`pipeline.run` / `probe` 在工单边界、`FixAgent` 在轮次边界读信号（新增结论 `cancelled`，进 `NEEDS_HUMAN`），刻意不在模型调用与沙箱命令中途砍——那会留下半截沙箱和半截提案；要立刻腾槽位是「强制解除」的职责，两件事不混在一个按钮里。④ 长任务作业本来就有自己的终止总线，把租约的取消事件翻译成 `bus.request_stop()`，一个停止按钮管得住两条路。⑤ **非流式的 `/api/run` 以前完全不传 emit**，这才是"外部脚本跑批量、界面什么都不知道"的根因；现在无条件挂一层进度镜像，同步接口也全程可见。⑥ 前端新起 `useRunLease`（3 秒轮询 `/api/run/status`）而不是复用 `useHealth`：`/api/health` 每次都要跑 git 预检，拿它当轮询载体会把整页拖慢。
- 文件：web/state.py、web/streaming.py、web/routers/{pipeline,tasks,team,review}.py、web/urls.py、scripts/pipeline.py、scripts/fix_agent.py、frontend/src/{composables/useRunLease.js,components/RunLeaseBar.vue,views/DefectPane.vue,App.vue,api/client.js}（新增前两个）、tests/check_run_lease.py（新增）
- 影响：需重启后端 + 刷新页面。① 新增 `GET /api/run/status`、`POST /api/run/cancel`（`{"force": true}` 为强制解除），`/api/health` 保留 `running` 并新增 `run` 对象；`/api/run` 与 probe 的返回多一个 `stopped` 字段，批量脚本据此知道结果不是全集。② 请求体可选 `source` 字段自报家门，多个脚本并行排查时能分清是谁占的。③ 停止只保证"下一次不再开工"，当前那一单的模型调用与沙箱命令仍会跑完，最坏等一轮。回归：`check_run_lease` 端到端 3 轮全绿（含 8 线程并发抢槽、僵尸线程不清新占用、异常路径必释放）；`check_apicontract` / `check_fix_agent` / `check_repro` / `check_origin_guard` / `check_render_escape` / `check_pure_js` 全过，`vite build` 通过。真实验证：对真实 ONES + 真实模型发起试运行，占用条如实显示，点停止后槽位 0 秒释放、立刻能跑下一次，并顺手用「强制解除」收掉了一个跑挂 103 秒的孤儿试运行。

## 2026-10-09 12:05 · 修复 · 步骤条 active 态：去掉背景框，改成主色 + 呼吸灯

- 内容：正在执行的那一步以前是被一个圆角背景框"圈住"，看不出在跑。现在没有背景框了——该步的序号圈、标题走主色，圈外一圈光环做 1.6 秒呼吸（明暗 + 微缩放），一眼就是"这一步正在执行"。顺手把另外几态的颜色补齐：已完成转绿、闸门未过黄、失败红、不适用整步压暗，五种状态彼此都分得开。
- 做法：根因不是配色，是**一段静默失效两个月的死 CSS**。`.stage-num` / `.stage-name` / `.stage-desc` / `.stage-arrow` 这四个选择器写的是迁移前的原生步骤条 DOM，Vite+Vue 收口时那套 DOM 换成了 `<el-step>`，再没有任何地方产出这些类——于是真正表达"正在跑"的 `stage-pulse` 呼吸灯挂在 `.stage.active .stage-num` 上彻底不生效，只剩 `.stage.active` 那条背景框还在生效，看就成了"框住当前步"。修法是把状态色全部重写到 el-step 的真实结构（`.el-step__head` / `.el-step__title` / `.el-step__icon`）上并删掉死选择器；呼吸灯只动 `opacity` 与 `transform`（避开"同色不同 alpha"的插值脏边，也让主色跟着风格预设自动变），并按 `prefers-reduced-motion` 关掉。已完成的一步显式压回 `--success`：Element 默认 finish 与 process 都是主色，不分开就分不清"已经过了"和"正在跑"。
- 文件：web/static/style.css
- 影响：刷新页面即生效（style.css 不走 vite 构建）。与上一条「运行占用」同源的一处提醒：**状态类绑对了 DOM，不等于样式打得中**——`check_vue_defect_ui` 当初补的就是"stageStates 算出来却没绑到 #stage-flow"，这次是它的下半场：绑上了，但 CSS 选的是已经不存在的子元素。回归：`check_vue_shell_ui` / `check_vue_defect_ui` / `check_panel_fold` / `check_layout_ui` 19/19 全过；浏览器实机量过 active 根节点 `background: rgba(0,0,0,0)`、`box-shadow: none`、`animation: stage-breathe 1.6s`，且隔半个周期取两帧 `::after` 的 opacity 不同（0.588 → 0.771），证明确在动。

## 2026-10-09 14:15 · 改进 · 步骤条跟着服务端占用走：别人发起的运行也看得见进度

- 内容：外部脚本或另一个标签页跑批量时，运行占用条显示得明明白白，顶部步骤条却整排静止——看起来像"没在干活"。现在步骤条由服务端租约推导：`拉取` 呼吸 → 取到工单后 `定位` 呼吸 → 修复循环那几轮落在 `生成提案` → `闸门` → `沉淀`，试运行则后三步恒为不适用。别人跑完时列表会自己刷出来，不用手动点「刷新」。
- 做法：① 新增纯函数 `stagesFromLease(lease)`（`utils/stages.js`，可在 Node 直调断言）：租约只给"当前在哪个阶段"这一个快照，所以推导规则是"之前的步 done、当前步 active、之后 idle"，而不是事件流那种逐步 start/done。② 阶段名映射**另立一张表** `LEASE_STAGE_IDX`，不复用事件用的 `LIVE_STAGE_IDX`：那张表面向"事件推进"，没映射上的名字（`verify` / `repro` / `agent`）忽略即可，前后事件会自己补格；这张表面向"快照"，同样的名字若不归位，脚本跑到修复循环那 7 轮时步骤条会退回「定位」，正是要治的那个症状。③ 本标签页自己在跑时**绝不抢**：SSE 事件流比 3 秒快照细得多，用快照覆盖它是降级。④ 外部运行结束时退回空态而不是"五步全绿"——我们手里没有它的结果数据，画成完成就是撒谎。
- 文件：frontend/src/utils/stages.js、frontend/src/composables/useDefect.js、frontend/tests/pure.test.mjs
- 影响：刷新页面即生效（需先 `npm run build`）。回归：`pure.test.mjs` 新增 6 组断言（快照推导、取证环节归位、没映射的名字不瞎猜、试运行后三步恒 off、空闲返回 null）共 29 项全过；`check_vue_defect_ui` / `check_vue_shell_ui` / `check_panel_fold` / `check_layout_ui` 全过。真实验证：脚本起一条 `/api/probe/stream`，浏览器什么都不点，步骤条 2 秒时 `['active','idle','off','off','off']`、16 秒时推进为 `['done','active','off','off','off']`，运行结束退回全 idle。

## 2026-10-09 14:18 · 修复 · 自检用例不再污染真实数据：check_live_stream 改走临时实例，并收掉历史残留与六个死壳

- 内容：`tests/check_live_stream.py` 原先硬编码打开发者正在用的 `127.0.0.1:8765`，两个后果都很疼——注入的合成工单（`STREAM-TEST-1` / `COMPAT-TEST-1`）会往真实 `proposals/` 与 `knowledge_base/` 落提案和卡片，跑一次积一份，混在待审批列表里分不清真假；而 SSE 客户端一旦被杀或脚本超时退出，服务端工作线程仍会把整条流水线跑完，期间所有端点 409，把别人正在用的槽位占死（本轮改造过程中它就真的占了一次）。现在 B/C/D 三段全部打在临时实例上，历史残留也清了：9 份合成提案 + 2 张合成知识卡收进回收站，知识库派生视图（`INDEX.md` / `_stats.json` / `_patterns/`）重建后从 18 张卡回到 16 张真卡，两条只由合成单撑起来的"模式"自动消失。另收掉 6 个 Vue 收口遗留的死壳用例。
- 做法：① 临时实例**透传真实 AI 配置与真实仓库路径**，否则 `ai_delta` 这条主线就测不到东西（mock 模式没有流式增量，空仓库没有可 grep 的关键词）；同时关掉 agentic 修复循环、清空闸门——本用例断言的是事件序列与契约字段，不是补丁对错，没必要为它花 8 分钟跑沙箱。② 补三条新断言：跑完占用标记自动释放、`/api/run` 返回 `stopped`、以及一条**反向对照**——真实 `proposals/` 里不许出现 `*TEST-*`（临时实例配置没生效就会红）。③ 那 6 个死壳（`check_pager` / `check_expand_modal` / `check_live_ui` / `check_kb_patterns_ui` / `check_changelog_ui` / `check_chat_ui`）直调 `proposalsCache` / `liveSetup` / `renderRunResults` 这类已不存在的 window 全局，一跑就 `ReferenceError`，属于"名字看着还像在守什么、实际没人跑"的那类文件；承接关系早就写在 `check_vue_all.py` 顶部的退役清单里，这次把 `check_pager` 也补进清单并在 `check_vue_defect_ui` 头部注明来源文件已收掉，免得后人按图找不到。
- 文件：tests/check_live_stream.py、tests/check_vue_all.py、tests/check_vue_defect_ui.py；收进回收站 `proposals/` 9 份 + `knowledge_base/` 2 张卡 + `tests/` 6 个死壳用例
- 影响：跑自检不会再需要"先等上一次测试跑完"，也不会再往真实数据里灌假工单。回归：`check_live_stream` 26 项全过（含真实网关流式冒烟 + 三条新断言）；`check_vue_all` 合计 15 个用例非零退出 0；`check_kb_patterns` 18/18、`check_run_lease`、`check_apicontract`、`check_fix_agent`、`check_repro`、`check_team` 48/0、`check_chat` 122/0、`check_origin_guard`、`check_render_escape`、`check_pure_js` 全过。

## 2026-10-09 14:54 · 新增 · agent 闭环视觉：browser_look 工具上线，模型能自己打开浏览器看页面了

- 内容：修复循环里的模型不再只有流水线开头那张二手截图——新增 `browser_look` 工具，agent 指定路径与操作（可选），系统在沙箱 dev server 上真实开一遍页面，截图作为图像回喂给循环里的模型自己判读，文本证据（页面文本采样、console 报错、动作留痕）直接进工具结果。`{"with_patch":"last"}` 会先把**上一份已构建的补丁**落进沙箱再看（看完自动还原），用于确认补丁的页面效果；不带它看到的是未打补丁的基线页面。这是对标 Trae「自己打开内置浏览器拿截图」的那块拼图。
- 做法：① `Sandbox.ensure_server` 常驻 dev server——页面复验与看页面共用一个句柄（原来每次现起现停，一次冷启动要几十秒），句柄失效（端口死了）自动重起，`close()` 统一停并等端口真释放（不停的话进程握着沙箱文件，Windows 上 rmtree 删不掉）。② FixAgent 新增 browser_look：次数预算 `agent.browser_looks`（默认 6，防把轮次烧在看页面上）；截图走 pending 队列**只随下一次模型调用走一次**（无论成败都清空，工具文本仍在上下文，想再看就重新调）；`with_patch=last` 复用最近一份构建过的补丁块。③ `pipeline._page_look_fn` 负责起服务/落补丁/还原：还原放 finally，补丁匹配不上时一个字都不落。④ 坑：提示词小节里有 JSON 花括号，`str.format` 会把它们当格式字段解析直接 KeyError——插值一律改 `replace`。测试全用「假 page_look_fn + 不可达端口」，Playwright 根本不被拉起，用例不依赖浏览器安装。
- 文件：scripts/sandbox.py、scripts/fix_agent.py、scripts/pipeline.py、tests/check_visual_loop.py
- 影响：需重启后端。`agent.sandbox_server=auto/on` 且仓库探得出 dev 命令时工具可用；配置 off 或探不出命令时工具对模型隐身，行为与原来完全一致。回归：`check_visual_loop` 新增 26 项全过（常驻服务复用/截图回喂后清空/预算拒绝/with_patch 还原保证/匹配不上零落盘）；`check_fix_agent`、`check_repro`、`check_verify_page`、`test_safety` 全过。

## 2026-10-09 15:10 · 改进 · 复刻失败如实回喂 + 判读三方对齐 + 像素一致护栏

- 内容：① 修复前截图的复刻动作没走成时（选择器点不中、路由推错），失败明细现在结构化进修复循环的种子，并明说「这张图的判读只能当线索」——原来模型拿到的是一份不知道自己残缺的现场转述，会把错页面的判读当结论。② 视觉判读升级为**三方对齐**：判读依据 = 工单现象描述 + 修复前图 + 修复后图，外加两侧 console 报错与复刻动作成败；`describe`/`judge_fix` 都支持附加工单自带截图。③ 新增**像素一致护栏**：判读模型说「现象消失」，但前后两张截图逐像素一致——画面没有任何变化就谈不上「现象消失」，强制降级 unclear，防止假自信把没修好的补丁抬进 verified（纯状态类修复在证据文本里留了出口）。
- 做法：① `pipeline._page_evidence` 把 `actions_log` 里的失败步折算成 `page.replay.failed_actions` 进种子，`fix_agent._seed_text` 渲染成「⚠ 复刻不完整」段；整页白屏/不可达也单独提醒。② `verifier.judge_fix` 签名加 `extra_images`（工单截图，上限 3 张），prompt 补现象描述（剥 HTML 截 300 字）与两侧失败动作；像素护栏内嵌在 judge_fix 里，用已有的 `compare()`（Pillow 逐像素 diff），Pillow 缺失时静默跳过不误伤。
- 文件：scripts/verifier.py、scripts/pipeline.py、scripts/fix_agent.py、tests/check_visual_loop.py
- 影响：需重启后端。回归：`check_visual_loop` 扩到 41 项全过（复刻失败进种子/完整复现不掺水/像素一致降级 gone/画面有变化时 gone 照常成立/现象描述与失败动作进 prompt/工单截图随判读送进模型）；`check_fix_agent`、`check_repro`、`check_verify_page`、`check_apicontract` 全过。

## 2026-10-09 15:35 · 新增 · 工单截图入口：ONES 附件里的现场图进种子与判读

- 内容：汇报人附在工单里的截图现在会自动拉取、落盘并参与判读——① 修复前判读时与复刻截图一起送给模型（汇报人拍的现场往往比复刻更接近现象）；② 复刻没拍到图（环境不可达/白屏/路由推错）时，仅用工单自带截图也要判一眼，并明说「这不是系统复刻的」；③ 修复后复验（judge_fix）同样带上工单截图做参照；④ 修复循环的种子里会列出工单截图清单，提示模型「判读时优先对照它」。提案 JSON 里**只存路径元数据**，base64 载荷只进模型调用——几 MB 的图存进提案是灾难。
- 做法：① `ones_fetcher.fetch_attachments` 走 best-effort 三红线：候选接口逐个试、任何失败吞掉并记 `last_attachment_note` 绝不抛异常打断主流程；只收图片；接口形状与部署相关，`ones.attachment_apis` / `ones.attachment_downloads`（分号分隔模板，占位 {base} {team} {uuid} {att}）可整体替换默认候选——ONES 各部署的附件 API 未逐一证实，默认候选按已验证通道的路径风格给出，部署不一致时改配置即可接上。② `pipeline._defect_images` 落盘到 `attachments/defect-<编号>/ticket-N.<ext>`（上限 3 张、单张 8MB），开关 `agent.ticket_images`（默认开）；`_payloads_of` 在复验时刻从落盘路径重建载荷。③ `verifier.describe_extra` 补上「仅工单截图」的判读入口。
- 文件：scripts/ones_fetcher.py、scripts/pipeline.py、scripts/verifier.py、scripts/fix_agent.py、tests/check_visual_loop.py
- 影响：需重启后端。附件接口候选若与部署不符，拉不到只是「无截图」并留下备注，配置模板可替换。回归：`check_visual_loop` 扩到 57 项全过（候选容错/图片过滤/配置模板替换/落盘与载荷/开关短路/元数据重建/种子提示/仅工单图判读）；`check_fix_agent`、`check_repro`、`check_verify_page`、`check_apicontract`、`test_safety`、`check_run_lease` 全过。

## 2026-10-09 16:40 · 改进 · 界面高级感改版：三栏工作台 + master-detail 审批 + ⌘K 键盘流转 + 运行态战场视图
- 内容：顶栏从 76px 两行收成 46px 单行，左侧 212px 分组导航换成 52px 图标栏，省出的宽度全还给内容。审提案不再「点卡片→开全屏弹窗→关→再点下一张」：队列在左、详情常驻右侧检视器，点行即换，采纳/拒绝/备注就地完成，右上角「放大」才升格成弹窗。⌘K 命令面板收拢导航、动作与最近工单，配 j/k 走队列、⌘ 采纳、⌫ 拒绝、⌃` 开合日志、数字键切模块。五步流程条收成顶部一条细轨。流水线跑起来时日志区自动切成 Boss 战场视图，跑完退回。九个页签共用的卡片、表格、徽标、弹窗、日志、气泡统一到同一套语言：实底 + 发丝线 + 平，悬停只亮描边。深浅两套同构，1366 / 1500 / 2560 三档 PC 视口重排而不是放大字号。
- 做法：设计令牌集中在 style.css 顶部一层，旧变量名全部保留、新增一组语义别名，改配色只改这一处；外壳覆盖放 frontend/src/styles/desk.css、基元覆盖放 primitives.css，靠 Vite 产出的 v2.*.css 在 style.css 之后加载赢过旧规则，两千多条既有规则一行没动。战场视图每个数字都挂真实信号：HP 是还没打通的阶段占比（active 不算打通）、目标与序号来自 defect 事件（为此把 runTarget 提到 useDefect 状态里，而不是让视图去正则解析日志文本）、护盾读闸门降级配置、施法条是大模型此刻的流式输出、播报原样复用日志行只按 kind 换图标不编伤害值；刻意没做「回合蓝条」，因为每轮实际用掉几轮没有流式计数可读，凭空画一条就是骗人。三处踩坑：el-steps 的 align-center 会给每步写内联 flex-basis 只能 !important 压；RunLog 组件的根是 .log-wrap 而 #run-log 是它里面的 pre，折叠选择器打错就完全无效；useHotkeys 写在 const activeTab 之前会撞 TDZ，表现是页面全白且控制台干净。快捷键给「焦点在输入框」开了豁免，否则在决策备注里打字会跳选中行、按回车会变成采纳。
- 文件：frontend/src/styles/desk.css、primitives.css、components/CommandPalette.vue、components/BattleView.vue、components/ProposalInspector.vue、components/ProposalCard.vue、composables/usePalette.js、useHotkeys.js、useProposalModal.js、useDefect.js、views/DefectPane.vue、App.vue、main.js、web/static/style.css
- 影响：刷新页面即生效，无需重启后端。选中态与快捷键是新增能力，旧操作路径全部保留。两处界面用例按新模型重写并保留原意图：面板间距断言改成按行分组再量（两列并排后按旧的「相邻两块」算法会算出负数假失败），点提案卡改成先验证进检视器、再验证「放大」开弹窗。顶栏高度断言从写死 76 改成读 --topbar-h 声明值。多栏总闸的容器查询阈值随外壳重推（图标栏让主列在同一视口下宽了约 160px，旧阈值会提前劈两栏）。check_vue_all 全套 15 个用例非零退出 0 个，eslint 0 error，九个页签深浅两套共 18 张真截图无报错。

## 2026-10-12 10:40 · 回退 · 移除 Boss 战场视图，游戏化整体下线
- 内容：运行中不再整屏接管成 Boss 战场，流水线全程回到控制台日志。上一条目里「日志区自动切成战场视图」一段随之作废，其余改版（三栏工作台、master-detail 审批、⌘K、统计页 KPI 卡）全部保留。
- 做法：`git revert` 两个提交（3a6bab9 整屏战场、f78cb11 第五梯队引入），前端源码与构建产物一并清干净。f78cb11 里顺带修的「阶段细轨 flex-wrap 折行吃掉主列」与游戏无关，单独保留：.stage-flow 仍是不换行 + 横向滚。运行目标（工单序号/标题）回到 pushLine 的临时参数，不再占用 useDefect 状态。
- 文件：frontend/src/components/BattleView.vue（删除）、frontend/src/styles/battle.css（删除）、App.vue、main.js、useDefect.js、DefectPane.vue、desk.css、primitives.css、web/static/vue/*（重新构建）
- 影响：刷新页面即生效，无需重启后端。运行中的等待体验回到日志视图；⌃` 日志开合快捷键不受影响。验收：前端构建零报错，check_vue_all 全套用例真跑通过，源码与产物均无战场残留。

## 2026-10-13 10:24 · 改进 · 界面沉浸驾驶舱改版：状态条外壳 + 缺陷页三列主舞台 + 全模块仪表化
- 内容：整个界面从「页签后台」改成「沉浸驾驶舱」。顶栏收成 34px 状态条（品牌 + 运行脉搏 + ⌘K + 时钟），左侧分组导航换成 46px 模块轨（活动项描边环、跑动模块亮状态灯）。缺陷修复页是主战场：三列布局——左列运行塔台（槽位租约卡常驻 + 本轮队列 + 待审提案）、中列主舞台（名牌行挂着当前工单/本轮 x/y/真实计时/运行三键，260px 大环 + 竖排五阶段卡，护盾与复现 chips，下方 AGENT 直播日志）、右列提案审判台（选中详情 + 今日裁决摘要常驻）。统计页 KPI 通栏 + 趋势主图占 C 位、构成右挂；长任务六面板重排「战场左、控制塔右」；问答 AI 回答升格仪表卡；配置区头机读小标 + 保存条吸底；需求/联调/测试主面板舞台光、预览区终端化；扩展双板并排。深浅两套主题保留，深色为默认驾驶舱色板（蓝黑底、指挥蓝 + 松石青强调）。
- 做法：方向稿先行定档（四版方向 + A 系列九屏全模块稿，`.scratch/ui-directions/`），确认后分六梯队落地、每梯队真跑 `check_vue_all` 再提交。契约零破坏是底线：el-tabs/#pane-*/#tab-*/window.switchTab/#stage-flow .stage 结构全保留——三列用 grid-template-areas 纯视觉重排，DOM 顺序一行不动（面板顺序与折叠记忆用例照常通过）；两条界面断言按新模型重写并保留原意图（面板顺序改 compareDocumentPosition 断 DOM 序、行间距改 computed gap——grid 跨行面板下 rect 相减必出负数假失败）。环形阶段盘 StageRing 只吃 stageStates 真实状态，取不到数的卡位（判读图数/先例数/返工轮数/限时预算）宁缺毋滥直接不上，环心显示真实 done/5 而非编的百分比。踩坑三枚：Element 给 el-steps 最后一步写内联 max-width:20%，竖排卡被挤成 50px 方块，!important 压掉；@container 三列断点被参数抽屉 436px 让位挤掉，defect 抽屉改默认收起、运行按钮从抽屉 footer 提进 ParamBar 动作插槽（settings 用例点不到 #btn-run 正是旧设计的现形）；tabs.js 新常量键名用 name 会撞页签顺序断言的正则，改 label。顺手修掉一个长期 flaky：chat「Enter 发送」fill 与 v-model 不同拍，等发送钮解禁再按键，连跑三遍全绿。
- 文件：web/static/style.css（深色令牌层）、frontend/src/App.vue、styles/desk.css、components/StageRing.vue、ParamBar.vue、RunLeaseBar.vue、views/DefectPane.vue、composables/useDefect.js（currentTarget/startedAt）、tabs.js、useTheme.js、tests/check_vue_defect_ui.py、check_vue_chat_ui.py
- 影响：刷新页面即生效，无需重启后端。窄容器（<1360 或参数抽屉开着）自动降级两列，1440 视口布局与既有用例行为不变。运行态观感与空闲态差异大（环点亮/直播滚动/计时走字），方向稿画的是运行中的战场。提交链 a100451→f7bc841→3fb65b5→fb005bc→3b7108a→2cc58e5→364ee46→3f5b4ff→334e288→0ad3ae9。check_vue_all 全套 15 用例非零退出 0 个，eslint 0 error。
## 2026-10-13 15:50 · 改进 · 参数展示改版：摘要 chip + 浮层抽屉换成 schema 驱动的控件条 / 参数轨
- 内容：五个任务模块（缺陷修复 / 代码测试 / 接口联调 / 需求开发 / 长任务作业）的参数不再是「顶部一行摘要 chip + 点开的右侧浮层抽屉」。参数 ≤6 条且无长文本的（缺陷修复、代码测试）改成**就地控件条**：一格一个参数，标签在左值在右，点上去直接改，运行按钮就在同一行右端。参数多或含长文本的（接口联调、需求开发、长任务作业）改成**常驻参数轨**：它是这一屏布局的真实第二列（322px、自身内滚、窄屏降到主区下方），字段按 核心 / 常用 / 高级 折叠，每格带一行说明与「默认」角标，顶部标出「必填未填 N 项 / 已改 N 项」。四个病根一起消失：摘要与表单两份信息合成一份、改参数从两下点击变一下、主列不再为浮层让出 436px（看板列数不随开合突变）、长表单不再一屏塞不下要滚。
- 做法：① 底座是新增的 `web/params_schema.py` —— 一个参数的 label / kind / hint / placeholder / min / max / step / unit / group / required / default / options / visible_when 在这里定义一次，`layout_of()` 按「字段数 + 有没有 rows>=8 的长文本」算出该用哪种形态（模块加参数会自动翻档，不是逐模块手挑），经 `GET /api/params/schema` 透出，响应同时带 `validate()` 结果。改版前这些字段散在 Vue 模板、composable 的 ref 初值、后端路由的 clamp 三处，这是「形态怎么改都不满意」的根因。② 前端渲染层 ParamField / ParamStrip / ParamRail / ParamLayout 按 kind 出控件，模板里不再手写「标签 + 输入框」。③ main.js 改成「先拉 schema 再挂载」，composable 的初值直接读 `schemaDefault(...)`；拉不到就停在错误页，不退化成手写兜底表单（表单骗人比表单不出来更难查）。④ DOM 契约全保：控件 id（#opt-limit / #team-title / #req-figma-mode / #api-doc / #test-file）、`.hidden` 显隐类、`.seg-btn[data-mode]` 一个都没改，用例只改了「先点修改参数」这类随抽屉消失的步骤。⑤ 两处联动坑：figmaMode 的 localStorage 落盘从 setter 挪到 `watch(figmaMode)`（渲染器直接写 ref，落盘必须跟着状态而不是跟着调用方）；useDefect 的模块级单例改惰性创建（模块求值发生在拉 schema 之前，那时只会拿到兜底值）。⑥ 角色格名字走 `optLabel` 解析器取后端 /api/team/roles，schema 的 label 只兜底。⑦ ParamBar 随形态退役（回收站可恢复），`.param-bar` / `.param-chip` 死样式一并清掉；ParamDrawer 只剩扩展能力的技能 / MCP 表单在用。
- 文件：web/params_schema.py、web/routers/params.py、web/server.py、web/static/style.css、frontend/src/components/ParamField.vue、ParamStrip.vue、ParamRail.vue、ParamLayout.vue、ParamBar.vue（删除）、styles/params.css、styles/desk.css、styles/primitives.css、composables/useParamSchema.js、useParamModel.js、useModuleParams.js、useDefect.js、useTasks.js、useTeam.js、views/DefectPane.vue、CodeTestPane.vue、ApiDebugPane.vue、ReqdevPane.vue、TeamPane.vue、components/ArtifactsPanel.vue、main.js、api/client.js、tests/check_params_schema.py、check_layout_ui.py、check_vue_tasks_ui.py、check_vue_team_ui.py、check_team_ui.py
- 影响：需重启后端（新增端点），前端已重新构建，刷新页面即生效。分档规则写在 schema 里，以后给某个模块加参数不用改界面代码。顺带修好一条自 348800b 起就静默失败的用例：check_render_escape 在抽屉默认收起后填不进 #test-file，参数常驻恢复通过。验收：npm run build 零报错、eslint 0 error、check_vue_all 全套 15 用例非零退出 0 个、check_params_schema 15 项全绿、1680x980 与 1280x900 两档实拍对账。提交链 4cd5bec→d1f14bb→本次收尾。

## 2026-10-14 11:10 · 修复 · 全量走查梯队一：顶栏仓库口径、缺陷页三列阈值、长任务跑动指示器
- 内容：演示前把九个页签 × 三档视口全量走查了一遍，先修三个「当场就会被看见」的问题。① 顶栏不再在仓库明明配好的情况下显示「仓库: 未配置」；② 缺陷修复页的三列驾驶舱在 1440 与 1366 视口下真正出来了（以前只有把窗口拉到 1500 以上才看得见，最常见的笔记本宽度整屏退化成两列）；③ 长任务作业跑动中，顶栏运行脉搏会亮并显示「长任务作业运行中」、左侧导航的长任务项亮紫灯——以前作业确实在跑（参数定格卡出来了、按钮禁了），顶栏却还写着「空闲 · 槽位可接单」，等于界面在撒谎。
- 做法：① `App.vue` 的 healthText 读的是 `h.repo_ok`，而 `/api/health` 的字段叫 `repo_exists`（`repo_ok` 只是 `web/urls.py:156` 里的局部变量名）——取到的一直是 undefined，所以永远走「未配置」分支。这是 Vue 迁移 5b35995 带进来的，改字段名并在注释里写清两个名字的区别。② 三列重排的阈值原写死 `@container main (min-width: 1360px)`，但查询容器不是视口而是 `div.col-main`（`style.css:349` 的 container-name: main），实测 1440 视口下它只有 1326px、1366 视口只有 1270px，差 34~90px 全都够不着。降到 1240 与全文件其余重排统一，两侧列宽同时改成 `minmax(252px,300px) / minmax(318px,372px)` 让窄容器自己收。③ 阈值一降，hero 那一列只剩 562~618px，而 `.dh-stage` 是三块 `flex: none` 的横排（150 + 26 + 环 260 + 26 + 248 = 710px 硬地板）——实拍立刻出现「数字卡被顶出面板左缘、五张阶段卡骑到右列审判台身上」。补一条 `1240~1445` 区间规则：阶段列表降到环下面、标题允许折行并用 `text-wrap: balance`（否则第二行孤零零一个「里」字）。④ 长任务指示器不亮的根因是 `useTeam()` 是工厂式（ref 全在函数体内 new），`App.vue:87` 拿到的 `running` 和 TeamPane 用的不是同一套，永远 false；`useDefect.js:470` 的注释里本来就记着这条教训，改成同样的模块级惰性单例即可（不能顶层 new：表单初值要读 /api/params/schema，而模块求值发生在 main.js 那次 await 之前）。⑤ 顺带把脉搏文案拆开——长任务走自己的线程池、不占流水线槽位，再写「槽位已占用」会让人对着「明明占用却能点运行」发懵。
- 文件：frontend/src/App.vue、frontend/src/composables/useTeam.js、frontend/src/styles/desk.css、tests/check_panel_fold.py、tests/check_vue_shell_ui.py
- 影响：刷新页面即生效，无需重启后端（构建产物不入库）。用例侧做了两件有意的改动：`check_panel_fold` 的「面板顺序」从量 `getBoundingClientRect().top` 改成量 DOM 下标——三列重排后塔台本来就和 hero 同高、审判台在右边，用 top 断言等于把版式钉死成单列，每次动驾驶舱都得来改测试，而用例真正要锁的是「面板没被搬乱」；同时新增两条护栏，一条断 1440 视口三列必须生效（防止阈值被改回去），一条断 hero 内容不越过审判台边界（防止 710px 硬地板回来）。`check_vue_shell_ui` 新增三条顶栏口径断言，拿真实渲染文案去对 `/api/health.repo_exists`——字段改名只改一边这种事，只有对文案才看得见。验收：check_panel_fold 全绿、check_vue_all 全套 15 用例非零退出 0 个、eslint 0 error、1366/1440/1536/1280 四档实拍对账（1280 仍按设计降级两列）。

## 2026-10-14 11:30 · 修复 · 全量走查梯队二：轨撑出的主列空洞、参数轨吸顶切头、配置页吸底条切字
- 内容：把整屏看才发现的四类版式硬伤一次收掉。① 需求开发与接口联调的主列，在参数轨撑高的那一行下面分别空着 425px 与 673px（1440 实拍），看着就是版式坏了——现在主区面板填满该行，空洞 0px；② 长任务页六面板「按体量」重新配对，左列是干活的（发起 → 子 Agent 看板 → 随时插手）、右列是看的（工作项清单 → 历史作业 → 实时时间线），同行最大差从 452px 收到 82px（2560 从 160px 收到 102px）；③ 参数轨 / 定格卡吸顶偏移让开顶栏——以前页面一滚，轨头「作业参数 · 必填未填 2 项」就被 34px 的顶栏切掉半截；④ 配置页吸底保存条从「渐隐半透明」改成不透明条 + 顶边发丝线，滚动时不再把下面那行小标切成上清晰下糊的半截；⑤ 问答页产出物浮层卡不再按 `bottom:28px` 两头钉死撑满整屏（一条产出物下面跟着 500 多像素空白），改成按内容长、到视口底为止自己滚（812px → 348px）。
- 做法：① 空洞的根因是 grid 一行的高度 = 行内最高那块，而轨带 `max-height` 撑到 780px。上一版为了躲「被拉长的面板中间空一块」把页签设成 `align-items:start`，结果只是把空洞从面板里挪到了面板外面。这次两头都做：面板 `align-self:stretch` 填满行，同时面板**内部的舞台区** `flex:1` 把多出来的高度吃掉——设计稿结构 / 接口文档本来就是越大越好读的终端块，多给的高度有去处。② 接口联调的主面板原先只有一行说明文字（673px 空洞就是这么来的），补一个 `#api-stage` 回显区：把贴进来的接口文档原文用 Vue 插值回显（不是 v-html，没有 XSS 面），与需求开发的 `#figma-tree`、代码测试的 `#test-preview` 同套契约（空态走 `:empty::before` + `data-placeholder`），标题行挂真实字符数。理由不是填装饰，是 294px 宽的轨里根本读不完一份 Swagger，能核对原文的地方本来就该在主列。③ 长任务改 `grid-template-areas` 的配对而不是改 DOM 顺序（`check_vue_team_ui` 用 compareDocumentPosition 锁源顺序，重排 areas 不碰它）；历史作业 / 时间线的封顶值按同行对象重算（500 / 400），并在容器 ≥1700 时把历史作业再收一档——宽屏下看板摊成一行四张会变矮，不跟着收就把同行吊出 160px。④ 顶栏高抽成 `--prail-stick-top: calc(var(--topbar-h) + 12px)`，轨与定格卡共用；轨的 `max-height` 跟着这个偏移算，保持原来的 780px 不意外变高（变高会挤掉 sticky 行程）。⑤ 踩到一条权衡：把死空间压掉之后页面变短，参数轨 sticky 的行程跟着从约 750px 缩到约 320px，滚到页签末尾时轨会跟着页面上移并从顶栏底下穿过去——这是 sticky 的正常行为（顶栏不透明），验收判据因此写成「行程内轨头必须完整落在顶栏下方」而不是「任何滚动位置都不许被遮」。
- 文件：frontend/src/styles/params.css、frontend/src/styles/desk.css、frontend/src/views/ApiDebugPane.vue、tests/check_layout_ui.py
- 影响：刷新页面即生效，无需重启后端。`check_layout_ui` 从 25 项加到 32 项，并把原来那条会放绿灯的空洞断言换掉：它写的是「`align-items:start` 就算通过」，而 start 恰恰是把空洞挪到面板外面的那个动作——判据改成量面板底边与轨底边的真实差值，另补舞台区高度、配对差、吸顶偏移、吸底条不透明度四条锁。验收：check_layout_ui 32/32、check_vue_all 全套 15 用例非零退出 0 个、eslint 0 error、1440/1366/2560 三档实拍对账（reqdev 与 apidebug 空洞实测 0px）。

## 2026-10-14 14:10 · 修复 · 全量走查梯队三：问答知识库链接断线、长任务收尾残留「执行中」、快捷键与可访问性细节
- 内容：把走查剩下的功能断线与细节一次收掉。① 问答答案正文里的知识库相对链接（`分类/缺陷.md`）点了真会打开知识卡弹窗了——以前 `ChatPane` 发出的 `open-kb-doc` 在 `App.vue` 里没人接，点击进了虚空，不报错、没反馈；② 长任务作业结束后，子 Agent 看板不再残留「编码工程师 实现 · 执行中」——根因在后端 `scripts/team_run.py`：coder / tester 是逐个工作项切 `working` 的，跑完没有任何一处把它们改成终态，store 里存的就是 working，前端如实显示，收尾统一由新增的 `_settle_agents()` 在 `run_finish` / `done` 事件**之前**落到 done / idle / error；③ 顶栏命令面板的键位提示跟平台走：Windows / Linux 显示 `Ctrl+K`，macOS 仍是 `⌘K`（功能上两个修饰键本来就都认，只是提示写死成了 Mac 字形，Windows 用户照着找不到那个键）；④ 浅色（黏土奶油底）下 10~11px 小字的对比度从约 2.0~3.3:1 补到 4.6~7.5:1——`--txt4 #a8afbc` 在 `#fdf6ee` 上原本基本读不出，参数轨的「核心 / 常用」分组、计数、定格卡角标全靠它；⑤ 提案卡、历史作业卡、产出物卡现在能用键盘打开（tabindex + role=button + Enter/Space，并有 `aria-label`），且焦点环真的可见；⑥ 黏土皮肤里 `.param-bar / .log-box / .run-log-box` 三个全仓 0 命中的死选择器换成活着的 `.pstrip / .prail / .plock`，新参数控件第一次吃到黏土圆角，同时 `.log` 只借圆角不借底色，运行日志保持终端深底。
- 做法：① `useKbModal` 早就导出了 `openDoc(rel)`（旧版 openKbDoc 的等价迁移，能路由 `_patterns/` 与普通卡片），缺的只是 `App.vue` 模板里那一个绑定——接上并用夹具知识库真点了一次 `UI/DEMO-1003.md` 验证弹窗确实打开。② 收口放在 store.finish 之前而不是之后：SSE 是按事件顺序渲染的，先收角色卡，前端就不会出现「面板头已结束 + 某人还在执行中」的自相矛盾画面；aborted 落 idle 而不是 error，因为「按人工指令停止」不是出错。③ 键位提示用 `navigator.userAgentData?.platform || navigator.platform || userAgent` 判 Mac，写成 `⌘K` / `Ctrl+K` 两种字面量（后者带连接号，前者不带——各自平台的书写惯例）。④ 皮肤换了底色就得负责把字色补回来：在 skin-clay 的浅色块里重定 `--txt4 / --muted / --txt3`，只动外观不动字号与结构。⑤ 焦点环这一步踩出一个**藏在皮肤层里的真回归**：全局焦点环原来用 box-shadow 画（desk.css:256），而 skin-clay 给 `.pcard` 写了自己的 box-shadow，同权重又更靠后——键盘 Tab 到提案卡上，环被黏土起鼓阴影整个顶掉，看不见。改成 `outline`（不被 box-shadow 竞争覆盖、不占布局），浅色下另给一圈深色描边。⑥ 顺带把梯队二为压空洞引入的页签级 `align-items: start` 摘掉、改回默认 stretch，面板内部用 flex 吃掉多余高度——这一改又带出两个必须写注释钉死的坑：**Grid 的 auto 行会被确定高度的容器压扁**（el-card 自带 overflow:hidden 使 min-height:auto 解析成 0，11 张历史卡实测被压成 26px 空壳，`align-content: start` 压不住，必须 `grid-auto-rows: max-content`），以及**折叠的面板必须摘掉 stretch**（否则「折叠后变矮」的断言会被同行高个子顶死）。
- 文件：frontend/src/App.vue、frontend/src/views/ApiDebugPane.vue（梯队二已含 #api-stage）、frontend/src/components/ProposalCard.vue、ArtifactsPanel.vue、frontend/src/views/TeamPane.vue、frontend/src/styles/desk.css、frontend/src/styles/skin-clay.css、scripts/team_run.py、tests/check_layout_ui.py
- 影响：前端刷新页面即生效；**长任务收口在后端，需重启服务**。check_layout_ui 从 32 项加到 33 项（新增「历史卡 / 角色卡保持内容高」的压扁回归锁）。查了但**没改**的两件事，免得后面重复排查：问答页「产出物浮层卡盖住输入区」是浮层抽屉的既有设计（改成一列是待办里的产品改动，不是缺陷修复，没动）；reqdev / apidebug / codetest / extensions / chat / config 的面板没有折叠按钮是内容形态决定的（有的页签只有一块面板，折起来等于把整页折没），stats 页「排行榜与最近调用可折叠、头图与趋势不可折叠」是有意的取舍。
- 验收：check_vue_all 全套 15 用例非零退出 0、check_layout_ui 33/33、pytest 安全子集 16 项全绿、eslint 0 error（65 条 warning 与改动前完全一致，全是既有的未用变量）；梯队三实测六组全过——Ctrl+K 提示、浅色对比度 4.6~7.5:1、参数轨黏土圆角 20px、键盘 Tab 停在提案卡且焦点环 2px 实线、夹具知识库链接点开弹窗、长任务结束后四个角色卡全部落在「已完成」且「运行中」徽标隐藏。

## 2026-10-14 15:40 · 新增 · 内嵌看稿：需求开发页长出「受控浏览器直播 + 点选读属性」，Figma 账号密码双保险
- 内容：需求开发页新增第三颗动作按钮「内嵌看稿」。点开后主区变成一个**受控浏览器的直播画面**：后端起 Playwright（持久 profile 与浏览器兜底通道同一个目录，之前人工登录过的 Figma 会话直接续用），页面截图流式推给前端，前端把指针 / 滚轮 / 键盘转发回去——看起来是内嵌网页，实际是"直播 + 遥控"。人机分工是 **agent 开路、人可接管**：打开时若落在登录页且配置了 Figma 账号密码就代填（配置页 Figma 接入卡新增「登录账号 / 登录密码」可选字段，本地存储、回显掩码），遇 SSO / 验证码直接在画面里人工操作，登录态存下来下次续用。开着「点选读属性」时，在画面里点一个节点，后端把点击转发给 Figma、再从右侧属性面板（普通 DOM）把宽高 / 填充 / 字体读出来，文本自动落到下方「设计稿结构」区，成为生成代码的输入依据之一。这是没有 Token 时的主力通道升级——原来"浏览器打开"只能抓一把 `innerText` 加一张整画布截图，而 Figma 画布是 WebGL、DOM 里几乎没字。
- 做法：① 为什么不是 iframe：figma.com 回 `X-Frame-Options: SAMEORIGIN`（实测响应头），任何第三方页面都嵌不进去，所以只能走远程预览。② 后端 `scripts/live_browser.py` + `web/routers/live.py`：单会话约束（文件锁写 PID，持有进程死了立即视为陈旧——演示时强杀服务不会再把下一个会话锁十分钟）、七个端点（start / status / frame / stream / input / inspect / stop），全部挂同源闸门。③ **线程模型是这一笔最大的坑**：Playwright 同步 API 绑定创建它的线程，greenlet 拒绝跨线程切换——"请求线程建会话 + 守护线程截帧"直接炸。改成单工作线程模型：所有 Playwright 调用（goto / 截帧 / 输入 / 读面板 / 关闭）都在 worker 线程执行，其余线程用 `_dispatch()` 投递闭包等结果；因此 start / input / inspect / stop 四个端点必须用 **sync def**（FastAPI 自动丢线程池），否则会卡死事件循环连 SSE 一起挂。④ 会话信息（url / 登录态）worker 线程写、HTTP 线程读，写入必须持锁——`dict(self.info)` 撞上 `update()` 会抛 "dictionary changed size during iteration"（实测 500）。⑤ 点击语义不拆 down/up：Playwright 的 `mouse.down()` + `up()` 分两次 HTTP 调用时偶发不产生 click 事件（实测三连点只中一次），原子化的 `kind:"click"` 稳定——普通点击等 pointerup 一发 click，位移超 4px 才升级成拖拽（先补 down 再 move、松开补 up）。⑥ 读面板不依赖 Figma 的内部类名（构建期哈希，版本一换就失效）：从视口最右竖条向上找 180~460px 宽的长条容器收 innerText，任何 Web 应用的右侧栏都能读。⑦ 前端 `LiveBrowserPanel.vue` + `useLiveBrowser.js`：坐标按 img 的等比缩放内容区换算（黑边不转发）；键盘只在面板聚焦后转发（Tab 用来离开）；停止会话不立刻 abort 帧流——服务端发完 status 就正常收尾，中途 abort 会抛 "BodyStreamBuffer was aborted" 的 pageerror（实测）。⑧ 登录代填沿用 verifier 的纪律：只在页面明确出现邮箱 + 密码两个输入框时才填，不猜登录页；SSO 场景代填不会命中，状态停在「登录页」等人工。
- 文件：scripts/live_browser.py（新增）、web/routers/live.py（新增）、web/server.py、web/state.py、web/routers/config.py、frontend/src/components/LiveBrowserPanel.vue（新增）、frontend/src/composables/useLiveBrowser.js（新增）、frontend/src/views/ReqdevPane.vue、frontend/src/composables/useTasks.js（appendFigmaInspection）、frontend/src/composables/useSettings.js、frontend/src/views/ConfigPane.vue、tests/check_live_browser.py（新增）
- 影响：需重启后端（新增端点），前端已重新构建，刷新页面即生效。取稿路线按定档是 **token 为主、点选读面板为嵌入面板的默认交互**：官方 REST 的结构化数据不可替代（图层树 / 节点 id / 精确尺寸），嵌入面板解决的是"没有 token 时至少能像人一样看稿、点节点拿属性"。已知边界：企业 SSO / 两步验证账号无法密码代填（人工登一次即可，登录态持久）；`screenshots/_figma_profile` 与浏览器兜底通道共用，同一时刻只能开一个会话。tests/check_live_browser.py 新增 13 项：API 链路 9 项（开会话 / 登录代填 / 帧流 JPEG / 未动不推帧 / 点击转发 / 点选读面板 / 会话互斥 / 停止复位 / 释放后再开）+ UI 链路 4 项（面板打开 / 点选读属性回到面板 / 停止复位 / 无 pageerror），全程打本地假站点（登录表单 + 属性面板），不依赖外网与真实凭据。验收：check_live_browser 13/13、check_vue_all 全套 15 用例非零退出 0、check_layout_ui 33/33、pytest 16 项全绿、eslint 0 error。

## 2026-10-16 09:55 · 新增 · 失败不再靠人肉复盘：提案失败归类器 + 合成工单跑道，顺手摘掉一道拦错人的闸门

- 内容：把"每来一条新工单就人肉排查一次"换成一套可复用的收敛机制。① 新增**失败归类器**：任何提案落盘后都能被判进某个已知类（路径打偏 / 工具误导 / 定位窗口不含真凶 / 轮次预算耗尽 / SEARCH 不逐字 / 补丁半截 / 门禁红 / 网关空返回 / 后端归因……），每条结论都带**证据（指回记录里的原始字段）+ 下一步动作 + 是否已有机制兜住**，并且只有**没见过的新类**才提醒人——老的类一律指向已经存在的护栏与用例。命令是 `python run.py --postmortem`（汇总）与 `--postmortem <提案ID>`（单条详查）。② 新增**合成工单跑道**：把线上撞见过的每一类失败固化成一条假工单（假 AI 脚本 + 临时仓库，不烧 token、几秒跑完），每条都断言"至少产出补丁或合法结论"，并做一次闭环自检——分类器里每个"需要动作的类"都必须有护栏或跑道兜住，否则直接算红。③ 修掉一类**拦错人的闸门**：闸门原先不看基线，补丁再正确也过不了那些"未打补丁时就是红的"检查（仓库自身缺 @types / lint 配置错），实测 41 份提案里 7 份是这样被挡下的——现在这类检查被摘出失败项、仍留在 checks 里标 `preexisting` 并在 notes 里点名，而**基线本来是绿的检查一律照拦**（不放水）。④ 补两处工具层的"方向感"：`repo_read/repo_list` 报路径不存在时，直接给出仓库里相近的真实路径；补丁打偏到不存在路径时把候选路径回喂给模型——工单里的路径过时（少一层 `runtime/` 之类）不再靠轮次去试。
- 做法：① 归类的判据全部写成对原始字段的显式检测（先看"已发生的事实"：补丁构建成功没、门禁红没红；再看模型行为），主类只留一个行动项、次要信号进 `also`；账本落在 `usage/failure_classes.json`（不入库），首次登记时会显式说明"本次所有类都算首次"，避免一上来就报一堆"新问题"。② 跑道的假工单全部走 `FakeAI` 脚本回放 + 临时 git 仓库，与 `check_fix_agent.py` 同一套隔离纪律：补丁只落沙箱，仓库一字节不动；跑道自己也抓出两处真问题——`.vue` 的半截改动在降级闸门下**只是被 skip、不判失败**（模板插值会误报，取舍保留），于是把这条从"静默"改成"notes 里点名该文件、并说明它没有任何硬校验兜住"。③ 闸门那一笔踩到一个典型的"看着安全其实拦错人"：`compare_with_baseline` 早就在 agent 循环里存在，但提案闸门另走一条路径、压根没读 `agent.baseline`，于是历史红项把正确补丁拦在 `gate_failed`，人只能勾"强制采纳"——现在把判定抽成 `gate.apply_baseline(checks, baseline)`，只摘"未打补丁就红"的，页面复验说"现象仍在"的那条仍然硬拦。
- 文件：scripts/postmortem.py（新增）、scripts/gate.py（apply_baseline + 降级提示点名）、scripts/pipeline.py（_gate_of 接基线）、run.py（--postmortem）、tests/check_postmortem.py（新增）、tests/check_gate_baseline.py（新增）、tests/ticket_battery.py（新增）、tests/suite_pytest.py（新增「失败收敛层」分组）
- 影响：`--postmortem` 与全部新用例纯离线，不需要 ONES / 模型 / 私有仓；pytest 安全子集多了 5 个用例（失败收敛层）。现有 42 份提案一次归类的结果是 **9 类**：定位窗口不含真凶 12、已采纳 8、门禁被历史红项拦下 7、可采纳补丁 5、网关空返回 4、人工否决 2、补丁半截 2、路径打偏 1、补丁引入新红 1——「机制已存在却仍高频」的类会被单独列出，那才是下一步该投的地方（目前是定位窗口 12 与门禁历史红项 7，后者本次已修）。新增/改动用例验收：check_postmortem 64/64、check_gate_baseline 15/15、ticket_battery 21/21、check_path_suggest 14/14、check_grep_glob 22/22、check_fix_agent 全绿、check_repro 全绿。


## 2026-10-16 14:40 · 修复 · 定位窗口真的能圈住真凶了：grep 提速 20 倍、路由不再丢目录名、两端同名实现按端侧选

- 内容：以工单 215890（「【迭代106】移动端定时任务编辑时，选不了模型」）为标本，把「定位窗口里没有真凶」这条最大头的失败（42 份提案里占 12 份）拆开修掉四层，另外顺手救回一条已经静默失效的最强信号。① **grep 提速约 20 倍并且不再丢词**：目标仓里 vendor 进来的 `packages/admin/public/monaco-editor-*/` 有 9MB 打包文件，每个关键词的 grep 都要整份读一遍（实测单次 7~10s），20 个关键词就是两三分钟，`schedule` 这种关键高频词还会直接撞 10s 超时被**静默**当成「没命中」丢掉——改成一次 grep 同时带多个 `-e`、并在扫描阶段用 `:(exclude)` 排掉 vendor/产物目录，实测 ≈160s → ≈7s；丢掉的词现在会写进提示词明说，不再蒙混。② **路由里的单词段是真目录钥匙**：工单正文除了标题只有那条 `…/mobile#/agent-workspace/schedule`，旧解析要求每个路由段至少两个 kebab 词，于是 `schedule` 被整条丢掉、只剩一个不存在的 `agent-workspace`；现在单词段（≥6 字符、非通用词）会留下，并额外补一份带斜杠的形态让下游目录判定能吃到。③ **同一个页面在仓里有两份实现时按端侧选**：桌面端那份往往**不带任何标记**，只靠名字根本区分不出，于是模型很可能照着桌面端代码写补丁；现在从工单标题/地址判端侧（移动端/桌面端，两边都提到就不偏），给同一端的实现加权，`repo_read` 点名同名文件时也按同一套规则裁决。④ **过时路径不再直接判死**：工单、先例卡片、模型回复里的路径都会过时（上游把模块挪进 `runtime/` 之后整条不再存在），旧行为只回一句「文件不存在」，模型拿着死路径反复试直到轮次耗尽（215890 烧掉 4 轮就是这么来的）；现在按「文件名 + 祖先目录重叠 + 端侧」找回真身，并在读取说明里**点名真实路径**（SEARCH 块必须写真路径）。⑤ **顺手救回「历史先例」信号**：先例记的是提案落盘当时的路径，上游一挪目录 `f in precedent` 永远为假——这套本该 +30 分的「最可信的修改点信号」一直在**静默失效**（日志里先例数非零、却一分都没生效），现在先例路径同样先映射回真实路径再用。⑥ **复现/验收路由不再验错页**：`…/mobile#/agent-workspace/schedule` 旧实现只取 `#/` 之后的部分，before/after 两张截图拍的都是**桌面端**同一个页面——那一页根本没有这个缺陷、两图必然一致，**补丁写对了也会被判成没修好**；现在入口段一起带上（`/mobile/#/…`），顺带把「工单只贴了一个完整 URL」的形态也救回来（以前会抽出空路由、退化成拍首页）。
- 做法：① grep 那一层是本次最大的发现：`_grep_hits()` 用 `-o` 只输出命中片段返查是哪个关键词命中的（模式按长度降序传，避免「read」抢在「readOnly」前把长词的命中吃掉），排除集合与既有的 `_THIRD_PARTY_RE` 同一套语义（`public/` / `node_modules` / `dist` / `*.min.js` / monaco / kindeditor…），只是把过滤从「拿到结果之后」提前到「根本不去读」；`_drop_high_freq_keywords`、`_scan_repo`、`_dir_entry_children` 三处逐词调用全部并成一次扫描，超时上限从 10s 提到 120s。② 路由单词段过「≥6 字符 + 非通用段 + 非模板噪音」三道门槛，`detail/list/login` 这类泛段不进（它们只会给一大批同名文件白加权重）。③ 端侧判定要求「哪边信号多才偏哪边」，描述里同时出现「移动端与桌面端」（对比类写法很常见）时返回空串——宁可不用这个信号也不能押错端；路径端侧标记按 `[-_.]` 分段整段比对（`mobilesale` 不算 `mobile`）。④ 挑不准时**不猜**：两端祖先重叠与端侧都平手就返回空串，交回上层如实报错——挑错同名实现比报「找不到」更坏。⑤ 踩到并修掉一个自己写的坑：`_read_one` 的大文件分支会把 note 整段丢掉，于是「原路径已过时、实际读的是 X」这句在超过 32KB 的文件上根本传不到模型面前。⑥ 回归用例改了两处**过时的断言**（不是放松）：`check_locate_regression` 里 `schedule-repeat.vue` 用的是上游挪目录前的旧路径，本机早已不存在（`ls` 确认），改成按真实路径断言、并额外留一条「旧路径也必须能自愈读到」；`check_side_stale` 里把「平手就不猜」的判据补成真正的平手（祖先重叠、端侧、长度全相同）。
- 文件：scripts/analyzer.py（_grep_hits/_grep_dropped/_side_hint_of/_side_of_path/_rank_key/_resolve_stale_file/_resolve_precedent/_route_to_dir_tokens）、scripts/verifier.py（route_for 入口段 + 完整 URL 路径）、tests/check_route_entry.py（新增）、tests/check_route_tokens.py（新增）、tests/check_side_stale.py（新增）、tests/check_locate_regression.py、tests/suite_pytest.py
- 影响：改动都在旁路定位/验收层，不碰目标仓库；改 analyzer 后长驻服务需重启。**实测验证**：用真实 215890 工单跑一遍定位，读取窗口从「全是无关的 mobile 组件」变成 `runtime/lui/mobile/pages/schedule/schedule-editor.vue`（真凶）**排第 1**、桌面端同名实现第 2、其余全是 `pages/schedule/` 下的文件，整个定位阶段耗时 ≈160s+ → **19s**（`check_locate_regression` 也从 6m40s 降到可接受）。新增/改动用例验收：check_route_entry 15/15、check_route_tokens 20/20、check_side_stale 29/29、check_locate_regression（需本机私有仓）真凶入窗 + 旧路径自愈两条由红转绿。

## 2026-10-16 15:55 · 修复 · 模型的动作被解析漏了：修复循环空转烧轮次，还会回一句不实的「你什么都没调用」

- 内容：拿真实工单 215890 端到端重放了一遍（用落盘的工单内容，不调 ONES），定位这一层确实好了——读取窗口第 1 名就是真凶 `runtime/lui/mobile/pages/schedule/schedule-editor.vue`，模型也真的读到了它；但修复循环仍然产不出补丁，而且原因**不是**模型不会修：7 轮里有 2 轮它明确写了 `{"action":"call",...}`（一轮还想同时读两个文件），系统却把这两轮记成「什么都没发生」，还回它一句**不实**的提示「你这条回复既没有调用工具，也没有给出 SEARCH/REPLACE 块」。轮次就这么白烧掉两轮，最后以「轮次已用尽」认输转人工。现在：正文结尾夹带的动作、一轮里的多个动作，全部按顺序执行（一轮最多 3 个，防它把回复写成工具清单）；真空转时的提示改成如实的「这条回复里我一个动作都没找到」，并给出正确的 JSON 形态示例。
- 做法：① 新增 `parse_embedded_actions()`：扫遍回复里每个 `{`，用 `raw_decode` 试解析，只认**已知工具名**的 `action=call`（`verdict` / `give_up` 不从正文里猜，那两个必须整条回复表意清楚），按出现顺序返回、同一条回复里重复的同一个动作去掉；`parse_embedded_action()` 保留为「取最后一个」的兼容入口。② 原先这段救援代码只挂在「回复里有**空** SEARCH/REPLACE 块」那条分支上，而更常见的形态是「正文在前、一个块都没有」——现在挪到主路径上：只要是已知工具调用就执行，判据与 `parse_one` 的顺序保持「有可用补丁块 → 交补丁；否则 → 执行动作；都没有 → 才算空转」。③ 一次执行多个动作会各记一条 `tool` 轨迹，超出上限时如实告诉模型「本轮只执行了前 3 个」。④ 失败归类器新增 `replies_ignored` 类：判据是对原始字段的显式检测（`trace` 里有 `kind=="noop"`，且同一轮 `reply.preview` 里含 `"action"`/`"tool"`），不靠措辞猜——「模型真的只写了散文」那种情况依旧归 `stall_or_budget`，不会被误报成解析问题。⑤ **顺手纠正一条我们自己写错的归因**：当天早些时候把「每次全树 grep 要 7~10s」记成了 vendor 的 monaco 拖累，据此把「排除 vendor 目录」当成提速手段写进了 README 与注释。二次实测（交替 A/B 各 3 次）证明这是错的：排掉 21MB 的 `packages/admin/public/` 后耗时**没有任何可测变化**（10760ms vs 10725ms），`packages/admin` 整个包单跑只要 1.1s；真正的开销是 8797 个文件逐个 open/read（D 盘裸读 3.4MB/s），提速 100% 来自「N 次扫描 → 1 次」。代码注释与 README 已按实测改写，并把这条教训一并留下。⑥ 定位阶段做了耗时剖析：236s 里 **165s 是一次模型调用**（90KB 提示词 → 1.2KB 回复），greps 合计 66s——下次再想「优化定位」，先看这份账，别又去动 grep。
- 文件：scripts/fix_agent.py（parse_embedded_actions / MAX_ACTIONS_PER_REPLY / 主循环救援路径 / 空转提示）、scripts/postmortem.py（replies_ignored 类 + 检测器 + _ORDER）、scripts/analyzer.py（注释归因改写）、README.md、tests/check_fix_agent.py（[14]）、tests/ticket_battery.py（ticket_embedded_action 加形态② + COVERS 闭环）
- 影响：只动修复循环的解析与提示、以及失败归类，不碰目标仓库。回归：`check_fix_agent` 新增 [14] 节 11 项全过（含「一轮 4 个动作只执行 3 个」与「真空转才记 noop」）、`ticket_battery` 8 条跑道全绿、`check_postmortem` 通过；真实 215890 二次重放见当天的记忆日志。

## 2026-10-16 16:20 · 修复 · 推理模型把额度烧在「思考」上：单次调用不再能拖十几分钟，一次空返回也不再判死刑

- 内容：排查「流水线没报错、但十几分钟毫无进展」时，翻用量账本发现真正的元凶不是代码而是模型侧：`deepseek-flash` 的隐藏推理与正式回答**共享 max_tokens**，大上下文（定位窗口动辄几十 KB）会把 16000 额度整个烧在思考上，返回里 `content` 一个字都没有（`reasoning_tokens == max_tokens`）。当天实测**同一份提示词 5 次调用里 3 次是空返回**，一次真实调用最长 243s。旧行为有两处把这件事放大：① 流式读取没有**总时长**上限（`iter_lines` 的超时只管「两个 chunk 之间」，推理模型完全可以每 30s 吐一个思考 token 把总时长拖到十几分钟），而修复循环的 deadline 只在**轮次边界**检查，拦不住；② 修复循环只要一次模型调用失败就 `break` 整个循环，把「运气差」记成「模型修不了」，工单直接转人工。
- 做法：① 流式读取加**单次调用总时长上限** `max(ai.timeout*2, 240)`（环境变量 `AI_CALL_CAP_SECONDS` 可覆盖），超时主动 `close()` 并抛 `AIError(kind="timeout")`；刻意**不**把它归进「推理截断」签名，避免被自动翻倍重试又烧一遍。② 修复循环改成按**连续失败**计数（`DEFAULT_MAX_MODEL_FAILURES = 3`，中间任何一次成功即清零）：失败的那一轮重试一次，并把实情如实告诉模型（「这一轮模型调用失败，不是你的问题」）；连败到上限才收工，且说明写成「连续 N 轮模型未返回任何内容」而不是含糊的「没补丁」，让归类器能把它归到 `ai_unavailable`。③ 顺带用账本核实了「推理截断自动翻倍重试」到底值不值：**12 次 attempt=2 里成功 11 次**，所以翻倍重试保留不动（唯一失败的一次就是当天 locate_retry 的 32k 也烧光）。
- 文件：scripts/ai_providers.py（总时长上限 + `kind="timeout"`）、scripts/fix_agent.py（max_model_failures / 每轮重试 / notes 措辞）、tests/check_ai_call_cap.py（新增 9 项）、tests/suite_pytest.py（并入 convergence 组）
- 影响：只动模型调用层与修复循环，不碰目标仓库。回归：`check_ai_call_cap` 9/9、`check_fix_agent` 全绿。用户侧建议同步记进文档：如果你们用的就是推理模型，**换成非推理模型比调大 max_tokens 有效得多**（实测 16k → 32k 两次都被烧光），调大 `ai.timeout` 则是把上面那个总时长上限一起放宽。

## 2026-10-16 16:35 · 修复 · 真凶就在模型自己点名的那个文件里，却被「提示名额」截掉了——顺带把「轮次」当资源管起来

- 内容：用真实工单 215890 做端到端重放（不调 ONES），跑完拿到一条**完全说得通**的失败，而它跟之前两次的判断都不一样。定位阶段的模型其实**已经找到真凶**了：它在说明里写明「调度编辑器本身不存在能导致『选不了模型』的差异点，缺陷只可能落在移动端 Composer（cloudpivot-ai/chat/chat-kit/components/composer/mobile/index.vue）内部」，连这个文件是 718 行、脚本段在 281-718 都点到了。但读取窗口里**一个 chat/composer 文件都没有**，全是 `lui/**/schedule/*.vue`；修复 agent 只能靠 `repo_grep` 重新把它捞回来，读到第 280 行时 7 轮预算耗尽，最后一轮又被规则禁止调用工具，于是认输转人工。也就是说：**模型把答案写在明面上了，是流水线没接住**。
- 做法：① 根因是 `_model_hints` 的两段正则**顺序**：正则 1 匹配「不带扩展名的路径」（`…/composer/mobile/index`），正则 2 才匹配「带扩展名的完整路径」（`…/index.vue`），而旧代码把正则 1 的结果**整体串在**正则 2 之前，末尾又是 `[:8]` 截断 —— 只要不带扩展名的候选攒够 8 条，**带扩展名的完整路径一条都留不下**。而恰恰只有这一档会走 `_resolve_file_hint` **强制开窗**（不参与得分排序，真改动点排到窗口外也照样进）。现在把文件提示排到最前，并让同路径的「去扩展名孪生」给别的目录线索让位。实测：同一份说明文本，旧口径抽出 `点名文件 -`（一个都没有），新口径第一个就是 `cloudpivot-ai/chat/chat-kit/components/composer/mobile/index.vue`，并且能解析到仓库真身 `packages/cloudpivot-ai/chat/chat-kit/components/composer/mobile/index.vue`（718 行，确实存在）。② 顺带把**轮次**当资源管：提示词里点明「**每一次你的回复都算一轮**（查代码也算）」、「查代码时一轮可以给 1~3 个动作，要同时看 3 个文件就一轮一起给」、「一旦确定某文件是案发现场，`repo_read` 只给 path（不给 end）就一次读到文件尾」，并在**倒数第二轮**明确预告「下一轮就是最后一轮、不能再调工具」——直接治「7 轮里 5 轮各只读一个文件」这种把预算花光的查法。③ 归类器新增 `rounds_starved` 类，把「**缺预算**」和「模型不会修 / 原地打转」分开：判据全用显式字段（`conclusion` 是没收口类 + `attempts` 为空 + `rounds >= max_rounds` + `trace` 里 ≥3 次工具执行），`stall_counts` 已到上限的一律让位给 `stall_or_budget`，并逐条给了反例用例，宁可少报也不误诊。
- 文件：scripts/analyzer.py（`_model_hints` 文件提示置顶 + 孪生让位）、scripts/fix_agent.py（READ_RULES / 工具说明 / 轮次说明 / 倒数第二轮提醒 / `_patch_attempts`）、scripts/postmortem.py（`rounds_starved` 类 + 检测器 + `_ORDER`）、README.md、tests/check_locate_regression3.py（新增 [4] 三判断）、tests/check_fix_agent.py（[16] 九项）、tests/check_postmortem.py（[8] 九项）、tests/ticket_battery.py（COVERS 闭环）、tests/suite_pytest.py
- 影响：只影响定位的「提示开窗」与修复循环的提示词，不碰目标仓库。回归：`check_locate_regression3` 9/9、`check_fix_agent` 全绿（含 [16]：**3 轮预算＝2 轮查代码 + 1 轮交补丁，照样产出 verified 补丁**）、`check_postmortem` 86/86、`ticket_battery` 跑道全绿且闭环自检通过。留一句给下次：`check_postmortem` 现在把最新两份 215890 提案归到 `locate_miss`（真凶不在窗口）并附带 `rounds_starved`——本条修的是后半段（窗口现在接得住模型点名的文件），**前半段（启发式打分没把 composer 排进窗口）仍然值得再投**。

## 2026-10-16 17:05 · 修复 · 二次定位算出来的新窗口被整批扔了：说明里点名 composer，窗口里全是 schedule

- 内容：接着上一条继续查 —— 把「文件提示排最前」修完、单测也绿了之后，我拿**落盘的那段回答**离线重跑整条定位链路（真仓库、真 git grep、只有模型是桩），结果真凶**仍然不在窗口里**。也就是说上一条只修好了前半段。继续往下挖发现：二次定位（重试）算出的新窗口 `snippets2` 只在「**重试拿到了补丁**」时才提交，重试没补丁就整批丢弃、只留下第一轮的窗口。可「模型说『我得先看到那个文件才能对症下药』」**正是触发重试的理由**，这一路才是常态——于是记录自相矛盾：说明里写着「缺陷只可能落在移动端 Composer（…/chat/chat-kit/components/composer/mobile/index.vue）」，窗口里却全是 `lui/**/schedule/*`，一个 chat/composer 文件都没有；修复 agent 拿不到文件只能自己 grep 重找，读到一半轮次耗尽、认输转人工（这就是 215890 的实际死法）。
- 做法：把「窗口」和「补丁」拆成两件事——补丁是这一轮的**产出**，窗口是真金白银查出来的**信息**，不能因为没产出就把信息也扔了。重试的 else 分支现在**无条件采纳** `snippets2` / `meta2` / `fresh`（第一轮的结论字段优先级不变，仍然让第二轮更新的结论覆盖）。
- 文件：scripts/analyzer.py（二次定位 else 分支提交窗口）、README.md、tests/check_locate_regression3.py（新增 [6] 端到端两条判断）
- 影响：只影响定位阶段的窗口组成。验收方式是**离线重放**（`.scratch/replay_locate_offline.py`，喂落盘回答，不花 token）：改前 `read_files` 6 个全是 `schedule/*`、真凶不在其中；改后真凶 `packages/cloudpivot-ai/chat/chat-kit/components/composer/mobile/index.vue` 及其三个兄弟（`composer.mixin.ts`、`composer/index.vue`、`composer-mobile-toolbar.vue`）都进了 `read_files`——正是模型在说明里说它需要的 `ComposerMobileToolbar` 那一块。新增用例 [6] 用真仓库 + 桩模型跑**完整 `analyze()`**（只断言提示抽取是不够的，死因在后半段）。

## 2026-10-16 17:40 · 修复 · 拿到真凶还不够：模型要的「隔壁那两个文件」也得一起进窗口

- 内容：改完上面两条之后拿真实网关又重放了一趟 215890，**同一份工单三次重放、三个完全不同的死法**，这一趟暴露的是第三层。前两层确实好了：定位 554s → **306s**，单轮从 20~243s 降到 ~34s，7 轮里模型发了 **12 次工具调用（改前 6 次）**——「一轮给 1~3 个动作」的提示词真的生效了；`read_files` 的第一名就是真凶 `packages/cloudpivot-ai/chat/chat-kit/components/composer/mobile/index.vue`（改前**根本不在窗口里**）。新的失败方式其实更"高级"：模型读完主文件后给出结论「`openModelPanel` / `selectMobileModel` / `<ComposerMobileModelPanel>` 三处全是转发逻辑，缺陷取决于**三份未被提供的文件**」，并明确拒绝按其自身规则交出猜测补丁（它还举例说明：给 schedule-editor 调 `popupZIndex` 极可能无效，因为 composer 内的默认值 2000 本就更高）。而那三份文件，全部是**我们刚刚强制开窗的那个文件的隔壁邻居**。
- 做法：① **邻居扩散开窗**：模型点名某个文件后，把它的**同目录 + 上一级目录**里的相关文件也开进窗口（上一级必须给——同一功能模块常拆成 `mobile/` + 上一级的 `xxx.mixin.ts`）。走的是同一套关键词命中排序（`_dir_entry_children`，新增纯函数 `_sibling_dirs` 算目录），且**只吃剩余预算**、不计入「点名文件」的措辞。② 点名文件的开窗上限 **2 → 3**：模型这次按完整路径一次点名了三份文件并明说「取决于三份」，只开 2 个就一定少一份，而它已经指得很准了（总量仍由 `max_files + 4` 兜住）。
- 文件：scripts/analyzer.py（`_sibling_dirs` + 邻居扩散 + 上限 2→3）、tests/check_locate_regression3.py（[4] 新增 2 条纯函数断言）
- 影响：只影响定位窗口组成。**离线验收**（`.scratch/replay_locate_offline.py` 喂落盘回答、真仓库、桩模型）改后 `read_files` = 真凶 `composer/mobile/index.vue` + `composer/composer.mixin.ts` + `composer/index.vue` + `composer/mobile/composer-mobile-toolbar.vue` + 6 个 `schedule/*`——**正是模型点名的「三份未被提供的文件」**，修复 agent 不必再花轮次自己找。⚠ 这一趟还量到一件事：第 7 轮（最后一轮）时墙钟**还剩 684s**、轮次已用尽——**轮次预算**仍然是绑定约束，要更多轮就去 配置→修复策略→轮次预算 调大，不是改代码。

## 2026-10-19 15:20 · 重构 · 「需求开发」拆成两个模块：设计稿转代码只是其中一条路

- 内容：原来的「需求开发」页签其实只做一件事——Figma 设计稿还原成代码；但真实需求里很多时候根本没有设计稿：改接口字段、改数据映射、改一段逻辑，都不需要新页面。这次把它拆开：① 原页签改名为「Figma 转代码」（只看设计稿与生成参数）；② 新增「需求开发」页签，输入需求文档/需求原文，产出**分诊结论**——变更类型（新增页面 / 页面改造 / 仅接口数据 / 逻辑重构 / 混合）、要不要设计稿、影响哪些文件（带「改/增/删」与理由）、能确定的改动直接给可采纳补丁；③ 判「需要设计稿」时给出给设计看的需求说明，并可**一键把需求原文带到 Figma 转代码页**（预填需求描述）；判「只改接口」时给「去接口联调」入口。
- 做法：① 后端新增 `req` 任务类型（`run_req`）：提示词把「判定口径」写死在服务端（`CHANGE_TYPES`），模型漏字段时显示「未判定」而不是猜一个错类型；`new_page` 强制 `needs_design=true`，避免模型一句 false 抹掉必要环节。② 仓库信息只发「目录 + 文件数」的压缩索引（8000+ 文件的全量路径既贵又稀释需求原文），返回的影响面路径**逐条对着仓库校验**：同名文件唯一时自动改正并标「路径已校正」，找不到就标「仓库里没有」，不把过时路径当结论。③ 前端 `#pane-req` 走同一条 `ParamLayout`（6 条参数含 rows=10 长文本 → 常驻参数轨）、同一份产出物与采纳链路；主区是「需求原文回显 + 分诊卡 + 下一步」。④ 交接走模块级单例 `useReqHandoff`，用掉即清，避免下次切回来覆盖用户手改过的描述。⑤ **内部 id 刻意不动**：旧模块仍叫 `reqdev`（产出物 type、技能范围、`#req-*` 控件 id、历史记录都绑着它），只改显示名；否则历史产出物会从列表里消失。
- 文件：scripts/task_modules.py（`run_req` / `_repo_files` / `_repo_index` / `_req_verdict` / `_validate_impacts` / mock）、scripts/artifact.py、scripts/usage.py、web/params_schema.py、web/routers/tasks.py、web/state.py、web/server.py、frontend/src/views/ReqPane.vue（新增）、ReqdevPane.vue、App.vue、components/tabs.js、composables/useTasks.js、composables/useReqHandoff.js（新增）、composables/useExtensions.js、styles/params.css、web/static/style.css、README.md、tests/check_vue_migration.py、check_vue_shell_ui.py、check_vue_topbar_tabs.py、check_params_schema.py、check_vue_tasks_ui.py、check_vue_extensions_ui.py
- 影响：页签从 9 个变 10 个（侧边导航「交付」组多了「需求开发」，工具组保留「Figma 转代码」）。技能作用范围多一个「需求开发」选项；旧技能勾的是旧页签，现在显示为「Figma 转代码」，语义没变。需重启后端（新增任务类型），前端需重新构建。

## 2026-10-19 16:05 · 重构 · 「需求开发」从只做分诊升级为四阶段流水线：把需求真正做完

- 内容：上一版「需求开发」只产出分诊结论（变更类型 / 影响面），用户的原话是「我想要的是能把整个需求做完」。这一版把它升级为完整流水线：① **需求分诊**——判变更类型、要不要设计稿、影响面、验收标准，顺带给「search_terms」检索关键词；② **定位代码**——服务端先用关键词一次 grep 出候选文件（多 -e 单进程，与 analyzer._grep_hits 同口径），再让模型用仓库工具（repo_grep / repo_read / repo_list，与问答页共用 RepoReader）确认真实文件与**逐字锚点**；③ **生成改动**——逐文件产出 find/replace 或新文件，服务端用 apply_edits **预演**，匹配不上就把具体原因（未匹配 / 多处命中）回灌给模型重试一次，预演通过才收下；④ **自检**——结合预演事实让模型复核需求覆盖度（done / partial / blocked），服务端强制「有未完成文件就不得自称 done」。新增页面且缺设计稿时不再整体停摆：非视觉部分（接口类型、路由、数据层）照样先落地，视觉部分留给「Figma 转代码」。界面上：四阶段进度条（运行中实时点亮，数据来自 /api/run/status）、可采纳改动清单（+/- 行数）、自检卡（没做成的部分放在明面上）、参数轨新增「交付方式」（自动完成 / 只出方案 / 强制出代码）。
- 做法：① `run_req` 从单次调用改为带 progress 回调的四阶段编排，阶段状态写进运行租约（`_run_progress`），前端轮询就能看到「现在卡在哪一步」；② 锚点上下文按需裁剪——大文件只给锚点前后 25 行（带行号），没有锚点才退化成头尾窗口，明确告诉模型「没看到的部分不要猜」；③ 定位结果服务端强校验：路径必须真实存在（同名唯一时自动校正）、「以为要新建」但文件已存在的一律转成 edit，绝不整份覆盖；④ 分诊给的 impacts 里「明确要改但定位漏掉」的文件自动补进 targets——漏改比多列更危险；⑤ `_complete_with_tools` 加 require_files 开关：分诊 / 定位 / 复核是中间阶段，不再按最终交付的规则催模型补 files。
- 文件：scripts/task_modules.py（req 段整体重写：`_REQ_TRIAGE_SYSTEM` / `_REQ_LOCATE_SYSTEM` / `_REQ_EDIT_SYSTEM` / `_REQ_NEWFILE_SYSTEM` / `_REQ_CHECK_SYSTEM` / `_req_locate` / `_req_edit_one` / `_req_new_one` / `_req_selfcheck` / `run_req`）、web/routers/tasks.py（deliver 入参 + progress 镜像 + result 透出流水线字段）、web/params_schema.py（rq-deliver 下拉）、scripts/artifact.py（stages / selfcheck / verify / gaps / unresolved / changed 落库）、frontend/src/views/ReqPane.vue（阶段条 + 改动清单 + 自检卡）、composables/useTasks.js（reqDeliver）、styles/params.css、tests/check_req_pipeline.py（新增，5 个场景）、tests/check_vue_tasks_ui.py、README.md
- 影响：需求开发单次要跑 4+ 次模型调用（定位阶段最多 8 轮工具循环），耗时从约 1 分钟涨到 3-8 分钟，属预期——换来的是可采纳补丁而不是一页方案。需重启后端；前端已重新构建。离线回归：`python tests/check_req_pipeline.py`（纯离线假 AI，已纳入 suite_pytest 收敛层）。

## 2026-10-19 16:50 · 功能 · 需求开发支持上传需求文档（md / txt / pdf）

- 内容：需求文档在真实工作里多半是一份文件而不是一段可粘贴的文字——PRD 是 md、评审稿是 pdf、产品发来的是 txt。「需求开发」参数区新增「上传需求文档」：上传后立即解析并给出**解析预览**（用户能当场核对「AI 读到的是什么」，而不是只能相信），运行时把附件正文与手写需求合并成完整需求交给流水线。校验同步放宽：只传附件、不写需求原文也能跑。问答页附件顺手获得同等的 PDF 支持（store 是同一套）。
- 做法：① PDF 单独算一类附件（`kind=doc`），与图片/文本并列——它是二进制，不能像 txt 那样直接读。**文字层抽取放在上传那一刻**（pypdf，纯 Python、免 poppler），抽出的正文缓存成 `.extracted.txt`：上传时失败用户立刻知道「这是扫描件/没有文字层」，而不是等流水线跑完才发现需求是空的；一次需求 4+ 次模型调用也不必重复解析同一份 PDF。② 合并顺序刻意设计：手写的几句约束（改哪个模块、别动什么）放最前，附件正文在后各带来源标题；总长超 6 万字符时保留尾部并如实标注（验收标准常在文末）。③ 附件是**独立输入**而非预填进 textarea 的文本——单一数据源，不会出现「前端预填的文本」与「后端附件正文」两份互相漂移；前端只传 attachment_ids，认不出的 id 服务端静默丢弃（与问答同一宽容口径）。④ 防呆：单份 PDF 上限 20MB、一次最多 6 份、加密 PDF/扫描件/伪造 PDF 在上传时就明确拒绝，错误信息给可照做的出路（换文字版 / 粘贴正文 / 截图上传）。附件清单随产出物落库，回看时说得清「AI 当时读的是哪一版文档」。
- 文件：scripts/chat_attachments.py（doc 类型 + PDF 抽取 + 缓存 + preview）、web/routers/tasks.py（`POST /api/req/attachments` + `_req_doc_with_attachments` + tasks/run 收 attachment_ids）、scripts/artifact.py（attachments 落库）、web/params_schema.py（reqDoc 改可选并注明附件）、frontend/src/views/ReqPane.vue（上传按钮 + 附件清单 + 解析预览）、composables/useTasks.js（reqAtts / uploadReqAttachments）、api/client.js（uploadReqAttachment）、views/ChatPane.vue（accept 放开 .pdf）、styles/params.css、requirements.txt（pypdf>=5.0）、tests/check_req_attachments.py（新增，33 断言）、tests/check_vue_tasks_ui.py（+6 断言：上传/徽标/字符数/预览/移除/请求体）、tests/suite_pytest.py
- 影响：需重启后端（新端点 + 新依赖 pypdf）；前端已重新构建。离线回归 `python tests/check_req_attachments.py`。问答页现在也能收 PDF 附件（文字层同机制）。

## 2026-10-19 17:55 · 新增 · 「资源汇总」模块：需求文档链接与各环境地址的便签板

- 内容：新增第 11 个页签「资源汇总」（工具箱组，codetest 之后）。它不接 AI、不碰仓库，只做一件事：把团队常用的需求文档 / 设计稿 / 各环境（开发、测试、预发、生产）地址 / 接口文档 / 监控面板收进一个分组卡片页，点条目**在新页签打开**（`target=_blank` + `rel=noopener`）。支持分组增删、条目增删改、按名称/地址/备注过滤、悬停复制链接；改完失焦即回存，没有「保存」按钮——便签板最常见的失败是改完忘了存。
- 做法：① 数据存项目根 `resources.json`（可 `RESOURCE_FILE` 环境变量改写，自检用例全指临时目录），整板读写而非逐条增删——分组与条目的**顺序本身就是内容**，整板回存让「排序」天然成立，清洗只在后端 `sanitize_board` 一处做；② 安全边界在后端：`normalize_url` 只放行 http/https（`javascript:` / `data:` / `mailto:` 一律丢掉，条目降级成「未填链接」而不是静默消失），`host:8080/path` 这类「冒号后跟数字是端口不是协议」的内网写法会被补成 `http://`（首版把 `order.test.local:8080/prd` 当成了协议头整条丢掉，已修）；③ 不混进 `ui_settings.json`——那边整份会被 `/api/settings` 读改写回，便签混进去迟早被一次「保存设置」覆盖；④ 前端状态是模块级单例 `useResources`，回存用「在飞 + 排队」两态收口（连改三格最多发两次请求，后发永远带最新整板），load 的回包晚于用户第一次编辑时不覆盖本地（`touched` 标记）；⑤ 空板给引导 + 现成分组名一键创建（需求文档 / 环境地址 / 接口文档 / 设计稿 / 监控）。
- 文件：scripts/resource_board.py（新增）、web/routers/resources.py（新增，GET/POST /api/resources）、web/state.py（RESOURCE_FILE + _rboard）、web/server.py、.gitignore（/resources.json）、frontend/src/views/ResourcesPane.vue（新增）、composables/useResources.js（新增）、styles/resources.css（新增）、api/client.js、components/tabs.js（resources 页签 + link 图标）、App.vue、main.js、web/static/style.css（min-width 注释）、README.md、tests/check_vue_resources_ui.py（新增 31 断言）、tests/temp_server.py、tests/check_vue_migration.py、tests/check_vue_shell_ui.py、tests/check_vue_topbar_tabs.py、tests/check_vue_all.py
- 影响：页签从 10 个变 11 个（顶栏导航在 1440 视口开始出滚动箭头——11×92px 的等宽下限放不下，窗口 ≥ 约 1520 恢复铺满；箭头机制本来就有，未压 min-width 以免「Figma 转代码」标签被挤出按钮）。需重启后端（新端点）；前端已重新构建。回归：`python tests/check_vue_resources_ui.py`（已纳入 check_vue_all）。

## 2026-10-20 16:10 · 重构 · 「需求开发」收敛成 Trae 式输入：给需求 + 链接就干活，技术栈不再手选

- 内容：对标 Trae 的使用方式（丢需求文档 + Figma 链接 + 几句具体要求，Agent 自己看项目干活），把需求开发模块的「死板」部分拆掉：① **技术栈不再手选**——删掉「技术栈」下拉（6 个写死枚举、不选默认 React 完全不读仓库），改为后端运行前读仓库依赖清单自动识别（package.json / tsconfig.json / manifest.json / requirements.txt / pom.xml / go.mod / Cargo.toml；monorepo 扫 packages/* 一层；带识别依据：构建工具 / 包管理 / 组件库 / 后端信号），识别结果回显在分诊结论与产出物里；**识别不出就明说「按仓库实际代码为准」，绝不兜底成默认栈**。② **Figma 链接成为一等输入**——参数轨新增「Figma 设计稿链接」（可选），填了运行时自动拉稿（有 token 走官方 REST，没有走浏览器兜底），设计稿结构进分诊/定位/新文件提示词；拉取失败不阻断运行，如实记进自检「需要确认」。③ **表单收敛成 3 项核心输入**——需求内容（粘贴/上传）、Figma 链接、具体要求与注意事项（自由文本，需求来源并进去）；交付方式 / 影响范围 / 现有代码参考收进「高级」折叠组。④ **工具循环升级为多动作**——模型的回复常常是「正文 + 夹带若干 action JSON」，旧版只认「整条回复一个 JSON」，第二个动作起全部静默丢失（fix_agent 215890 同款坑）；现在用流式回调攒原文 + `parse_embedded_actions` 把夹带的动作按顺序全捞出来，一轮最多执行 3 个。⑤ **影响范围真正生效**——scope 旧版只进提示词，服务端照样把全仓候选端给模型；现在 `_candidate_files` 会按用户圈定的 glob 过滤候选（过滤后为空时保留未过滤结果，写错范围不让整单跑空）。
- 做法：① 新增 `scripts/stack_detect.py`（纯读、毫秒级、无子进程；framework 为空串 = 没认出来，调用方显式处理）；② `run_req` 仓库前置 + 检测结果进 ctx（用户显式传 framework 仍尊重，API 兼容）；③ `web/routers/tasks.py` 收 `figma_url`，req 分支在线程池里自动拉稿（复用 FigmaClient / 浏览器兜底，FigmaError 降级成 ctx["figma_error"]）；④ `fix_agent.parse_embedded_actions` 加可选 `known` 白名单参数（任务模块传自己的工具名，含 MCP），`_complete_with_tools` 用 `on_delta` 攒原文做夹带动作解析，拿不到原文（mock/非流式）退回单动作口径；⑤ 产出物落库新增 framework / stack_note / figma_url 字段。
- 文件：scripts/stack_detect.py（新增）、scripts/task_modules.py（stack/design 提示词段、_complete_with_tools 多动作、_candidate_files scope、run_req 编排）、scripts/fix_agent.py（parse_embedded_actions 加 known 参数）、scripts/artifact.py、web/params_schema.py（req 字段收敛）、web/routers/tasks.py（figma_url + framework 去默认值 + result 透出）、frontend/src/views/ReqPane.vue、composables/useTasks.js、README.md、tests/check_req_stack_detect.py（新增：栈识别/scope 过滤/多动作循环）、tests/check_vue_tasks_ui.py（rq-* 契约同步）、tests/suite_pytest.py
- 影响：需求开发页签表单变干净（核心 3 项 + 高级折叠）；「交付方式」从核心组移到高级组。需重启后端；前端已重新构建。回归全绿：`check_req_stack_detect`（新）、`check_req_pipeline`、`check_params_schema`、`check_fix_agent`、`pytest -k convergence`（13 项）、`check_vue_tasks_ui`（64 项）。API 兼容：`framework` 参数仍收（显式指定优先于自动识别），`source` 字段仍收但不再由前端发送。

## 2026-10-21 10:40 · 新增 · 「自测」模块：用例 / 需求文档 / Figma 三条链路，产出一份逐条判定表

- 内容：新增第 12 个页签「自测」（工具箱组，代码测试之后）。开发完一个需求后的自测环节原来要分三处手工做：跑测试人员给的用例、对着需求文档点页面、拿设计稿逐像素比。现在一次运行给出三组结论——① **测试用例**：优先从 ONES 工单「测试情况」tab 拉关联用例（拉不到就用手贴文本兜底），把「点『提交』后列表应刷新」这类人工步骤尽力翻译成浏览器动作，再结合截图与页面文本判每条用例；② **需求一致性**：需求文档先拆成可在页面上逐条核对的验收点，再逐条对照真实页面；③ **设计稿一致性**：拉 Figma 节点树，取其中的文本节点作为锚点（按文本内容找 DOM），把设计稿的字号 / 字重 / 颜色 / 宽度与页面 `getComputedStyle` + `getBoundingClientRect` 做**数字比对**，视觉判读只用来写人话说明。结论三态：通过 / 不通过 / 无法判断；环境不可达、页面空白、模型没跑起来、证据不足一律「无法判断」并写清原因——**绝不把「没看到问题」算成通过**。模块只读：不开分支、不改代码、不写目标仓库，唯一落盘是产出物 JSON 与证据截图。
- 做法：① 新增 `scripts/selftest.py` 编排器：三条链路共用一次 Playwright 采证（独立持久 profile，避开「内嵌浏览器」页签的单会话文件锁），每条链路各自拿证据做判定，最后 `_finalize` 统一统计三态并生成小结 / checklist；② 位置（x/y）**不参与** Figma 比对——页面有滚动与容器偏移，画布的绝对坐标对不上，硬比只会造一堆假阳性，这条限制写进报告 notes 而不是藏着；③ 模型一次判完一个页面上的整批用例 / 验收点（逐条烧图既慢又贵），并显式告诉它「这次可能没执行点击/输入步骤」，凡依赖交互后状态的结论必须 unknown；④ ONES 测试用例接口按「候选模板 + best-effort」实现（`fetch_test_cases` + `ones.testcase_apis` 可整体替换）：各部署的测试管理接口形状未证实，拉不到只记 note、不阻断自测，界面另有「拉取用例」按钮先预览拉到了什么；⑤ 产出物新增 `verdicts / verdict_counts / lanes / environment / notes` 字段——不落盘的话刷新页面就只剩一句结论，「哪条没过」全丢；⑥ 参数全标可选（三条链路有一条有输入即可跑），真正的「全空」校验放在路由层；环境地址与路由落 localStorage（是环境事实，不是一次性输入）。
- 文件：scripts/selftest.py（新增）、scripts/ones_fetcher.py（fetch_test_cases + 通用用例解析）、web/routers/selftest.py（新增：POST /api/selftest/run、GET /api/selftest/cases）、web/server.py、web/params_schema.py（selftest 7 参数）、web/state.py（技能 scope）、scripts/artifact.py、scripts/usage.py、frontend/src/views/SelfTestPane.vue（新增）、composables/useSelfTest.js（新增）、styles/selftest.css（新增）、api/client.js、components/tabs.js（selftest 页签 + 盾牌勾图标）、App.vue（页签 + NAV_GROUPS）、main.js、useExtensions.js、README.md、tests/check_selftest.py（新增 29 断言）、tests/check_vue_selftest_ui.py（新增 18 断言）、tests/check_params_schema.py、tests/check_vue_migration.py、tests/check_vue_shell_ui.py、tests/check_vue_topbar_tabs.py
- 影响：页签从 11 个变 12 个（顶栏「装得下」的视口基线从 1600 上移到 1800：12×92px 的等宽下限在 1600 已放不下，1440 起照旧出滚动箭头）。需重启后端（新端点）；前端已重新构建。回归全绿：`check_selftest`（新）、`check_vue_selftest_ui`（新）、`check_params_schema`、`check_vue_migration`、`check_vue_shell_ui`、`check_vue_topbar_tabs`、`check_vue_tasks_ui`（64）、`check_vue_extensions_ui`（45）、`check_usage`（59）、`check_render_escape`、`check_layout_ui`（34，对临时实例跑）。已知限制：UI 用例的步骤翻译只支持「访问路径 / 点击可见文字 / 在可见输入框填字」三类，翻译不了的步骤如实记进报告并让相关结论落到 unknown；Figma 只对齐短文本节点，容器 / 图片节点与整页像素对比未做。

## 2026-10-21 15:40 · 增强 · 「自测」需求文档支持上传 md / txt / pdf

- 内容：自测页签的「需求文档」原来只能粘贴，真实 PRD 常常是一份 PDF。现在参数区动作行有「上传需求文档」按钮（一次最多 6 份，与需求开发同口径），PDF 在**上传那一刻**抽取文字层（扫描件没有文字层当场报错，不会跑到一半才发现正文是空的），清单里能看到每份文件的类型 / 大小 / 抽出字符数，「看解析」可展开核对抽出的正文。上传的附件与手贴正文在运行时由服务端合并成一份（手写的约束在前、附件正文在后），报告的采证说明会记下「这次判的是哪几份文档」；产出物 `attachments` 字段随报告落盘，改天回看得清判据来自哪一版 PRD。
- 做法：① 合并逻辑抽成 `scripts/chat_attachments.merge_doc_text`，需求开发（`_req_doc_with_attachments`）改为委托同一实现——两处各写一份的话截断口径迟早漂成两种；② 新端点 `POST /api/selftest/attachments` 与 `/api/req/attachments` 落同一个附件库但**规则各自持有**（改自测的限制不该顺手改掉需求开发的行为），类型在落盘**之前**用 `classify` 预判，图片等落下来再拒会留孤儿文件；③ `selftest._split_req_points` 的长文档窗口改成**留头也留尾**（头 8000 + 尾 6000）——验收标准通常在文末，只截前 14000 字符会把最可判定的那段丢掉，附件合并后文档可达 6 万字符，这一点从隐患变成必然踩坑；④ 前端表单状态（含附件清单）从 composable 内部提升到模块级单例：页签是 `v-else-if` 挂的，切走就卸载，ref 建在函数里等于换个页签回来上传的 PDF 全没了（顺手修掉了手贴文档同样会丢的旧问题）。
- 文件：scripts/chat_attachments.py（merge_doc_text + DOC_MERGE_MAX_CHARS）、scripts/selftest.py（附件 note / attachments 落盘 / 长文档窗口）、web/routers/selftest.py（上传端点 + attachment_ids）、web/routers/tasks.py（委托共享实现）、web/params_schema.py（hint）、frontend/src/api/client.js、composables/useSelfTest.js、views/SelfTestPane.vue（#st-btn-doc / #st-att-input / #st-atts / #st-att-preview）、styles/selftest.css、tests/check_selftest.py（+9 断言：合并顺序 / 截断 / 长文档窗口）、tests/check_vue_selftest_ui.py（+6 断言：txt+pdf 真实上传 → 清单 → 解析预览 → 报告记录）
- 影响：需重启后端（新端点）；前端已重新构建。回归全绿：check_selftest（38）、check_vue_selftest_ui（28，含 PDF 真实上传链路）、check_req_attachments、check_params_schema、check_vue_tasks_ui（64）、check_layout_ui（34）、check_vue_shell_ui。

## 2026-10-21 16:50 · 修复 · 自测「页面空白」从黑箱结论改成可核对的诊断

- 内容：用户本地页面（如 localhost:9000/admin/#/ai-workflow-designer/xxx）明明是好的，自测却整表「页面是空白页，无法核对」，既看不出工具看到了什么，也不知道怎么修。
- 根因：① 空白判定只试一次——SPA 首屏异步挂载时 networkidle 不保证渲染完成，会制造假空白，现在给 3 次机会（每次再等 2.5s）取可见文本最多的一次；② 结论只有一句「页面空白」，不携带任何事实。真实原因大多是：「检查路由」只填了 / 而真实页面在 /admin/#/… 这类子路径，或需要登录而自测浏览器（独立持久 profile）没有登录态。
- 做法：① `_probe` 空白重试 + `blank_reason`（重定向落点 / 标题 / 可见文本量 / 报错数 / 两条常见原因与修法）；② 判定短路与报告 notes 分工——每条结论只带事实（「页面空白：可见文本只有 0 字符，页面重定向到了 …」），「常见原因」建议只在 notes 说一次（12 条验收点各复读一遍是噪音）；③ notes 新增「空白诊断 · 路由 /：停在 …，标题…，证据截图 /screenshots/xxx」；④ 环境摘要区亮红灯「路由 / 空白（停在 …，看工具看到的截图）」——截图本来就有，之前没给入口；⑤ 路由参数 hint 改为「要填真实页面的完整路径（含子路径与 # 后的哈希路由）」。
- 文件：scripts/selftest.py（_probe 重试与 blank_reason、_judge_cases/_judge_req 空白文案、run() 空白诊断 notes）、web/params_schema.py（stRoutes hint）、frontend/src/views/SelfTestPane.vue（环境摘要空白警告 + 截图链接）、tests/check_selftest.py（+5：哈希路由整体保留、空白结论带事实不复读建议）、tests/check_vue_selftest_ui.py（+6：本地起空 HTML 端口跑真空白场景，断言环境警告 / 截图入口 / notes 诊断；并修了二次运行读到陈旧判定行的问题——必须等新结果的特征出现而不是等行存在）。
- 影响：需重启后端；前端已重新构建。回归：check_selftest（43）、check_vue_selftest_ui（34）、check_params_schema 全绿。

## 2026-10-21 17:10 · 修复 · 自测采证等「页面稳定」再拍，重型 SPA 不再误判空白

- 内容：用户补齐了路由与登录配置后自测仍然全「无法判断」。用自测 profile 复现发现登录态其实是对的（顶栏已登录、路由停在正确地址），但工作流设计器这类重型 SPA 首屏挂载要 10~15s——上一版固定 3×2.5s 的重试等不到，拍到的还是空壳（可见文本 42 字符）。
- 做法：`_probe` 采证改为**稳定等待**——每 2s 轮询可见文本，「连续 2 轮不再增长」才算稳定；内容页稳定即收，空白页至少等满 12s（晚期挂载高发期）才允许下结论，上限 20 轮（~40s）。证据里记 `settled_ms`，以后再遇到「页面空白」先看这个数：只有几秒说明又等早了。真实页面（localhost:9000 工作流设计器）验证：17.7s 采到完整画布（左侧节点面板 / 开始结束节点 / 顶栏），149 字符。
- 文件：scripts/selftest.py（_SETTLE_* 常量 + 稳定轮询 + settled_ms）。回归：check_selftest（43）、check_vue_selftest_ui（34）全绿。需重启后端。

## 2026-10-21 17:45 · 修复 · 验收点拆分失败静默退化 + 拿文档标题当验收点

- 内容：自测报告里出现「页面文本和截图中未出现附件名 PRD-xxx.pdf」「未出现『工作流支持消息通知节点』」这类荒唐判定——把 PRD 的章节标题/文档编号/附件名当成了验收点，再拿功能名整句去页面文本里字面搜索。用户正确指出：「工作流支持消息通知节点」是功能不是页面文案，功能名的验证方式应该是「左侧节点面板存在『消息通知』节点」。
- 根因（两层）：① 拆分模型调用失败时 `except: pass` **静默退化**成按行切分，PDF 每一行（含「### 附件 |…|」这类工具自己拼的来源标注）都变成验收点，用户完全不知情；② 拆分与判定提示词都没有禁止这种行为——拆分允许输出文档结构，判定把验收点当搜索字符串。
- 做法：① 拆分失败不再静默：记入报告 notes「验收点拆分失败，已退化为按行切分（结论可信度下降）」；② 拆分提示词重写（专用 _SPLIT_SYSTEM）：只许输出「打开页面就能观察或操作验证」的检查项，功能名必须翻译成界面落点，**禁止**输出章节标题/文档编号/附件名/背景说明；页面验证不了的条目输出 `verify:"manual"`；③ 工具自己拼的元信息行（附件来源标注/截断说明）在拆分前剥掉（_strip_tool_notes），行切分兜底同样过滤（_is_doc_junk：# 开头标题行、「XXX：」空标题行、元信息行）；④ 判定提示词明确「验收点是行为描述不是搜索字符串，功能名找界面落点」，unknown 的理由必须写为什么静态验证不了，禁止字面搜索式结论；⑤ verify=manual 的验收点不送模型，直接 unknown 并写明需要做什么操作。
- 文件：scripts/selftest.py、tests/check_selftest.py、tests/check_vue_selftest_ui.py
- 验证（真实模型 + 真实页面 localhost:9000）：同一份 PRD 拆出 20 条行为级验收点（「左侧节点面板存在『消息通知』节点」「节点编码默认为 message」…，2 条 manual）；判定「面板存在消息通知节点」= pass（引用页面文本），「节点编码默认 message」= unknown（理由：需拖入节点交互，静态页面未执行）——正是期望行为。回归：check_selftest（49，新增元信息剥离/文档残留过滤/manual 透传）、check_vue_selftest_ui（34）全绿。需重启后端。

## 2026-10-21 18:15 · 修复+增强 · 判读偶发失败三层加固；自测布局对齐 Figma 转代码

- 内容：①「未做模型判读：模型没有返回可解析的结论」：判定要求一次输出十几条带引用的 JSON，reasoning 与 content 共享 max_tokens 的模型容易把 JSON 掐断，整批报废。三层加固：**分批判定**（每批 ≤8 条，_JUDGE_BATCH）+ **失败自动重试一次**（max_tokens 提到 3200）+ **截断 JSON 容错**（_json_repair_truncated：引号感知扫描，截到最后一个完整闭合元素补齐外层，能捞回已完成条目而不是整批丢弃）。单测覆盖含引号/大括号的 reason。
- 做法：② 布局对齐 Figma 转代码：`#pane-selftest` 此前没登记进 params.css 的双栏 grid（`#pane-x.active:has(> .pcol)` 系列选择器），参数区掉回单列占满整宽。已登记四处（窄屏降级 / 双栏列宽 / 主区拉伸 / #st-panel flex）。同时新增**实时过程区**：运行中轮询 /api/run/status（2s，纯内存读）显示阶段时间线「采证 → 拆解 → 判定」+ 当前进度细节（后端 progress 补充了「已整理 N 条用例」「已拆出 N 条验收点（M 条需人工操作）」「采证完成（N 个页面）」「设计稿取到 N 个锚点」）+ 已用时；跑完后左侧显示**采证截图缩略条**（点开看原图，标字符数/空白红字）。
- 补充：③ 顺手修掉一个潜伏 bug：selftest 路由把裸 `_load_settings()` 传给编排器，playwright 段没有 screenshot_dir，run() 兜底到 `cwd/screenshots` —— 真实实例恰好与 /screenshots 挂载一致所以没暴露，临时实例（env 指走数据目录）截图链接全 404。已在 DEFAULT_SETTINGS.playwright 补 `screenshot_dir`（env 感知）。判定表/环境摘要里的「截图」链接因此全部真正可用。
- 文件：scripts/selftest.py（_json_repair_truncated / _JUDGE_BATCH 分批 / 重试 / 进度细节）、web/state.py（playwright.screenshot_dir 默认值）、frontend/src/styles/params.css（selftest 双栏登记）、views/SelfTestPane.vue（过程区 + 截图缩略条）、composables/useSelfTest.js（阶段轮询）、tests/check_selftest.py（+3 截断容错）、tests/check_vue_selftest_ui.py（+2 缩略条）。
- 影响：需重启后端；前端已重新构建。回归：check_selftest（52）、check_vue_selftest_ui（36）全绿。

## 2026-12-24 15:55 · 修复 · 内嵌看稿 403 Request blocked：无头 UA 被 Figma 的 CloudFront 拦，补上两步登录代填

- 内容：「Figma 转代码 → 内嵌看稿」打开设计稿，画面里红字 403 ERROR「Request blocked…CloudFront」；状态栏还显示「已登录」。修好后自动过登录墙并直接看到设计稿。
- 做法：两层原因。① 直接原因：Figma 前面的 CloudFront 会对 Playwright 无头模式默认 UA（含 `HeadlessChrome/153…`）直接回 403；实测同一地址换成桌面 Chrome UA 就正常，所以 `launch_persistent_context` / `new_context` 统一盖 `DESKTOP_UA`（浏览器兜底通道 `_figma_fetch_via_browser` 也一并改；顺手修掉 fallback 分支把 `viewport` 传给 `launch()` 的 TypeError）。② 过了 WAF 才发现 profile 里的 Figma 登录态已过期，设计稿地址变成 Figma 的登录墙「Sign up or log in to view」；原来的代填只认「邮箱+密码同屏」表单，而 Figma 是两步（先邮箱 → Continue with email → 密码框才出现 → Log in），且「自动取稿」会话（figma_design=true）压根不跑代填。现在：`_maybe_autologin` 兼容两步表单；登录墙是 SPA 异步渲染的（goto 刚返回时还没有表单），截帧周期里只要还是 `login_page` 且该 URL 没试过就补试（1.5s 节流）；自动取稿会话同样代填；`login` 判定把 email 输入框也算 `login_page`（之前登录墙下徽标还显示「已登录」）。
- 文件：scripts/live_browser.py（DESKTOP_UA / _LOGIN_FORM / _try_autologin_later / 两步代填 / fallback 修法）、web/routers/tasks.py（_figma_fetch_via_browser 用 DESKTOP_UA）、tests/check_live_browser.py（UA 断言 + 两步登录用例 + UI 点选前滚动到画面、坐标改到节点真实中心）。
- 影响：需重启后端（已重启）；前端产物原本停在 12-19 的旧构建（最新源码没 build），已重新 `npm run build`。实测：内嵌看稿 自动代填登录 → 设计稿加载成功；check_live_browser 15 项全绿；tests/test_figma_workflow.py 7 项通过。

## 2026-12-24 16:05 · 修复 · 内嵌看稿提示「已在运行」却不显示画面、停止按钮点不动

- 内容：刷新页面（或上一轮遗留了会话）后再点「内嵌看稿」，面板显示「未连接」「人工控制」，画面空白只报一句「内嵌浏览器已在运行；先停止当前会话再开新的。」，而「停止会话」按钮是灰的，没法停也没法开。
- 做法：后端单会话约束本身没问题，是前端丢了状态又不会自愈。① `refreshStatus()` 原来看到 `starting` 就直接 return，而面板 onMounted 的 refreshStatus 与 openLive 里的 start 是并发的——它被跳过，于是后端明明有会话，前端 `running` 永远是 false（按钮 disabled）；已去掉这个跳过；② `openLive` 打开前不先问后端，`openedSession` 是模块级变量、刷新即失，换稿的「先停旧再开新」分支永远不成立；改为面板 `open()` 开场先 `refreshStatus()` 对齐后端：地址一致（或自动取稿已认领）直接复用已有会话，地址不同就先静默停旧再开新；③ `start()` 撞 409 时再对齐一次状态、能接上就接上而不是报错；④ 帧流加 `!abort` 守卫，避免 refreshStatus 与 start 各开一条流。
- 文件：frontend/src/composables/useLiveBrowser.js、frontend/src/components/LiveBrowserPanel.vue、frontend/src/views/ReqdevPane.vue、tests/check_live_browser.py
- 影响：需重新构建前端（npm run build）+ 刷新页面；后端无改动。回归：check_live_browser 16 项全绿（新增「刷新后点内嵌看稿能接上已有会话」）。

## 2026-12-24 16:15 · 修复 · Figma 自动取稿「网关返回 HTTP 422」：视觉模型名在当前网关不存在

- 内容：点自动取稿时运行日志停在「AI 正在识别与需求相关的节点」，随后报「无法识别 Figma 节点：网关返回 HTTP 422」。原因是配置里的视觉模型 `qwen-max` 在当前网关（ingress.lfans.cn）根本不存在（响应体 `model not found: qwen-max`），而原降级逻辑又用同一个坏模型重试，于是两次都 422 直接中断。
- 做法：① 本地把 `ai.vision_model` 改为当前网关可用且支持图片的 `deepseek-flash`（实测带图调用通过）；② 自动取稿增加逐级降级：视觉模型失败 → 主模型带图接手 → 仅按图层列表选点，不再因为单个视觉配置问题打断整条链路；③ 补回归用例「视觉模型失败时主模型带图接手」。
- 文件：scripts/figma_inspector.py、web/routers/tasks.py、tests/test_figma_workflow.py
- 影响：重启后端生效；工单截图识图等共用视觉模型的链路也一并恢复（原先因模型名错误静默跳过）。

## 2026-12-24 18:10 · 改进 · Figma 转代码运行态：参数收进抽屉、画布放大，属性原文与翻译台账改成弹窗

- 内容：①「生成参数」7 项不再常驻占据页签顶部——收进右侧抽屉（默认收起，点工具栏「生成参数」滑出，带遮罩与「已改 N」计数）；顶部只剩一行工具栏：模块名 + 三个页签 + 生成参数 / 翻译台账 / 动作按钮。② 设计稿列加宽到 1.8fr、AI 翻译轴压到 54px，画布可视区从约 440×276 放大到约 690×430；设计稿头部新增「聚焦画布」，一键收起阶段轨与代码栏（画布放大到约 1020×640，Esc 或再点一次退出）。③ 内嵌看稿下方的「属性」证据条与底部的「设计令牌 → 代码变量 / 文件队列」两张卡片改成两个居中弹窗：设计稿头部「属性 N 行」开属性原文（等宽未加工），工具栏「翻译台账 x/y」开令牌映射与文件队列；点遮罩 / × / Esc 关闭，打开其中一个时另一个自动收起。
- 做法：① 参数沿用 `ParamLayout inline` 形态，抽屉里放的还是原封不动的 `ParamRail`（id 仍为 `#param-rail-reqdev`），字段、联动、高级折叠与既有用例选择器全部不变，只是从布局列搬进浮层（打开不让主区让位、不挤画布）。② 证据与令牌的派生数据（`inspections` / `extractTokens` / `mapTokens`）一行未改，只换展示位置：`PulseFigmaStudio` 新增 `modal`、`focusOn` 两个纯 UI 状态，`openModal` 通过 `modal-open` 事件通知外壳先收参数抽屉，两处 Esc 各管各的层。③ 弹窗是 `position:fixed` 居中且挂 `.panel` 内，把 `#pane-reqdev > .panel` 入场动画的 fill-mode 改成 `backwards`——原来的 `both` 会在动画结束后留一个 transform，让 `.panel` 变成 fixed 的包含块（实测遮罩只盖面板、弹窗不居中）。④ 新增 `.fg-toolbar`，并把 `--fg-*` 变量同时挂到 `.fg-toolbar / .fg-modal / .fg-drawer`（它们是 `.fg-studio` 的兄弟，不挂会取不到，按钮没底色）。⑤ 用例改锁新契约：`check_layout_ui` 的 reqdev 段换成「参数默认收起在抽屉、点开在屏内、画布列 ≥620」，`check_vue_tasks_ui` 数控件前先点开抽屉；顺手把 `check_live_browser` 里「等首帧」的固定 2.6s 换成 `wait_for_selector('.live-frame')`（冷启动实测 2.0~2.9s，卡边界会偶发假红）。
- 文件：frontend/src/components/PulseFigmaStudio.vue、frontend/src/views/ReqdevPane.vue、frontend/src/styles/pulse.css、tests/check_layout_ui.py、tests/check_vue_tasks_ui.py、tests/check_live_browser.py
- 影响：纯前端改动（已 `npm run build`），刷新页面即生效，后端无改动。功能面全部保留：拉取设计稿 / 设计稿结构 / 运行日志 / 内嵌看稿 / 停止运行 / 审阅产出物 / 页面预览；明暗与各风格皮肤仍走现有令牌。回归：`npm test`（33）、`check_vue_tasks_ui`（65/0）、`check_layout_ui` 中 reqdev 5 条全过、`check_live_browser`（16 两连绿）；用浏览器拦截事件流模拟完整「自动取稿 → 流式写码 → 弹窗 / 聚焦 / 预览」零报错。

## 2026-12-25 10:35 · 新增 · 日志模块：报错与关键动作的事件追踪

- 内容：工作台新增第 13 个页签「日志」（侧边导航「系统」组末尾，配置之后），按效果原型 ui-v16 落地。顶部五块概览报错优先（近 24 小时错误含环比、近 24 小时警告占比、事件总数、最常报错事件码、近 24 小时错误按小时分布小柱图）；左筛选（级别 / 来源 / 时间 / 关键词）、中事件流（新 → 旧、按天分隔、同码 ×N）、右详情（建议、同链路事件时间线、结构化上下文、只读原始详情，及复制详情 / 复制事件码 / 只看该链路 / 忽略此条）。顶栏新增日志按钮与错误角标，侧边导航「日志」项同数字角标（近 24 小时未忽略错误数）；支持实时轮询（6 秒，可暂停）、导出 JSONL、两步确认清空（先轮转备份为 `events.old.jsonl` 再截断）。
- 做法：① 后端 `scripts/event_log.py` 把事件以 append-only JSONL 写入本机 `logs/events.jsonl`（`LOG_DIR` 可用环境变量改到临时目录），写日志失败一律吞掉、不影响主流程；`GET /api/logs`（`since` 增量）、`/api/logs/summary`、`POST /api/logs/client`、`/api/logs/export`、`/api/logs/clear` 由新路由 `web/routers/logs.py` 提供。② 埋点集中在失败点与关键动作：`web/urls.py` 新增最外层中间件 `event_capture` 兜住所有 `/api/*` 未捕获异常（记完整堆栈成 `WEB_500`）与无具体事件的 5xx（同一请求里已记过事件就不重复补），跨源 403 记成 `WEB_403_ORIGIN`；`scripts/ai_model.py` 的 AIError 统一映射稳定事件码（`AI_TIMEOUT` / `AI_HTTP_xxx` / `AI_EMPTY_RESPONSE` 等）并从 `usage.task` 上下文取模块与链路；流水线（`ONES_FETCH_FAILED` / `DEFECT_CRASH`）、任务（`TASK_DONE` / `TASK_FAILED` / `TASK_CRASH` / `FIGMA_FETCH_FAILED`）、问答（`CHAT_DONE` / `CHAT_FAILED`）、长任务（`TEAM_DONE` / `TEAM_FAILED` / `TEAM_CRASH` / `TEAM_NO_OUTPUT`）、自测（`SELFTEST_DONE` / `SELFTEST_FAILED`）、采纳/撤销（`APPLY_OK` / `APPLY_FAILED`）、配置保存（`CONFIG_SAVED`，只记改了哪几段、不记任何值）各自埋一条。③ 前端 `useLogs.js` 是模块级单例（顶栏与导航角标共享），`LogsPane.vue` + `styles/logs.css` 全部走现有颜色令牌、明暗双主题可用；`utils/clientErrors.js` 在挂载前装好 `window.onerror` / `unhandledrejection` / Vue `errorHandler` → `/api/logs/client`（4 秒内同消息只报一次，资源加载失败不报）。④ 原型里的 50 条示例事件一概未带入，页面只读真实日志；「忽略」是从错误计数里扣除的界面偏好（localStorage）。⑤ 原型有一组蓝色 info 令牌本项目没有，在 `.lg-pane` 内定义了 `--lg-info` / `--lg-info-soft`（亮色换一档深蓝）。
- 文件：scripts/event_log.py、web/routers/logs.py、web/urls.py、web/server.py、web/state.py、web/routers/tasks.py、web/routers/chat.py、web/routers/selftest.py、web/routers/review.py、web/routers/config.py、scripts/ai_model.py、scripts/pipeline.py、scripts/team_run.py、frontend/src/composables/useLogs.js、frontend/src/views/LogsPane.vue、frontend/src/styles/logs.css、frontend/src/utils/clientErrors.js、frontend/src/api/client.js、frontend/src/components/tabs.js、frontend/src/App.vue、frontend/src/main.js、tests/check_event_log.py、tests/check_vue_logs_ui.py、tests/check_vue_all.py、tests/check_vue_migration.py、tests/check_vue_shell_ui.py、tests/temp_server.py、README.md、CHANGELOG.md
- 影响：已 `npm run build`；重启后端生效（新增路由与中间件），之后刷新页面。真实日志目录 `logs/` 原本就在 .gitignore 内。回归：check_event_log 36/0；check_vue_logs_ui 42/0（含真实页面抛错上报、追加事件 6 秒内出现在流里、跨源 403 入日志、清空轮转备份）；check_vue_migration 全过、check_vue_tasks_ui 65/0、check_vue_selftest_ui 36/0、check_chat 129/0；eslint 0 error。既有 check_vue_shell_ui / check_vue_settings_ui 的失败在旧工作台改版后已存在（chat 消息渲染与 `#inspector-panel .ih-title` 选择器），与本次改动无关。

## 2026-12-25 11:03 · 重构 · 缺陷修复流水线：领域契约 + 工作流编排 + 统一结论与定位/修复加固

- 内容：缺陷修复流水线从「启发式脚本 + 大量 dict 字段拼接」重构为有明确领域层的单一工作流。用户能直接感知的变化：① 失败提案不再一律显示误导性的「模型没给出可用 SEARCH/REPLACE 块」——0 次补丁尝试、轮次耗尽、定位为空、补丁被拒、后端归因、沙箱不可用、模型不可用各自给出真实阶段与原因；② 截图类/纯样式缺陷定位时，界面中文短语按整批扫描并跳过注释命中，不再被前置 OCR 长串吃光 3 个候选名额；③ 修复循环直接复用定位阶段已读到的文件原文与验收判据（Oracle），大文件 `repo_read` 结果不再被截到 6k；④ 最后一轮 0 补丁尝试就 `give_up` 时，若时间预算仍富余会追加宽限轮次补查后交补丁；⑤ 后端归因会同步写入 `non_frontend`，不再落进通用「无法生成补丁」红字。
- 做法：① 新增 `scripts/defect/` 领域层：`contracts.py` 定义 `Outcome / FailureKind / Oracle / EvidenceItem / LocateBundle`；`locate.py` 的 `LocateService` 统一归一定位产物、保存 `last_windows` 并交接给修复循环；`patch.py` 的 `PatchService` 统一预览与空补丁语义（`fixer.preview` 改为委托它）；`evidence.py` 的 `build_oracle / collect_evidence / judge_outcome` 按缺陷类型先立验收判据、统一证据与结论；`workflow.py` 的 `DefectWorkflow` 把定位 → 页面证据 → 修复 → 判定 → 补丁/闸门串成单一控制流，`pipeline._process_one` 只做外围 I/O；② 修复循环仍以 agentic 补丁为唯一优先交付，定位阶段候选补丁只在修复循环完全无补丁时作兼容兜底，并在 `Outcome` / `run_record` 标成 `legacy_patch` / `legacy_fallback`；③ `FixAgent` 种子注入定位窗口与 Oracle，`MAX_FEEDBACK_CHARS` 6000→12000 对齐 `RepoReader`，最后一轮认输宽限默认 2 轮（可配 `give_up_grace_rounds`，轨迹记 `kind=grace`）；④ `DefectAnalyzer.analyze` 支持 `produce_patch=False` 纯定位与 `last_windows`，`_content_scan` 改为一次 `git grep -e` 批量扫描、跳过注释行、按文件聚合多个短语并优先组件文件；⑤ 提案新增 `outcome / oracle / evidence / run_record`，`ProposalStore.create` 支持 `extra` 合并且旧字段不变；`postmortem` 在旧检测器之外支持按 `outcome.kind` 归类；API 摘要透出 `outcome_kind / outcome_summary`；⑥ 新增架构回归 `check_defect_architecture.py` 接入 `suite_pytest`。
- 文件：scripts/defect/__init__.py、scripts/defect/contracts.py、scripts/defect/locate.py、scripts/defect/patch.py、scripts/defect/evidence.py、scripts/defect/workflow.py、scripts/analyzer.py、scripts/fix_agent.py、scripts/fixer.py、scripts/pipeline.py、scripts/proposal.py、scripts/postmortem.py、web/routers/pipeline.py、tests/check_defect_architecture.py、tests/suite_pytest.py、CHANGELOG.md
- 影响：纯后端改动，需重启后端（流水线行为与提案字段变化），前端无需重新构建；目标仓库只读、沙箱与人工审批安全契约不变。回归：check_fix_agent、check_repro、test_safety、check_apicontract、check_postmortem、check_gate_baseline、ticket_battery、check_locate_regression3、check_grep_glob、check_patch_fallback、check_route_entry/tokens、check_side_stale、check_path_suggest、check_ai_call_cap、check_kb_patterns、check_artifact_diff、check_run_lease、test_relay_transport、check_defect_architecture（33 项）全绿；check_visual_loop 的 [7] 附件用例因既有 `OnesClient.fetch_attachments` 签名与测试桩不一致失败，与本次改动无关（未触碰 ones_fetcher）。

## 2026-12-25 11:40 · 新增 · 缺陷修复支持「本地改动审阅」：工作区已自己修过时先验证改动，而不是当基线认输

- 内容：用户先在本地修好缺陷（未提交）再跑流水线时，不再出现「无法生成补丁 / 未收敛」的误报——定位后检测到工作区有未提交改动，会把这些文件当作**待审补丁**：沙箱基线回退到它们的 HEAD 版本（未修复状态），模型用 `local_change_check` 把本地改动套进沙箱真跑验收命令 + 复现用例 + 页面复验，再给结构化审阅结论（是否解决现象、是否最小改动、遗漏点与代码引用）。验证成立且判定正确 → 提案状态「本地改动已审阅」（结论 `local_fix_verified`，没有待采纳补丁）；判定不充分/不正确 → 推动它基于当前工作区原文给增量 SEARCH/REPLACE 补丁（照常验证、可采纳）；证据不足（只有命令级、页面没跑成）→ 如实标 `local_fix_unverified`。
- 做法：① 新增 `scripts/defect/local_changes.py`：`git diff HEAD --diff-filter=M` 取已跟踪被改文件，同时取 HEAD 版本 / 工作区版本（只在内存里交给 FixAgent 切沙箱，不进提案）与 unified diff；② `fix_agent.py` 新增审阅模式：沙箱在 base(HEAD) / work(工作区) 两态间切换，`local_change_check` 工具跑全套验证并回喂真实结果，`review` 动作（`verdict/minimal/findings/missing/citations`，引用会真读仓库校验）落成结论；没跑验证就宣称 correct 会先被打回，partial/wrong 未交补丁也会被要求补增量；增量补丁的 SEARCH 基准是工作区当前原文；③ 领域层新增 `local_fix_verified/unverified/insufficient` 三种 Outcome，工作流在定位后检测本地改动、把沙箱验证结果折算成 `sandbox` 闸门（不再显示「闸门未校验 · 未通过」）；④ 提案新增状态 `local_fix`（`ProposalStore.create` 支持指定状态、采纳接口拒绝该状态），失败归类新增 `local_fix_verified`（健康）/ `local_fix_review`；⑤ 前端：状态/结论文案、提案详情新增「本地改动审阅」区块（文件、diff、沙箱验证对比、模型审阅与引用）、无补丁时 diff 区展示本地改动、运行结果行提示。
- 文件：scripts/defect/local_changes.py、scripts/defect/contracts.py、scripts/defect/evidence.py、scripts/defect/workflow.py、scripts/fix_agent.py、scripts/pipeline.py、scripts/proposal.py、scripts/postmortem.py、scripts/kb.py、web/routers/pipeline.py、frontend/src/utils/labels.js、frontend/src/utils/proposalRender.js、frontend/src/composables/useDefect.js、frontend/src/components/ProposalCard.vue、web/static/style.css、tests/check_local_change_review.py、tests/suite_pytest.py、README.md、CHANGELOG.md
- 影响：需重启后端；前端已重新构建。目标仓库只读与人工审批契约不变（审阅模式同样全程不写工作区）。回归：check_local_change_review（38 项）通过；check_fix_agent、check_defect_architecture、check_repro、ticket_battery、check_postmortem、check_gate_baseline、check_kb_patterns、check_changelog、check_pure_js 与前端 eslint / npm test 全绿。

## 2026-12-25 12:45 · 改进 · 缺陷修复页按 ui-v19 方案 A「指挥中枢」改版：任务带 + 三栏 + 运行参数抽屉

- 内容：只改版式，功能与交互契约一条没动。① 顶部收成一条「任务带」：当前工单 / 待命状态 / 接口耗时 + 横排五阶段轨（编号圆点 + 连线，完成数 · 待审数收在右端）+ 同一排的「运行参数 · 刷新 · 运行 · 试运行」+ 护盾 / 复现用例 chips，运行时任务带描边亮起。② 下方三栏：左列 296px「待审批提案队列」（粘顶 + 列内滚动，列表再长也不把整页拉成一条长龙）；中列「实况」（点队列行就地展开的提案详情 + 原来的 AGENT 直播日志 + 复现用例）；右列 318px 仪表（今日裁决 + 分类统计，统计卡改成一类一行的密行）；知识库通栏落底。容器窄于 1080 时退回两栏 / 单栏。③ 运行参数收进右侧抽屉：默认收起，点任务带「运行参数」滑出（按钮与抽屉头都带「N 项 · 已改 N」），点遮罩 / × / 完成 / Esc 收起；抽屉里仍是原 schema 驱动的四条参数（#opt-mine / #opt-limit / #opt-skip-verify / #opt-defect），跑动中换成只读的「本批定格」。「运行 / 试运行」留在任务带上，不用为了点运行先开抽屉。④ 顺手修了两个既有展示 bug：今日裁决「N 份已处理」一直显示 NaN（verdict 只累加了 applied / rejected，模板里的 pending 恒为 undefined，改成与提案角标同口径把待审也算进去）；点队列卡片没反应（2026-10-15 删右侧检视器时把 onPickRow 一并删了、模板还挂着 @open="onPickRow"，接回 useProposalModal.selectInline，详情现在展开在中列顶上）。
- 做法：DefectPane.vue 只重排模板；新增 styles/defect.css（只走 style.css 的令牌，明暗与各风格皮肤跟着变），#pane-defect 仍是单列 grid（用例断言 display:grid），页签内「任务带 → 三栏 → 知识库」由它排版；desk.css 里退役的旧版缺陷布局（7b / 8 / 9 的 .defect-hero、.dh-* 与 @container 网格）与 workspaces.css 的 #pane-defect 区块一并删掉，避免两套版式互相盖；外壳 `.col-main.params-open { padding-right: 436px }` 用 `:has(#pane-defect.active)` 在缺陷页豁免——抽屉是带遮罩的浮层，主列不让位。抽屉开合复用项目的 useModuleParams 单例（Esc 由 App.vue 外壳统一关），字段仍由 ParamField 渲染（rail 变体 + 抽屉里卡片化的少量 CSS），读写仍落回 useDefect 那四个 ref；阶段轨仍是 #stage-flow 的那 5 个 li、状态类 idle/active/done/warn/fail/off 不动，只把排法从「五段顶线」换成「编号圆点 + 连线」。用例改锁新契约：check_panel_fold 的三栏判据换成「任务带通栏在最上 + 队列与实况列同行并排」、补上抽屉开合与任务带不溢出断言；check_vue_defect_ui 的并排断言同样换到新关系、把早已失效的 `#stage-flow .stage` 选择器改回 `#stage-flow li`、把「#pane-defect 存在」挪到切页签之后（懒渲染）。
- 文件：frontend/src/views/DefectPane.vue、frontend/src/styles/defect.css、frontend/src/styles/desk.css、frontend/src/styles/workspaces.css、frontend/src/main.js、tests/check_panel_fold.py、tests/check_vue_defect_ui.py、CHANGELOG.md
- 影响：纯前端改动，已 `npm run build`，刷新页面即生效，后端无改动。原有功能全部保留：运行 / 试运行、AGENT 直播日志与放大弹窗、提案队列（分页 / 筛选 / 折叠记忆）、检视器就地展开与采纳 / 拒绝 / 撤销 / 放大、复现用例、今日裁决、分类统计、知识库双层视图、护盾 chips、话题词与参数模型。回归：check_panel_fold 全过（原三栏判据已失效，改按新版式重写，新增抽屉四条断言）、check_vue_defect_ui 46/0（原挂 5 项，含懒渲染与 .stage 旧选择器，现已修好）、npm test 33/33、eslint 0 error、check_vue_migration 全过；1440 / 1366 / 1280 宽、暗 / 浅双主题实拍，抽屉开合、检视器展开与换页签、运行回放态（DOM 注入阶段类，非真跑流水线）零 pageerror。

## 2026-12-25 14:40 · 修复 · 缺陷修复队列卡片被压成空壳 + 窄屏退两栏：补齐方案 A 的落地还原度

- 内容：① 待审批提案队列里的卡片重新有内容了：之前左列是固定高度的滚动容器，卡片作为 flex 子项被按默认 flex-shrink 压成 57px 高的空壳圆角框，标题 / 标签 / 根因全被裁掉；现在卡片保自然高度，列表自己内滚，并收了一档密度（卡内边距、标题两行、根因两行、元信息单行）。② 窄屏 / 缩放后不再掉成「两栏 + 统计摊开」：三栏改为按 296 : 555 : 318 的比例分配，1440 视口仍是原型里的 296 / 555 / 318，1280 / 1100（1366 屏 125% 缩放等）也保持三栏，容器 < 860 才退两栏、< 600 退单栏。③ 队列里不再出现横向滚动条：分页器（el-pagination 默认 nowrap）允许折行并缩到 24px 格子。④ 浅色主题下「槽位空闲 · 可接单」不再是黑底块——空闲态占用条改用卡片同层的底与文字色（占用中仍走原来的 warn 配色）。
- 做法：styles/defect.css：`#proposals.prop-queue > * { flex: none }` 修卡片压缩；`.dfx-grid` 列宽换 `minmax(0, 296fr) minmax(0, 555fr) minmax(0, 318fr)`，断点 1080/820 改 860/600（顺手修掉两栏退回时把 queue 写成 280fr 导致中列只剩 3px 的笔误）；`.prop-pager .el-pagination` / `.el-pager` 允许折行；`.run-lease.is-idle` 在缺陷页内改底色。不改任何组件模板与逻辑。
- 文件：frontend/src/styles/defect.css、CHANGELOG.md
- 影响：纯前端改动，已 `npm run build`，刷新即可。回归：check_panel_fold 全过、check_vue_defect_ui 46/0、1280 / 1100 / 1024 / 960 无横向溢出实拍，暗 / 浅双主题截图已更新到 ui-v19 落地截图。


## 2026-12-25 17:30 · 新增 · UI 走查模块：线上页面对着 Figma 的「双生对位」走查表

- 内容：工作台新增第 14 个页签「UI 走查」（工具箱组，自测之后），按效果原型 ui-v20 方案 A 落地。① 任务带：页面/模块名 + 线上地址 + 视口 + Figma 节点 + 走查时间/耗时 + KPI（走查项 / 一致 / 偏差 / 无法判断）+ 参数抽屉 / 重新走查。② 双生对位工作区：左 Figma 节点渲染图、右线上页面截图（中间对位轴），偏差钉按元素 bbox 钉在截图上（红=偏差 / 绿=一致 / 黄=无法判断），支持并排 / 叠加 / 差异三种模式与「差异标注 / 8px 网格」开关；下方选中项详情条给「设计值 → 线上实测 + 差值 + 说明 + 修复建议 CSS + 元素定位」。③ 右侧走查清单：按样式 / 交互分组（组头带三态计数），筛选 全部 / 样式 / 交互 / 偏差，点条目或钉互相对应；忽略某条（落盘、KPI 与「转 N 条偏差」同步扣掉）、转缺陷（复制该条 / 全部偏差的 Markdown 描述，贴到 ONES 即可建单）、导出报告（Markdown 附件：判定表 + 口径 + 证据图链接）。④ 没跑过时是空态（不补假数据），点「开始走查」缺参数会先弹参数抽屉。
- 做法：① 后端 `scripts/uiwalk.py`：Figma 取稿（`FigmaClient.fetch` 解析 TEXT 节点字号/字重/颜色/宽 + 新增 `render_image` 拉节点渲染图）→ Playwright 开线上页面（持久 profile 沿用登录态，等 SPA 挂载稳定后截视口图）→ 样式比对（按文本内容锚定页面叶子元素，**用 Range 量文本实际宽**而不是元素盒宽，否则块级元素全是假阳性；先对设计稿全部文本候选做命中筛选，命中不够才补少数「找不到 → 无法判断」）→ 交互核验（可点击元素 hover 前后 computed style 变化实测，**不点击**避免线上写操作；Figma interactions 里声明了 hover 才判一致/偏差，静态稿一律「无法判断」）→ 报告落 `artifacts/uiwalk/last.json`（只留最新一份），`screenshots/uiwalk_*.png` 每次重跑清掉上一轮（不越堆越多）。② 路由 `web/routers/uiwalk.py`：`POST /api/uiwalk/run`（占全局运行槽位、阶段进度进 `/api/run/status`）、`GET /api/uiwalk/latest`、`POST /api/uiwalk/ignore`、`GET /api/uiwalk/export`；`web/params_schema.py` 新增 uiwalk 6 项参数（uwUrl / uwFigma / uwScope / uwViewport / uwChecks / uwLimit，抽屉里仍由 ParamField 渲染）。③ 前端 `useUiwalk.js`（模块级单例 + 表单落 localStorage）+ `UiwalkPane.vue` + `styles/uiwalk.css`（全走现有颜色令牌，明暗主题可用；窄容器任务带换行、两栏叠一列）；`tabs.js` / `App.vue` / `main.js` / `api/client.js` 接线。④ 不调大模型：结论全部来自页面 computed style 与 hover 实测，口径写进报告 notes（位置 x/y、容器间距/圆角/投影暂不比）。
- 文件：scripts/uiwalk.py、scripts/figma_fetcher.py、web/routers/uiwalk.py、web/server.py、web/state.py、web/params_schema.py、frontend/src/views/UiwalkPane.vue、frontend/src/composables/useUiwalk.js、frontend/src/styles/uiwalk.css、frontend/src/components/tabs.js、frontend/src/App.vue、frontend/src/main.js、frontend/src/api/client.js、frontend/src/composables/useLogs.js、tests/check_uiwalk.py、tests/check_vue_uiwalk_ui.py、tests/check_vue_migration.py、tests/check_vue_shell_ui.py、tests/check_params_schema.py、tests/check_vue_all.py、tests/suite_pytest.py、frontend/src/styles/defect.css、README.md、CHANGELOG.md
- 影响：需重启后端（新增路由）、前端已 `npm run build` 后刷新即生效。只读采证：不改目标仓库、不写线上环境。回归：check_uiwalk 全部通过（口径自检）；check_vue_uiwalk_ui 全部通过（空态 / 参数抽屉 / KPI / 钉 / 模式 / 筛选 / 忽略落盘 / 导出 / 刷新保留 / 窄屏无溢出 / 零 pageerror）；check_vue_migration、check_vue_shell_ui、check_params_schema 通过；check_vue_all 其余 17 项通过。顺手修了 check_vue_shell_ui 的陈旧断言（chat「线索与产出物」须先点开、reqdev 按钮改「仅生成代码」）并补了缺陷页 390 窄屏任务带换行；check_vue_all 里 check_layout_ui / check_vue_topbar_tabs / check_vue_chat_ui / check_vue_team_ui 4 项为历史陈旧用例（HEAD 同样失败，与本次无关）。

## 2026-12-25 18:05 · 修复 · UI 走查空态右侧空出一大块：清单栏被全局 `.empty` 撑到第二行

- 内容：没跑过走查时的空态页，右边 304px 的「走查清单」栏不见了，左空态卡右侧空出一大块。现在恢复两栏：左空态卡 + 右走查清单 0 项，两栏合起来与任务带同宽。
- 做法：空态清单栏原先写成 `class="uw-rail empty"`，撞上了 style.css 里给整页空态用的全局工具类 `.empty { grid-column: 1 / -1; padding: 36px }` —— 它把右栏撵到第二行并撑满整行。改成模块自己的类名 `uw-rail-empty`（详情条的 `uw-det empty` 同理改 `uw-det-empty`，顺带摆脱了 36px 内边距与虚线框）；uiwalk.css 空态段补了「本模块不用全局 .empty」的注记。用例补两断言：空态两栏并排、合起来铺满任务带宽度。
- 文件：frontend/src/views/UiwalkPane.vue、frontend/src/styles/uiwalk.css、tests/check_vue_uiwalk_ui.py
- 影响：纯前端样式，已 `npm run build`，刷新即可。回归：check_vue_uiwalk_ui 全部通过。

## 2026-12-26 14:50 · 改进 · UI 走查：识别线上环境 500/502 与登录墙，不再拿错误页做比对

- 内容：线上地址返回 Whitelabel Error Page（HTTP 500）、接口 502 或跳登录页时，任务带下方直接给出醒目告警，写明主文档 / 接口状态码、最终地址与登录态原因，并声明「不是走查结论」；不再把错误页截图当成线上画面去比出几条「无法判断」。
- 做法：`scripts/uiwalk.py` 新增 `_diagnose_online`（按主文档状态码、错误页文案、登录跳转、>=400 接口响应汇出可执行的诊断），采证阶段拦截错误页并跳过样式 / 交互比对；`_safe_blank` 兼容 SPA 跳登录导致的 evaluate 上下文销毁竞态；报告 `online.http_errors` 留存失败接口。前端 `UiwalkPane.vue` 新增 `#uiwalk-alert` 告警条，`uiwalk.css` 配套样式。`check_uiwalk` 补 4 项诊断断言，`check_vue_uiwalk_ui` 补告警条断言。
- 文件：scripts/uiwalk.py、frontend/src/views/UiwalkPane.vue、frontend/src/styles/uiwalk.css、tests/check_uiwalk.py、tests/check_vue_uiwalk_ui.py
- 影响：后端重启、前端已 `npm run build` 后刷新即生效。回归：check_uiwalk、check_vue_uiwalk_ui 全部通过；用 `https://test-t-develop-oracle.cloudpivot.cn/admin/#/agent-design/eval-dataset` 实跑确认能明确报出目标环境的 HTTP 500 / 502。
