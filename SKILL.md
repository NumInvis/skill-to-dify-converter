---
name: skill-to-dify-converter
description: 将以脚本（TypeScript/Python/Shell 等）实现的自动化技能、agent 流程或批处理任务转换为 Dify 工作流 DSL（YAML）。当用户要求把脚本/skill/agent 迁移或转换为 Dify workflow、chatflow，或需要生成、审查、修复 Dify DSL YAML 文件时使用。
version: 4.0.0
author: NumInvis
---

# 脚本/Skill → Dify 工作流 DSL 转换指南

把命令行脚本或多步骤 agent 技能转换为可在 Dify 中导入运行的 Workflow/Chatflow DSL（YAML）。

## 开始前必须确认的信息

1. **源**：要转换的脚本/skill 目录路径
2. **目标 Dify 版本**（决定 DSL `version` 字段，见 [dsl-structure.md](references/dsl-structure.md)）
3. **运行环境**：Dify Cloud 还是自托管（决定 code 节点能否出网，见 [pitfalls.md](references/pitfalls.md) §沙箱）
4. **应用形态**：`workflow`（end 节点收尾，API 导向）还是 `chatflow`（answer 节点，对话导向）
5. **I/O 契约**：原脚本的实际入参出参（用于对齐 start/end 节点结构，不能凭猜测）

## 转换流程（6 步）

### Step 1：分析原始脚本

通读入口文件与所有步骤文件，产出：

- **步骤清单**：每步标注类型 —— `入参解析` / `HTTP 查询` / `HTTP 写入` / `LLM 调用` / `纯逻辑` / `条件分支` / `循环`
- **外部依赖清单**：所有 URL、环境变量、开关（如 mock 开关、超时配置）
- **I/O 契约**：入参字段、出参字段（含错误路径的返回结构）

### Step 2：划分节点

拆分原则：

- 每个**外部副作用**（一次 HTTP 调用、一次 LLM 调用）一个节点，便于单独观测与重试
- **确定性逻辑不进 LLM**：解析、校验、拼装、字段映射一律用 code 节点
- LLM 只做它必须做的事（理解、生成、抽取）
- 简单 `if/else` 优先在 code 节点内部处理；需要走不同下游分支时才用 `if-else` 节点

脚本模式 → 节点类型的完整映射见 [node-mapping.md](references/node-mapping.md)。

### Step 3：设计数据流与拓扑

- 默认**线性链**；并行分支只在确有需要时引入（多入边节点会等待全部上游完成）
- 规划每个 code/llm 节点的变量来源，保证"引用必有边"（见 [pitfalls.md](references/pitfalls.md) §拓扑）
- **节点 id 只用字母、数字、下划线**（如 `parse_input`、`llm_analysis`）。含连字符的 id 无法被 `{{#...#}}` 插值，这是最常见且最隐蔽的坑

### Step 4：生成 DSL YAML

按 [dsl-structure.md](references/dsl-structure.md) 的骨架生成，节点写法照抄 [node-patterns.md](references/node-patterns.md) 的模板。可参考 [examples/minimal-workflow.yml](examples/minimal-workflow.yml) 完整示例。

关键决策：

- DSL `version` 对齐目标 Dify 版本（旧 DSL 可导入新 Dify，反之需确认）
- 复杂 JSON 请求体：先在 code 节点拼成 JSON 字符串，http-request 节点用**单变量引用**作 body
- LLM 节点 `model.provider`/`name` 留空，导入后由使用者在 Dify 中选择

### Step 5：本地校验

```bash
python3 scripts/validate_dsl.py output.yml
```

校验内容：YAML 语法、Python 代码编译、节点 id 合法性、边-变量一致性、prompt 插值引用可达性、输出类型枚举、env 引用闭环等。全部通过后再导入。

### Step 6：导入与联调

按 [checklist.md](references/checklist.md) 逐项核对：环境变量是否带入、LLM 模型是否选择、从开始节点跑完整流程、逐节点核对输入输出、最终输出对齐原始 I/O 契约。

## 核心原则（TOP 6，按踩坑频率排序）

1. **prompt 插值有效，但 id 不能含连字符**。`{{#node_id.var#}}` 在 LLM prompt、HTTP body 等模板位置都会被运行时插值；但插值正则只认 `[a-zA-Z0-9_]`，id 含 `-` 时静默替换失败。节点 id 一律用下划线命名。
2. **节点失败靠 `raise`，不靠返回 error 字段**。返回 `{error: "..."}` 只是普通数据下传；要中断流程必须抛异常，或配置节点级 `error_strategy`（`fail-branch`/`default-value`）。数据拉取失败必须 fail-fast，禁止把空数据传给 LLM 制造幻觉。
3. **code 节点网络受限**。Dify Cloud 沙箱禁网；自托管 Docker 默认经 SSRF 代理出网（内网地址会被拦）。HTTP 调用**优先用 http-request 节点**；code+urllib 仅作自托管环境下的备选。
4. **JSON body 是"先插值、后整体 parse"**。把整个请求体在 code 节点拼成 JSON 字符串，body 里写单个 `{{#node.payload_json#}}` 引用即可，无双重编码；但 boolean 变量插值结果是 Python 风格 `True/False`（非法 JSON），拼 JSON 时必须在 code 节点内完成序列化。
5. **DSL version 对齐目标实例**。`0.1.5`~`0.7.0` 对应 Dify 0.6.x~1.16.x；高版本 DSL 导入低版本 Dify 会挂起待确认。不确定目标版本时用 `0.3.0`（兼容面最广）。
6. **输出结构对齐真实 I/O 契约**。end/answer 节点的输出字段必须与原始脚本的出参完全一致，错误路径的结构也要一致。

## 参考文档

| 文档 | 内容 |
|------|------|
| [dsl-structure.md](references/dsl-structure.md) | DSL 骨架规范：version 对照表、features、环境变量、节点/边结构、变量引用机制 |
| [node-mapping.md](references/node-mapping.md) | 脚本模式 → Dify 节点类型映射与拆分原则 |
| [node-patterns.md](references/node-patterns.md) | 各类节点的通用 YAML/Python 模板 |
| [pitfalls.md](references/pitfalls.md) | 避坑清单（按类别组织，含报错→修复速查表） |
| [checklist.md](references/checklist.md) | 转换全过程检查清单 |
| [examples/minimal-workflow.yml](examples/minimal-workflow.yml) | 完整可导入的最小示例 |
| [scripts/validate_dsl.py](scripts/validate_dsl.py) | DSL 本地校验脚本 |

## 关键约束速查

- `code_language: python3`（值必须是 `python3` 或 `javascript`，不是 `python`）
- code 输出类型枚举：`string`/`number`/`boolean`/`object`/`array[string]`/`array[number]`/`array[object]`/`array[boolean]`（无 `integer`、`bool`）
- start 输入类型：`text-input`/`paragraph`/`number`/`select`/`file`/`file-list`/`checkbox`（无 `integer`）
- 环境变量在 `workflow.environment_variables`（非顶层），必填 `name`/`value_type`/`value`
- prompt 用 `|` 块标量保留换行；`prompt_template` 条目不加 `id` 字段
- `completion_params` 必须含 `max_tokens`
- 变量引用格式：`{{#node_id.var#}}`（模板位置）与 `[node_id, var]`（selector 位置，二元数组）
- `features: {}` 即可导入，不需要从模板复制大段配置
- workflow 用 `end` 节点收尾；chatflow 用 `answer` 节点
