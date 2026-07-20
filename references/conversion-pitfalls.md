# Dify DSL 转换 — 避坑清单

> 从实际转换过程中总结的所有问题和注意事项。
> 转换前必读，每完成一个 DSL 后逐项核对。

---

## 一、代码节点输出类型

| 问题 | 说明 |
|------|------|
| `bool` → `boolean` | Dify 不认 `bool`，必须写 `boolean` |
| 所有 return 必须包含全部输出字段 | 错误分支也要返回所有字段，用 `_err_ret` 模板 |
| 输出类型枚举值 | `string`, `boolean`, `number`, `integer`, `float`, `object`, `array[any]`, `array[string]` 等 |

**模板**：
```python
_err_ret = {"valid": False, "error": "", "field_a": "", "field_b": ""}
if some_error:
    return dict(_err_ret, error="具体错误")
return {"valid": True, "error": "", "field_a": "...", "field_b": "..."}
```

---

## 二、HTTP 节点 Body 配置（核心坑）

### 2.1 合法的 body type

| body type | 变量替换 | 说明 |
|-----------|---------|------|
| `json` | ✅ 支持 | 推荐，但有序列化注意事项 |
| `raw-text` | ❌ 不支持 | 发送的是字面文本 |
| `form-data` | ✅ | 表单 |
| `x-www-form-urlencoded` | ✅ | 编码表单 |
| `none` | - | 无 body |
| `binary` | - | 二进制 |

**不存在的类型**：`raw`（会报错）

### 2.2 合法的 data item type（json body 内）

只有 `text` 和 `file`，**不接受 `json`**。

### 2.3 保存类节点必须用代码节点

**原因**：Dify HTTP JSON body 对变量值的处理方式：

| 变量值类型 | Dify 处理 | 结果 |
|-----------|----------|------|
| 简单字符串 | 直接替换 | ✅ 正确 |
| JSON 字符串 | 当字符串序列化，加引号转义 | ❌ 双重序列化 |
| object 类型 | 完全不替换 | ❌ body 为空 |

**解决方案**：保存类节点用代码节点 + `urllib.request` 直发，彻底避开 Dify HTTP 节点的序列化问题。

**查询类节点**（GET/简单 POST）可以正常使用 Dify HTTP 节点。

### 2.4 HTTP 节点 body 变量引用格式

```yaml
# 查询类 - 正确
body:
  type: json
  data:
    - key: ""
      type: text
      value: '{"encounterId": "{{#node-validate.encounterId#}}"}'

# 保存类 - 改用代码节点（见 2.3）
```

---

## 三、LLM 节点配置

### 3.1 prompt 换行

```yaml
# ✅ 用 | 保留换行
text: |
  第一行
  第二行

# ❌ >- 会折叠换行
text: >-
  第一行
  第二行
```

### 3.2 prompt_template 不含 id

```yaml
prompt_template:
  - role: system
    text: |
      你是...
  - role: user
    text: "{{#node-xxx.var#}}"
```

不要加 `id` 字段。

### 3.3 LLM 输出校验

代码节点中必须对 LLM 输出做 JSON 校验：
1. 去除 markdown 代码块标记
2. 提取 JSON 主体
3. 校验必要字段
4. 校验失败时返回错误（包含所有输出字段）

---

## 四、环境变量

### 4.1 定义

```yaml
environment_variables:
  - name: BASE_URL
    value_type: string
    value: ""
    description: "后端API基础地址"
```

### 4.2 引用

```yaml
url: "{{#env.BASE_URL#}}/ai/saveData"
```

### 4.3 导入后配置

在 Dify 编辑器的「环境变量」面板中填写实际值。

---

## 五、并行节点

从同一节点的多条边出发 = 并行执行：

```yaml
edges:
  - source: node-validate
    target: node-patient-info    # 并行 1
  - source: node-validate
    target: node-risk-data        # 并行 2
  - source: node-validate
    target: node-order-data       # 并行 3
```

汇聚时，多条边指向同一节点 = 等待所有并行完成。

---

## 六、edge 的 sourceType/targetType

修改节点类型后，**必须同步修改 edge 的类型**：

```yaml
# 节点从 http-request 改为 code 后
- sourceType: code        # 原来是 http-request
  targetType: code        # 原来是 http-request
```

---

## 七、导入后检查清单

- [ ] BASE_URL 环境变量已填写
- [ ] LLM 模型配置正确
- [ ] 并行节点连线正确
- [ ] 代码节点输出类型全是合法枚举值
- [ ] HTTP 保存节点用的是代码节点（不是 http-request）
- [ ] 从开始节点跑完整流程（不要单独测试中间节点）

---

## 八、常见错误速查

| Dify 报错 | 原因 | 修复 |
|----------|------|------|
| `Input should be 'boolean', input_value='bool'` | 输出类型用了 `bool` | 改为 `boolean` |
| `Output xxx is missing` | return 缺少输出字段 | 所有 return 包含全部字段 |
| `body.type Input should be...input_value='raw'` | 用了不存在的 `raw` 类型 | 改为 `raw-text` 或 `json` |
| `body.data.0.type Input should be 'file' or 'text'` | data item 用了 `json` 类型 | 改为 `text` |
| 后端报 `"输入数据有误"` | HTTP body 双重序列化 | 保存节点改用代码节点 |
| HTTP body 为空/字面文本 | 用了 `raw-text` 或 `object` 类型变量 | 查询用 `json`+`text`，保存用代码节点 |
| 节点单独测试输入为空 | 上游变量未注入 | 从开始节点跑完整流程 |
