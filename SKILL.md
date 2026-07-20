---
name: skill-to-dify-converter
description: 将现有的 TypeScript 技能脚本（process.ts + step*.ts）转换为 Dify 工作流 DSL YAML 文件。调用时需告知要转换的 skill 目录路径。
version: 1.1.0
author: oz-agent
---

# TypeScript Skill → Dify 工作流 DSL 转换指南

## 场景说明

当需要把一个 TypeScript 技能（包含 `process.ts` 总调度 + 多个 `step*.ts` 步骤脚本）迁移到 Dify 平台时，使用本技能生成符合 Dify 规范的 DSL YAML 文件。

## 调用方式

调用本 skill 时，需要告知：
1. **要转换的 skill 目录路径**（如 `overall-risk/` 或 `critical-assessment/`）
2. **特殊需求**（如有，如自定义模型、额外环境变量等）

---

## 工作流程

共 5 步：

### Step 1：分析原始 Skill 结构

读取目标 skill 目录下的以下文件：

| 文件 | 是否必须 | 作用 |
|------|---------|------|
| `SKILL.md` | ✅ 必须 | 技能描述、入参出参定义 |
| `scripts/process.ts` | ✅ 必须 | 总调度脚本，定义步骤顺序和依赖关系 |
| `scripts/step*.ts` | ✅ 必须 | 各步骤的具体实现 |
| `references/url.md` | ✅ 必须 | 接口地址配置 |
| `references/rules.md` | 可选 | 业务规则（LLM prompt 内容来源） |

**如果某个文件不存在**：
- 缺少 `rules.md`：LLM 的 system prompt 需要从代码中的 prompt 字符串提取
- 缺少 `url.md`：接口地址可能硬编码在脚本中，需要提取出来作为环境变量

**输出**：整理出步骤清单，格式如下：

```
步骤1: [类型] 描述
  - 输入: xxx
  - 输出: xxx
  - 依赖: 无（或依赖步骤X）

步骤2: [类型] 描述
  ...
```

类型标注为以下之一：`HTTP查询`、`HTTP保存`、`LLM调用`、`纯逻辑处理`。

### Step 2：设计 Dify 节点映射

**节点类型映射规则**：

| 原脚本模式 | Dify 节点类型 | 判断依据 |
|-----------|-------------|---------|
| `fetch()` GET 或简单 POST（查询数据） | `http-request` | 只读取数据，不修改 |
| `fetch()` POST 保存/写入数据 | `code`（urllib 直发） | 写入数据到后端，见 Step 4 |
| 调用 LLM（`context.llm.invoke`） | `llm` | 有 system prompt + user prompt |
| 纯数据处理/校验/组装/JSON提取 | `code` | 无外部调用，纯计算 |
| 条件判断（简单 if/else） | 在 `code` 中处理 | 不建议单独用 if-else 节点 |
| 工作流开始 | `start` | 定义输入变量 |
| 工作流结束 | `end` | 定义输出变量 |

**如何判断"保存类"接口**：
- 接口路径包含 `save`、`create`、`update`、`insert`、`write` 等关键词
- 接口功能是"将分析结果/评估数据写入后端数据库"
- 原始脚本中该步骤后面通常还有"拼接最终返回结构"的逻辑

**如何判断"查询类"接口**：
- 接口路径包含 `get`、`fetch`、`query`、`list`、`search` 等关键词
- 接口功能是"从后端读取数据"
- 原始脚本中该步骤只是获取数据供后续步骤使用

**并行识别**：如果 `process.ts` 中多个 step 之间无数据依赖关系（如同时获取患者信息和风险数据，互不依赖），在 Dify 中用多条边从同一节点出发实现并行。

**Node ID 命名规范**：

```
node-start              # 开始节点
node-validate           # 入参校验
node-patient-info       # 获取患者信息（用功能命名）
node-risk-data          # 获取风险数据
node-assemble           # 数据整合
node-llm                # LLM 调用
node-validate-result    # 结果校验
node-save-data          # 保存数据
node-end                # 结束节点
```

规则：`node-` 前缀 + 功能描述（小写+短横线），避免使用数字编号。

### Step 3：生成 DSL YAML

**参考模板**（在同级目录下）：
- 整体风险分析：`../overall-risk-dify-workflow.yml`
- 早期预警：`../critical-assessment-dify-workflow.yml`

**生成顺序**（从上到下）：

