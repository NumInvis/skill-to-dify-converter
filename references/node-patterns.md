# 节点模板

> 所有示例节点 id 使用下划线命名（保证 `{{#...#}}` 可插值）。复制后按需改 id、title、变量名。

## start 节点

```yaml
- id: start
  data:
    type: start
    title: 开始
    variables:
      - variable: input_json
        label: 输入数据
        type: paragraph       # 长 JSON 入参用 paragraph（不限长），短文本用 text-input
        required: true
        max_length: 48000
```

## code 节点：入参解析

健壮 JSON 提取：兼容代码块包裹、前后缀文本、转义。失败 raise（fail-fast）。

```yaml
- id: parse_input
  data:
    type: code
    title: 解析入参
    variables:
      - variable: input_json
        value_selector: [start, input_json]
    code_language: python3
    code: |
      import json, re

      def extract_json(raw):
          text = (raw or "").strip()
          m = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", text)
          if m:
              text = m.group(1).strip()
          start = min([i for i in (text.find("{"), text.find("[")) if i >= 0], default=-1)
          if start < 0:
              raise ValueError("输入中未找到 JSON 内容")
          return json.loads(text[start:])

      def main(input_json: str) -> dict:
          obj = extract_json(input_json)
          if not obj.get("id"):
              raise ValueError("缺少必填字段: id")
          return {
              "record_id": str(obj["id"]),
              "normalized_json": json.dumps(obj, ensure_ascii=False),
          }
    outputs:
      record_id: {type: string}
      normalized_json: {type: string}
```

## http-request 节点：查询类

```yaml
- id: fetch_data
  data:
    type: http-request
    title: 查询数据
    method: post              # get/post/put/patch/delete/head/options
    url: "{{#env.BASE_URL#}}/api/v1/query"
    headers: "Content-Type: application/json"
    params: ""
    body:
      type: json
      data:
        - id: body-1
          key: ""
          type: text
          value: '{"id": "{{#parse_input.record_id#}}"}'
    timeout:
      connect: 30
      read: 60
      write: 30
    authorization:
      type: no-auth
```

注意：

- body data item 的 `type` 只有 `text` / `file`，没有 `json`
- json body 是**先插值再整体 parse**：字符串变量含引号/换行可能破坏 JSON；boolean 变量插值为 `True/False`（非法 JSON）。复杂 body 一律用下方"保存类"模式
- 输出固定为 `status_code` (number)、`body` (string)、`headers` (object)、`files` (array[file])
- 失败处理：配 `error_strategy: fail-branch` 接失败分支，或在下游 code 节点检查 `status_code` 后 raise

## code 节点：拼请求 payload

```yaml
- id: build_payload
  data:
    type: code
    title: 组装请求体
    variables:
      - variable: record_id
        value_selector: [parse_input, record_id]
      - variable: query_body
        value_selector: [fetch_data, body]
    code_language: python3
    code: |
      import json

      def main(record_id: str, query_body: str) -> dict:
          data = json.loads(query_body) if query_body else {}
          payload = {
              "id": record_id,
              "items": data.get("items", []),
              "count": len(data.get("items", [])),
          }
          return {"payload_json": json.dumps(payload, ensure_ascii=False)}
    outputs:
      payload_json: {type: string}
```

## http-request 节点：保存类（单变量 body）

```yaml
- id: save_result
  data:
    type: http-request
    title: 保存结果
    method: post
    url: "{{#env.BASE_URL#}}/api/v1/save"
    headers: "Content-Type: application/json"
    body:
      type: json
      data:
        - id: body-1
          key: ""
          type: text
          value: "{{#build_payload.payload_json#}}"   # 整个 body 一个变量，无双重编码
    timeout: {connect: 30, read: 60, write: 30}
    authorization: {type: no-auth}
```

> 自托管环境且需要自定义错误处理时，也可在 code 节点内用 `urllib.request` 直发
> （自托管 Docker 默认沙箱可经 SSRF 代理出网）。**Dify Cloud 沙箱禁网，此路不通。**

## llm 节点

```yaml
- id: llm_analysis
  data:
    type: llm
    title: AI 分析
    model:
      provider: ''            # 留空，导入后由使用者选择
      name: ''
      mode: chat
      completion_params:
        temperature: 0.2
        max_tokens: 2000      # 必填，缺失会报 Missing required arguments
    prompt_template:
      - role: system
        text: |
          你是数据分析助手。请基于以下输入完成分析，输出合法 JSON：
          {"summary": "分析结论", "suggestion": "处理建议"}

          输入数据：
          {{#context#}}
      - role: user
        text: "记录 ID：{{#parse_input.record_id#}}"
    context:
      enabled: true
      variable_selector: [build_payload, payload_json]
    structured_output_enabled: false
    vision:
      enabled: false
```

要点：

- `{{#node_id.var#}}` 插值**有效**（id 必须只含字母/数字/下划线）
- 大段动态数据走 `context` + `{{#context#}}`；少量标量直接插值到 user text
- 指令部分内联在 system 块标量里；user 只放动态数据
- JSON 输出：模型支持时用 `structured_output_enabled: true` + `structured_output`（JSON Schema）；否则 prompt 强约束 + 下游 code 校验

## code 节点：解析 LLM 输出

```yaml
- id: parse_llm_result
  data:
    type: code
    title: 解析模型输出
    variables:
      - variable: llm_text
        value_selector: [llm_analysis, text]
    code_language: python3
    code: |
      import json, re

      def main(llm_text: str) -> dict:
          text = (llm_text or "").strip()
          m = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", text)
          if m:
              text = m.group(1).strip()
          start = text.find("{")
          if start < 0:
              raise ValueError("模型输出中未找到 JSON: " + text[:200])
          try:
              obj = json.loads(text[start:])
          except json.JSONDecodeError as e:
              raise ValueError(f"模型输出 JSON 解析失败: {e}")
          summary = str(obj.get("summary", "")).strip()
          suggestion = str(obj.get("suggestion", "")).strip()
          if not summary:
              raise ValueError("模型输出缺少 summary 字段")
          return {"summary": summary, "suggestion": suggestion}
    outputs:
      summary: {type: string}
      suggestion: {type: string}
```

## if-else 节点

```yaml
- id: check_valid
  data:
    type: if-else
    title: 校验结果
    logical_operator: and
    conditions:
      - id: cond-1
        variable_selector: [parse_input, record_id]
        comparison_operator: not-empty
```

对应边：`sourceHandle: true` / `sourceHandle: false` 各一条。只影响取值、不影响走向的简单分支，直接在 code 节点内处理，不要用 if-else。

## end 节点（workflow）

```yaml
- id: end
  data:
    type: end
    title: 结束
    outputs:
      - variable: summary
        value_selector: [parse_llm_result, summary]
      - variable: suggestion
        value_selector: [parse_llm_result, suggestion]
      - variable: saved
        value_selector: [save_result, status_code]
```

chatflow 改用 `answer` 节点（`answer` 字段为模板字符串，可插值）。

## 失败分支（error_strategy）

任何节点可配置失败后走专用分支，而不是中断整个流程：

```yaml
- id: fetch_data
  data:
    type: http-request
    error_strategy: fail-branch    # 或 default-value（配 default_value）
    # ...
```

对应边：`sourceHandle: success-branch` 与 `sourceHandle: fail-branch`。
数据拉取等关键路径**不要**用 default-value 吞错继续——空数据进 LLM 会产生幻觉。
