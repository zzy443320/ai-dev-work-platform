# 扩展能力重构方案

[打开效果 HTML](extensions.html) · [模块总览](index.html)

## 重构前的入口

正式入口仍为 ExtensionsPane，现有 Skill 和 MCP 分区均已具备编辑能力。

## 本轮目标

查看扩展生效范围时，快速区分已启用、未验证和检查失败。

## 页面与操作流程

Skill、MCP 共享列表与详情，扩展作用域和启用状态直接出现在列表。右侧放内容摘要、连接检查和错误反馈。

## 实现路径

`ExtensionsPane.vue` 保留 `useExtensions.js` 的读写与检查能力，以及 `useModuleParams.js`、`ParamDrawer.vue` 的模块参数入口。把卡片状态与测试结果按扩展 ID 绑定。

## 接入后的验收条件

切换扩展时保留各自作用域。MCP 检查失败只更新检查状态，并展示脱敏原因。编辑或移除操作遵循已有确认与保存约定。

## HTML 试用

切换 Skill / MCP，执行 MCP 示例检查。

效果稿使用示例数据，交互在浏览器本地运行。