1. **app 元信息**：从原始 SKILL.md 的 frontmatter 提取 name、description
2. **environment_variables**：从 `references/url.md` 提取所有配置项，统一为 `BASE_URL` + 各 path 变量
3. **workflow.features**：标准配置，从模板复制即可
4. **workflow.graph.edges**：根据 process.ts 的步骤依赖关系生成
5. **workflow.graph.nodes**：从 start 到 end 逐个生成

**每个节点的生成要点**：

#### start 节点
- `variables` 从原始 SKILL.md 的入参定义中提取
- 简单字段用 `text-input`，大 JSON 用 `paragraph`

#### code 节点（纯逻辑）
- `variables` 的 `value_selector` 指向上游节点的输出
- `code` 中的 Python 函数签名参数名必须和 `variables` 的 `variable` 一致
- `outputs` 声明所有需要暴露给下游的字段
- **每个 `return` 必须包含 `outputs` 中声明的所有字段**
- 输出类型用 Dify 枚举值：`boolean`（不是 `bool`）、`string`、`number`、`object` 等

#### http-request 节点（查询类）
- `url` 用 `{{#env.BASE_URL#}}/path` 格式
- `body.type` 为 `json`，`data` 数组中 item `type` 为 `text`
- `body.data[].value` 中用 `{{#node-id.variable#}}` 引用变量

#### llm 节点
- `model` 配置按需设置（默认 openai/gpt-4.1）
- `prompt_template` 中：
  - system prompt：从 `references/rules.md` 提取，用 `|` 保留换行（不能用 `>-`）
  - user prompt：用 `{{#node-id.variable#}}` 引用上游变量
  - **不含 `id` 字段**

#### code 节点（保存类）
- 使用 Step 4 中的 urllib 模板
- 输入变量：`save_payload`（JSON 字符串）+ `base_url`（从 env 获取）
- 输出：`success`、`status_code`、`body`、`error`、`request_body`

### Step 4：保存节点特殊处理

**核心问题**：Dify 的 HTTP JSON body **不支持**将预构建的 JSON 字符串作为变量直接发送。

| 尝试方案 | 结果 | 原因 |
|---------|------|------|
| `type: json` + `type: text` + JSON字符串变量 |  双重序列化 | Dify 把字符串当值再包一层引号 |
| `type: raw-text` | ❌ 变量不替换 | raw-text 不支持变量替换 |
| `type: json` + `type: json` | ❌ 类型不合法 | data item 只接受 `text` 或 `file` |
| 代码节点返回 `object` + `type: json` | ❌ 变量不替换 | Dify 不替换 object 类型变量 |

**唯一可靠方案**：保存类节点用 **代码节点**（`type: code`），Python `urllib.request` 直发：

```python
import json
import urllib.request
import urllib.error

def main(save_payload: str, base_url: str) -> dict:
    _err_ret = {"success": False, "status_code": 0, "body": "", "error": "", "request_body": ""}
    base = str(base_url or "").strip().rstrip("/")
    if not base:
        return dict(_err_ret, error="BASE_URL 不能为空")

    try:
        payload = json.loads(save_payload) if isinstance(save_payload, str) else save_payload
    except Exception as e:
        return dict(_err_ret, error="save_payload JSON 解析失败: " + str(e), request_body=str(save_payload or ""))

    if not isinstance(payload, dict):
        return dict(_err_ret, error="save_payload 必须是 JSON 对象", request_body=str(save_payload or ""))

    # 本地关键字段校验（按需调整字段名）
    if not str(payload.get("encounterId", "")).strip():
        return dict(_err_ret, error="encounterId 不能为空", request_body=json.dumps(payload, ensure_ascii=False))

    request_body = json.dumps(payload, ensure_ascii=False)
    req = urllib.request.Request(
        base + "/ai/saveData",  # 按需修改路径
        data=request_body.encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=150) as resp:
            text = resp.read().decode("utf-8", errors="replace")
            status = int(getattr(resp, "status", 200) or 200)
    except urllib.error.HTTPError as e:
        text = e.read().decode("utf-8", errors="replace")
        return {"success": False, "status_code": int(e.code), "body": text, "error": "HTTP " + str(e.code), "request_body": request_body}
    except Exception as e:
        return dict(_err_ret, error=str(e), request_body=request_body)

    success = 200 <= status < 300
    try:
        data = json.loads(text) if text else {}
        if isinstance(data, dict) and data.get("code") not in (None, 0, "0", 200, "200"):
            success = False
    except Exception:
        pass

    return {
        "success": success,
        "status_code": status,
        "body": text,
        "error": "" if success else text,
        "request_body": request_body,
    }
```

