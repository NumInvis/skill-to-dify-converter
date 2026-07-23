# 脚本模式 → Dify 节点映射

## 映射总表

| 脚本中的模式 | Dify 节点 | 说明 |
|--------------|-----------|------|
| CLI 参数 / stdin / 配置文件输入 | `start` | 每个入参一个变量；长 JSON 入参用 `paragraph` |
| stdout / 返回值 / 写结果文件 | `end`（workflow）/ `answer`（chatflow） | 输出结构与原脚本出参契约一致 |
| `fetch()` GET、简单 POST 查询 | `http-request` | URL 用 `{{#env.BASE_URL#}}/path` |
| 复杂 JSON body 的 POST（写入/保存类） | `code`（拼 payload）→ `http-request`（单变量 body） | 见 node-patterns.md "保存类"模板 |
| 多接口并发拉取 + 聚合 | 单个 `code` 节点循环调用（仅自托管）或多个 `http-request` 并行 + `code` 聚合 | 云版 code 节点禁网，只能后者 |
| LLM 调用（`llm.invoke` 等） | `llm` | system 内联写死，动态数据用插值/context 传入 |
| 数据解析、校验、拼装、字段映射 | `code` | 确定性逻辑永远不进 LLM |
| 简单 `if/else`（只影响值） | `code` 内部三元/分支 | 不值得单开节点 |
| 影响下游走向的 `if/else` | `if-else` | 分支边用 `sourceHandle: true/false` |
| 对数组逐元素处理（`for x in list`） | `iteration` | 子图内可用 code/llm/http 等 |
| 直到满足条件的重试/轮询 | `loop` | 注意设置退出条件防死循环 |
| 正则提取/文本模板拼接 | `code` 或 `template-transform` | 后者是 Jinja2，适合纯文本拼接 |
| 外部命令行工具/API SDK | `tool`（插件）或 `http-request` | 沙箱内不能执行系统命令 |

## 典型步骤映射

### 入参解析

```
原脚本: 入口处的参数校验与 JSON 解析
  ↓
code 节点
  - 输入: start 的原始变量
  - 处理: 健壮 JSON 提取（兼容代码块/前缀文本/转义）、必填字段校验
  - 输出: valid (boolean), 各解析后字段, 规整后的 input_json
  - 失败: raise（fail-fast）
```

### 数据获取

```
原脚本: fetch() 拉取外部数据
  ↓
单接口简单查询 → http-request 节点
多接口 + 聚合 + 解包 envelope → 多个 http-request 并行 → code 聚合
  - URL 用 {{#env.XXX_BASE_URL#}} 拼接，不写死
  - 请求体字段结构以真实 API 文档/原脚本 fetch 调用为准，不凭猜测
  - 失败必须中断（http-request 配 error_strategy，或 code 内 raise）
```

### LLM 分析

```
原脚本: 拼 messages → llm.invoke()
  ↓
llm 节点
  - system prompt: 指令部分用 | 块标量内联写死
  - 动态数据: 少量变量直接 {{#node_id.var#}} 插值；
    大段数据用 context.enabled + {{#context#}}
  - model.provider/name 留空，导入后由使用者选择
  - 需要 JSON 输出: 优先 structured_output；或在 prompt 中强约束 + 下游 code 节点校验
```

### 结果处理

```
原脚本: 解析 LLM 输出、字段匹配、组装响应
  ↓
code 节点
  - 去 markdown 代码块 → 提取 JSON → 校验必填字段
  - 关键词匹配/映射等启发式逻辑放这里，不进 LLM prompt
  - 输出所有声明字段；失败 raise
```

### 结果写入/保存

```
原脚本: POST 写入接口
  ↓
code 节点拼 payload_json（json.dumps 完成序列化）
  → http-request 节点，body.type: json，data 单条 value: {{#node.payload_json#}}
  - 本地先校验关键字段非空
  - 失败中断流程（除非业务明确要求保留部分结果）
```

## 节点拆分原则

1. **一个外部副作用一个节点**：每次 HTTP 调用、每次 LLM 调用独占一个节点，便于在 Dify 运行日志里单独观测输入输出。
2. **确定性逻辑不进 LLM**：解析、校验、映射、聚合一律 code 节点。LLM 只做理解/生成/抽取。
3. **静态内容不进 user prompt**：长规则、字典、枚举表要么放 system prompt 内联，要么放 code 节点后处理，不要塞进动态数据里浪费 token。
4. **拓扑默认线性**：多入边节点会等待全部上游，跳层快捷边会造成数据不一致。并行只用于真正独立的拉取分支，汇聚后再进 LLM。
5. **环境变量外置一切环境相关值**：base URL、开关、超时、桶路径等全部进 `environment_variables`，节点内零硬编码。
