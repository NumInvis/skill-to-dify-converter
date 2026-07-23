# 避坑清单

> 按类别组织，转换前通读一遍，生成 DSL 后逐项核对。文末附报错速查表。

## 一、变量插值（最高频）

### 1.1 节点 id 含连字符 → 插值静默失败

`{{#node-id.var#}}` 的 selector 正则只接受 `[a-zA-Z0-9_]`（节点 id 段 ≤50 字符，路径段 ≤30 字符，最多 10 级）。id 含 `-` 时整个引用**不被识别**，表现为 prompt 里出现字面文本或变量为空，无任何报错。

**规则：节点 id 一律用下划线命名**（`parse_input`，不是 `node-parse-input`）。这也适用于 value_selector 数组——虽然 selector 数组形式不受正则限制，但统一命名避免两处不一致。

### 1.2 插值的字符串化规则

| 变量类型 | 插值结果 | 坑 |
|----------|---------|-----|
| string | 原样 | 含引号/换行时可能破坏所在的 JSON 模板 |
| object | 紧凑 JSON 字符串 | 无双重编码，可安全嵌入 json body |
| boolean | `True`/`False`（Python 风格） | **非法 JSON**，不要直接插值进 json body |
| 空数组 | 空字符串 | 拼 JSON 时在 code 节点内 `json.dumps` |
| 数组 | JSON 字符串 | 同 object |

**规则：凡是进 JSON 结构的数据，都在 code 节点内用 `json.dumps` 完成序列化，模板位置只放单个字符串变量。**

### 1.3 value_selector 必须是二元数组

```yaml
# ❌ 缺字段名 / 多余字段
- variable: payload
  value_selector: [build_payload]
  value: null

# ✅ 正确
- variable: payload
  value_selector: [build_payload, payload_json]
```

## 二、错误处理语义

### 2.1 返回 error 字段 ≠ 节点失败

code 节点返回 `{"error": "..."}` 只是普通输出数据，流程照常继续。要让节点失败只有两条路：

1. **`raise` 抛异常** → 节点失败，流程中断（或走 `error_strategy` 配置的失败分支）
2. 配置 `error_strategy: fail-branch` / `default-value`

### 2.2 数据拉取必须 fail-fast

数据获取失败（HTTP 错误、解析失败、业务码异常）时如果吞错返回空数据，LLM 会基于空输入产出幻觉内容，且流程显示"成功"。

| 失败类型 | 处理 |
|----------|------|
| HTTP 4xx/5xx/超时 | 中断（raise / fail-branch） |
| JSON 解析失败 | 中断 |
| 业务码非成功 | 中断 |
| 成功但记录为空 | **不算失败**，继续（空数据是合法业务状态，但要在 prompt 中告知 LLM"数据为空时不编造"） |
| 缺必填入参 | 中断 |

自检：转换后检查每个含 HTTP 调用的节点，失败路径必须有 raise 或 fail-branch，不能只有"返回 error 字段"。

## 三、code 节点沙箱

- **网络**：Dify Cloud 禁网；自托管 Docker 默认允许，但流量走 SSRF 代理（内网 IP 段会被拦截）。HTTP 调用优先用 http-request 节点
- **文件系统/系统命令**：禁止
- **可用依赖**：仅沙箱预装包；标准库中 `json`/`re`/`datetime`/`urllib`/`math` 等可用，`requests` 视沙箱版本而定
- **超时**：执行超时默认约 60s（自托管可调）；http-request 节点超时单独配置
- **输出限制**（超限抛 OutputValidationError）：
  - 字符串 ≤ 400,000 字符
  - 数组长度：string/object ≤ 30 元素，number ≤ 1000
  - 嵌套深度 ≤ 5 层；数字范围 ±2^63
  - 大数组分批处理或在 code 内 `json.dumps` 成字符串输出
- **嵌套函数作用域**：如遇嵌套函数内 `NameError: name 're' is not defined`，在该函数内部重新 `import`（沙箱作用域与标准 Python 有差异）
- `code_language` 只接受 `python3` | `javascript`（不是 `python`）
- 输出类型枚举：`string` `number` `boolean` `object` `array[string]` `array[number]` `array[object]` `array[boolean]`（**无 `integer`、`bool`**）
- 所有 return 分支必须包含全部声明的输出字段（default-value 策略除外）

## 四、http-request 节点

- body type 枚举：`none` `form-data` `x-www-form-urlencoded` `raw-text` `json` `binary`（**没有 `raw`**）
- json body 的 data item type 只有 `text` / `file`
- json body 处理流程：整体字符串先做 `{{#...#}}` 替换 → JSON 修复 → parse。单个预拼好的 JSON 字符串变量作 body 是最稳的模式
- 简单查询可直接内联 JSON 模板，但值里有引号/换行/布尔时改用预拼模式
- 响应：`status_code`/`body`/`headers`/`files`；二进制响应自动进 `files`
- 鉴权：`no-auth` / `api-key`（basic/bearer/custom），密钥放 secret 环境变量
- 修改节点类型后，**同步修改边的 `data.sourceType`/`targetType`**（否则前端显示异常）

