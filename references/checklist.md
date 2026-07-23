# 转换检查清单

> 每次转换逐项勾选。生成 DSL 后、导入 Dify 后各过一遍。

## 转换前准备

- [ ] 已确认目标 Dify 版本（决定 DSL `version`）与运行环境（Cloud/自托管，决定 code 节点能否出网）
- [ ] 已确认应用形态：workflow（end）还是 chatflow（answer）
- [ ] 已通读原脚本入口与全部步骤文件，产出步骤清单（每步标注：入参解析/HTTP 查询/HTTP 写入/LLM 调用/纯逻辑/分支/循环）
- [ ] 已整理外部依赖清单：所有 URL、环境变量、开关及默认值
- [ ] 已拿到真实 I/O 契约：入参字段、出参字段、错误路径返回结构
- [ ] 已确认每个接口的 method 与请求体字段（以原脚本 fetch 调用或 API 文档为准，不凭猜测）
- [ ] 已识别原脚本的所有副作用（含 LLM 之后的二次写入等易遗漏步骤）
- [ ] 已识别运行时特有 API（如 `Bun.file`、Node 内置模块），规划替换方案

## 节点设计

- [ ] 每个外部副作用独占一个节点（一次 HTTP、一次 LLM 各一个）
- [ ] 确定性逻辑全部在 code 节点，LLM 只做理解/生成/抽取
- [ ] 节点 id 全部只含字母/数字/下划线（≤50 字符）
- [ ] 拓扑默认线性；并行分支确有必要且汇聚正确
- [ ] 环境相关值（URL、开关、超时）全部规划为环境变量

## DSL 生成

### 骨架

- [ ] `app.mode` 正确；`version` 对齐目标 Dify 版本（不确定用 `0.3.0`）
- [ ] `features: {}` 或按需最小配置（未复制大段模板）
- [ ] `icon` 值含冒号时已加引号
- [ ] 环境变量在 `workflow.environment_variables`，每个含 `name`/`value_type`/`value`
- [ ] 环境变量的 URL/数字/布尔 value 已加引号；密钥用 `secret` 类型
- [ ] 开关变量默认值与原脚本配置一致

### code 节点

- [ ] `code_language: python3`（单数键名，值为 `python3`）
- [ ] 输出类型只用合法枚举（`boolean` 非 `bool`，`number` 非 `integer`）
- [ ] 所有 return 分支包含全部声明的输出字段
- [ ] 失败路径 `raise`（fail-fast），不是返回 error 字段继续
- [ ] `value_selector` 全部是 `[node_id, field]` 二元数组
- [ ] Python 代码能 `compile()` 通过（validate_dsl.py 会查）
- [ ] 无 `list.join()`、三元 else 引用未定义变量等低级错误
- [ ] 大数组/长字符串输出未超沙箱限制（数组 ≤30 元素、字符串 ≤400k）

### http-request 节点

- [ ] body type 合法（无 `raw`）；json body 的 data item type 为 `text`/`file`
- [ ] 复杂/写入类 body 用 code 节点预拼 + 单变量引用
- [ ] URL 用 `{{#env.XXX#}}` 拼接，无硬编码地址
- [ ] 超时配置合理；鉴权密钥走 secret 环境变量
- [ ] 失败路径已处理（fail-branch 或下游检查 status_code 后 raise）

### llm 节点

- [ ] prompt 用 `|` 块标量；`prompt_template` 无 `id` 字段
- [ ] 指令内联在 system；user 只放动态数据
- [ ] 所有 `{{#node_id.var#}}` 引用的 id 无连字符
- [ ] `completion_params` 含 `max_tokens`；`model.provider`/`name` 留空
- [ ] 需要 JSON 输出时已配 structured_output 或下游 code 校验
- [ ] 大段数据走 context + `{{#context#}}`

### 边与拓扑

- [ ] 每个被引用的上游节点都在祖先链上（跑 validate_dsl.py 确认）
- [ ] 分支边写了正确的 `sourceHandle`（`true`/`false`/`success-branch`/`fail-branch`）
- [ ] 修改过节点类型的，边的 `sourceType`/`targetType` 已同步
- [ ] 无跳层快捷边；多入边确为有意等待全部上游

## 本地校验

- [ ] `python3 scripts/validate_dsl.py output.yml` 全部通过（ERROR 为 0）
- [ ] 无 YAML 解析错误、无 Python 编译错误

## 导入后测试

- [ ] 环境变量面板值已带入（secret 需手动重填属正常）
- [ ] LLM 节点已选择模型
- [ ] tool/知识库节点已重新授权/重选（跨环境导入时）
- [ ] 从**开始节点**跑完整流程（不单独测试中间节点）
- [ ] 逐节点核对输入输出与预期一致
- [ ] 故意构造失败输入（缺字段/接口不可用），确认流程按预期中断或走失败分支，**无空数据进 LLM**
- [ ] 最终输出结构与原始 I/O 契约完全一致（字段、命名、嵌套、错误路径）
- [ ] 发布后通过 API 再跑一次（编辑器跑的是草稿，API 跑的是发布版）
