# 原始脚本 → Dify 节点映射参考

## 节点类型速查

| Dify 节点类型 | 用途 | 对应原脚本能力 |
|---------------|------|----------------|
| `start` | 定义工作流输入 | 脚本 CLI 入参 / stdin |
| `end` | 定义工作流输出 | 脚本 stdout 输出 |
| `code` | Python 3 代码 | 数据处理、校验、组装、HTTP 直发 |
| `llm` | 调用大语言模型 | `context.llm.invoke` |
| `http-request` | 调用外部 API（查询类） | `fetch()` GET/简单 POST |
| `if-else` | 条件分支 | `if/else`（简单条件建议在 code 中处理） |

## 原始脚本各步骤的典型映射

### 入参校验步骤

```
原脚本: process.ts 中 validate 逻辑
  ↓
Dify: code 节点
  - 输入: start 节点的变量
  - 输出: valid (boolean), error (string), 各解析后字段
```

### 数据获取步骤

```
原脚本: stepX-fetch-xxx.ts 中 fetch() 调用
  ↓
Dify: http-request 节点（查询类）
  - URL: {{#env.BASE_URL#}}/path
  - Body: json 类型, text data item
  - 或 code 节点（保存类，用 urllib）
```

### LLM 分析步骤

```
原脚本: stepX-analysis.ts 中 LLM 调用
  ↓
Dify: llm 节点
  - System prompt: 从 rules.md 提取，用 | 保留换行
  - User prompt: 引用上游节点的输出变量
  - Model: 按需配置
```

### 结果处理步骤

```
原脚本: stepX-build-response.ts 中数据组装
  ↓
Dify: code 节点
  - 输入: 上游各节点输出
  - 处理: JSON 校验、字段匹配、数据拼接
  - 输出: 所有声明的字段（包括错误分支）
```

### 数据保存步骤

```
原脚本: step5 中 POST /ai/saveData
  ↓
Dify: code 节点（不是 http-request！）
  - 用 urllib.request 直发
  - 本地校验 encounterId/evaluationId 等关键字段
  - 输出: success, status_code, body, error, request_body
```

## 典型 DSL 文件结构

```yaml
app:
  name: "技能名称"
  description: "功能描述"
  mode: workflow

kind: app
version: "0.1.5"

environment_variables:
  - name: BASE_URL
    value_type: string
    value: ""

workflow:
  features:
    # ... 标准配置，从模板复制 ...

  graph:
    edges:
      # 节点连接关系

    nodes:
      # 从 start 到 end 的所有节点
```

## 参考 DSL 文件

- **整体风险分析**：`../../overall-risk-dify-workflow.yml`
- **早期预警**：`../../critical-assessment-dify-workflow.yml`

这两个文件是经过多轮调试后确认可用的最终版本，转换新 skill 时优先参考它们的结构和写法。