## 五、LLM 节点

- `model.provider`/`name` 留空，导入后由使用者选择；但**导入后必须选模型**，否则无法运行
- `completion_params.max_tokens` 必填（缺失报 Missing required arguments）
- prompt 用 `|` 块标量保留换行（`>-` 会折叠换行）
- `prompt_template` 条目不加 `id` 字段
- 指令内联在 system prompt；user 只放动态数据；静态长文本（规则、字典）不进 user prompt
- JSON 输出：优先 `structured_output`（JSON Schema）；不支持的模型用 prompt 约束 + 下游 code 节点校验（去代码块 → 提取 → 校验字段 → 失败 raise）
- 大段数据用 `context.enabled: true` + `variable_selector` + prompt 内 `{{#context#}}`

## 六、DSL 结构与导入

- `version` 对齐目标 Dify 版本；不确定用 `0.3.0`。高版本 DSL 导入低版本 Dify 会挂起
- 环境变量放 `workflow.environment_variables`（不是顶层），必填 `name`/`value_type`/`value`
- 环境变量的 URL/数字/布尔 `value` 加引号，避免 YAML 解析歧义
- `features: {}` 即可，不要复制大段模板配置
- `icon` 值含冒号必须加引号：`icon: 'emoji: 🤖'`
- 开关类环境变量（如 `USE_REAL_API`）默认值与原脚本配置一致，不随意翻转
- 环境相关的值（URL、路径、超时、开关）全部外置为环境变量，节点内零硬编码
- 原脚本的接口请求体字段、method、时间范围参数等以原脚本/API 文档为准逐项核对，不凭猜测

## 七、拓扑与边

- **边-变量一致性**：每个 code/llm 节点引用的上游节点必须在其祖先链上（有边可达）。引用无边 = 变量为空 = 静默失败。生成后必须跑 `scripts/validate_dsl.py`
- 多入边 = 等待全部上游完成。跳层"快捷边"会让下游拿到不一致数据，默认线性链
- 并行分支只用于真正独立的拉取；汇聚用多入边或 `variable-aggregator`
- 分支边写 `sourceHandle`：if-else 用 `true`/`false`，失败分支用 `success-branch`/`fail-branch`
- 输出结构对齐原始 I/O 契约：end/answer 的字段集合、命名、嵌套结构与原脚本出参完全一致，含错误路径
- 如果原脚本在 LLM 之后还有**第二次写入**（保存分析结果），DSL 必须包含对应的第二个保存节点——逐步骤对照原脚本，不遗漏副作用

## 报错速查表

| 报错/现象 | 原因 | 修复 |
|-----------|------|------|
| `code_language Field required` / `Input should be 'python3' or 'javascript'` | 写了 `code_languages` 或值是 `python` | `code_language: python3` |
| `invalid type for code output` / `Input should be 'boolean'` | 输出类型写了 `integer`/`bool` | 改 `number`/`boolean` |
| `Missing required arguments; Expected ... 'max_tokens'` | LLM 缺 max_tokens | `completion_params` 补 `max_tokens` |
| `body.type Input should be ... input_value='raw'` | 不存在的 body 类型 | 用 `raw-text` 或 `json` |
| `body.data.0.type Input should be 'file' or 'text'` | data item 写了 `json` | 改 `text` |
| prompt 里出现字面 `{{#...#}}` 文本 | 节点 id 含连字符 | id 改下划线命名 |
| 变量值为空但流程无报错 | 引用节点不在祖先链（缺边） | 补边，跑 validate_dsl.py |
| `mapping values are not allowed here` | `icon: emoji: 🤖` 冒号未加引号 | `icon: 'emoji: 🤖'` |
| code 节点报环境变量为空 | 环境变量缺 `name`/`value`，或引用名拼写不一致 | 核对 `environment_variables` |
| HTTP body 到后端变成转义字符串 | 在 json body 里嵌套手写了多层引号 | 改单变量预拼模式 |
| body 里出现 `True`/`False` | boolean 变量直接插值 | 在 code 节点内序列化 |
| code 节点网络超时/连接拒绝 | 云版沙箱禁网 / SSRF 代理拦内网 | 改 http-request 节点 |
| `NameError: name 're' is not defined`（嵌套函数内） | 沙箱作用域差异 | 嵌套函数内部重新 import |
| `AttributeError: 'list' object has no attribute 'join'` | 对列表调 `.join()` | `"\n".join(list)` |
| `OutputValidationError` | 输出超大小/数组超限 | 压缩输出，大数组转 JSON 字符串 |
| 导入后工具/知识库节点报错 | `credential_id`/`dataset_ids` 不跨环境 | 重新授权/重选知识库 |
| 导入挂起不完成 | DSL version 高于 Dify 版本 | 降 version 或升级 Dify |
