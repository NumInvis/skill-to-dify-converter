# Dify DSL 结构规范

> 基于 Dify 1.x（截至 1.16.x）源码与官方文档核实。生成 DSL 前必读。

## 顶层骨架

```yaml
app:
  name: 应用名称
  mode: workflow            # workflow | chatflow
  icon: 🤖
  icon_background: '#FFEAD5'
  description: 一句话描述
kind: app
version: "0.3.0"            # 见下方版本对照表
workflow:
  features: {}              # 空对象即可导入
  environment_variables: [] # 环境变量（非顶层！）
  conversation_variables: [] # chatflow 会话变量，可选
  graph:
    nodes: []
    edges: []
```

## version 字段与导入兼容性

| Dify 版本 | DSL version |
|-----------|-------------|
| 0.6.x ~ 1.1.0 | 0.1.5 |
| 1.3.0 | 0.2.0 |
| 1.4.0 ~ 1.5.0 | 0.3.0 |
| 1.7.0 | 0.3.1 |
| 1.9.0 | 0.4.0 |
| 1.10.0 ~ 1.11.x | 0.5.0 |
| 1.13.0 ~ 1.15.0 | 0.6.0 |
| 1.16.0+ | 0.7.0 |

导入规则（Dify 端行为）：

- **旧 DSL → 新 Dify**：可导入（次版本更低时带警告）
- **新 DSL → 旧 Dify**：挂起待用户确认，可能失败
- 缺失 `version` 自动按 `0.1.0` 处理；缺失 `kind` 自动补 `app`
- **不确定目标版本时用 `0.3.0`**，兼容面最广
- DSL 文件大小上限 10MB

## features 块

`features: {}` 即可通过导入。仅在用到对应能力时才补键（如 `file_upload`、`opening_statement`、`suggested_questions_after_answer`、`text_to_speech` 等）。不要从旧模板复制整段 features。

## 环境变量

```yaml
workflow:
  environment_variables:
    - id: env-base-url        # 可选（缺省自动生成 uuid），建议显式给
      name: BASE_URL          # 必填
      value_type: string      # 必填：string | secret | number | boolean | object | array[...]
      value: 'https://api.example.com'  # 必填；URL/数字/布尔建议加引号
      description: 后端服务地址         # 可选，≤255 字符
```

要点：

- 引用方式：模板位置 `{{#env.BASE_URL#}}`；selector 位置 `["env", "BASE_URL"]`
- `secret` 类型导出 DSL 时**默认不含明文**，分发 DSL 时用 secret 存密钥
- 会话变量（`conversation_variables`，chatflow 专用）引用前缀为 `conversation`
- 系统变量前缀 `sys`（如 `{{#sys.query#}}`、`{{#sys.user_id#}}`）

## 节点公共字段

后端只强校验两项：**`id`** 和 **`data.type`**。其余字段的作用：

| 字段 | 必需性 | 说明 |
|------|--------|------|
| `id` | **必填** | 只用字母/数字/下划线，≤50 字符（见下方插值限制） |
| `data.type` | **必填** | 节点类型枚举 |
| `data.title` | 建议 | 画布显示名 |
| `position` / `position_absolute` | 建议 | 缺失可导入，但画布布局混乱 |
| `width` / `height` | 可选 | 与 `position` 平级，纯画布字段 |
| `type: custom`、`selected`、`sourcePosition`/`targetPosition` | 可选 | 纯前端字段，缺失不影响导入 |

### 节点 id 命名（极其重要）

`{{#...#}}` 插值的 selector 正则为 `#[a-zA-Z0-9_]{1,50}(\.[a-zA-Z_][a-zA-Z0-9_]{0,29}){1,10}#`：

- **连字符 id（如 `node-parse-input`）无法被插值**，静默替换为空/字面文本
- 一律使用下划线命名：`parse_input`、`fetch_data`、`llm_analysis`、`save_result`

## 节点类型枚举

常用（workflow 与 chatflow 通用）：