**非保存类的 HTTP 请求**（查询接口）可以正常使用 Dify 的 `http-request` 节点。

### Step 5：验证与测试

**本地验证**（导入 Dify 前）：

运行以下 Python 脚本检查 DSL 文件：

```python
import yaml, re, sys

VALID_TYPES = {'number','integer','float','string','object','secret','file',
               'boolean','array[any]','array[string]','array[number]',
               'array[object]','array[file]','array[boolean]','none','group'}

with open('your-dsl.yml', 'r', encoding='utf-8') as f:
    data = yaml.safe_load(f)

nodes = {n['id']: n for n in data['workflow']['graph']['nodes']}
errors = []

# 1. 检查 edge 类型
for e in data['workflow']['graph']['edges']:
    src_type = nodes.get(e['source'], {}).get('data', {}).get('type')
    tgt_type = nodes.get(e['target'], {}).get('data', {}).get('type')
    if e.get('sourceType') != src_type:
        errors.append(f"Edge {e['id']}: sourceType '{e.get('sourceType')}' != node '{e['source']}' type '{src_type}'")
    if e.get('targetType') != tgt_type:
        errors.append(f"Edge {e['id']}: targetType '{e.get('targetType')}' != node '{e['target']}' type '{tgt_type}'")

# 2. 检查代码节点
for n in data['workflow']['graph']['nodes']:
    nd = n.get('data', {})
    if nd.get('type') != 'code':
        continue
    nid = n['id']
    expected = set(nd.get('outputs', {}).keys())
    code = nd.get('code', '')
    
    # 检查类型
    for vn, vd in nd.get('outputs', {}).items():
        if vd.get('type') not in VALID_TYPES:
            errors.append(f"{nid}.{vn}: invalid type '{vd.get('type')}'")
    
    # 检查 return 完整性（简单检查）
    if '_err_ret' not in code:
        returns = re.findall(r'return\s+(\{[^}]+\})', code)
        for ret in returns:
            keys = set(re.findall(r'"(\w+)":', ret))
            missing = expected - keys
            if missing:
                errors.append(f"{nid}: return missing fields {missing}")
    
    # 检查 Python 语法
    try:
        compile(code, nid, 'exec')
    except SyntaxError as e:
        errors.append(f"{nid}: Python syntax error line {e.lineno}: {e.msg}")

if errors:
    print("ERRORS FOUND:")
    for e in errors:
        print(f"  - {e}")
    sys.exit(1)
else:
    print("ALL CHECKS PASSED")
```

**Dify 中测试**（导入后）：
1. 在「环境变量」面板填写 BASE_URL 实际地址
2. 检查 LLM 节点的模型配置是否与实际接入的模型匹配
3. **从开始节点跑完整流程**（不要单独测试中间节点，上游变量不会自动注入）
4. 逐个查看节点的「上次运行」详情，确认数据流转正确

---

## 特殊场景处理

### Bun 特有 API 替换

原始脚本中如果使用了 Bun 运行时特有的 API，需要替换：

| Bun API | Dify 替代方案 |
|---------|-------------|
| `Bun.file(path).text()` | 从 Dify 知识库获取 / 直接在 prompt 中内联 / 环境变量 |
| `fetch()` | Dify `http-request` 节点（查询类）或代码节点 `urllib`（保存类） |
| `import { fileURLToPath }` | 不需要，Dify 中不使用文件路径 |

### rules.md 内容嵌入

如果原始 skill 有 `references/rules.md`：
1. 读取 rules.md 的完整内容
2. 将其作为 LLM 节点的 **system prompt**（用 `|` 保留换行）
3. 如果规则过长（超过 LLM context 限制），考虑精简或分段

### 环境变量提取

从 `references/url.md` 提取配置：

```
# 原始 url.md
baseUrl: {{metadata.agent.critical-illness-warning-url}}
saveDataPath: /ai/saveData
patientInfoPath: /ai/getPatientInfoForOverallAnalysis
```

转换为 Dify 环境变量：

```yaml
environment_variables:
  - name: BASE_URL
    value_type: string
    value: ""
    description: "后端API基础地址"
```

HTTP 节点 URL 拼接：`{{#env.BASE_URL#}}/ai/saveData`

---

## Available Actions

- read_file: 读取原始 skill 脚本和参考文档
- write_file: 生成 DSL YAML 文件

## Runtime Mode

- structured

## Skip

- true