| type | 用途 |
|------|------|
| `start` | 定义输入（新版 UI 称 User Input，DSL 中仍为 `start`） |
| `llm` | 大模型调用 |
| `code` | Python3/JavaScript 沙箱代码 |
| `http-request` | HTTP 调用 |
| `if-else` | 条件分支 |
| `template-transform` | Jinja2 模板拼接 |
| `variable-aggregator` | 多分支汇聚为一个变量 |
| `question-classifier` | 问题分类（chatflow 常用） |
| `parameter-extractor` | LLM 参数抽取 |
| `iteration` | 对数组逐元素执行子图 |
| `loop` | 循环执行子图直到满足条件 |
| `knowledge-retrieval` | 知识库检索 |
| `document-extractor` / `list-operator` | 文件内容抽取 / 数组过滤 |
| `tool` / `agent` | 插件工具 / Agent 策略 |
| `human-input` | 人工介入（1.9+） |

收尾节点：**workflow 用 `end`**；**chatflow 用 `answer`**（可流式输出，一个 chatflow 可多个）。`variable-assigner`（v2 为 `assigner`）写会话变量，仅 chatflow。

### start 节点输入变量类型

`text-input`（≤256 字符）、`paragraph`（不限长）、`number`、`select`、`file`、`file-list`、`checkbox`。**没有 `integer`**，数字一律 `number`。

```yaml
- id: start
  data:
    type: start
    title: 开始
    variables:
      - variable: input_json
        label: 输入数据
        type: paragraph
        required: true
        max_length: 48000
```

## 边结构

运行时只需要 `source`、`target`、`sourceHandle`（缺省 `"source"`），`id` 由运行时重新生成。为兼容前端画布，建议带上完整形态：

```yaml
- id: edge-1
  source: parse_input
  target: fetch_data
  sourceHandle: source
  targetHandle: target
  type: custom
  zIndex: 0
  data:
    sourceType: code
    targetType: http-request
    isInIteration: false
    isInLoop: false
```

分支出口通过 `sourceHandle` 区分：

| 节点 | sourceHandle 值 |
|------|-----------------|
| if-else | `true` / `false`（多 case 时为 case id） |
| question-classifier | 类别 id |
| 配置了 error_strategy 的节点 | `success-branch` / `fail-branch` |
| 普通节点 | `source` |

多入边语义：节点等待**全部**上游完成后才执行。跳层"快捷边"会让下游拿到不一致的数据，默认保持线性链。

## dependencies 字段

可选。导出时 Dify 会从 tool/llm 等节点自动提取插件依赖（`langgenius/xxx`）。手写 DSL 时整个 `dependencies` 块可以省略；缺失依赖插件时导入仍可完成（界面上提示未安装）。

## 变量引用机制（三种位置）

1. **模板插值**：prompt、URL、body 等字符串里写 `{{#node_id.var#}}`，运行时按规则字符串化：
   - object → 紧凑 JSON（`ensure_ascii=False`）
   - boolean → Python 风格 `True`/`False`（**不是** JSON 的 `true/false`，拼 JSON 时的坑）
   - 空数组 → 空字符串
2. **selector 数组**：code 节点 `variables[].value_selector: [node_id, var_name]`，必须是**二元数组**
3. **特殊前缀**：`env`（环境变量）、`conversation`（会话变量）、`sys`（系统变量）

LLM 节点另有 `{{#context#}}` 便捷变量：配 `context.enabled: true` + `context.variable_selector` 后，prompt 中的 `{{#context#}}` 被替换为该变量内容。适合注入检索结果或大段动态数据；普通的少量变量直接用 `{{#node_id.var#}}` 插值即可。

## 导出物的跨环境注意事项

- `secret` 环境变量导出不含明文，导入后需重填
- knowledge-retrieval 的 `dataset_ids` 按工作区加密，跨工作区导入后需重选知识库
- tool/agent 节点的 `credential_id` 导出时被剔除，导入后需重新授权
