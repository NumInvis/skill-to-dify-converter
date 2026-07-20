# Skill 转换检查清单

> 每次转换新 Skill 时，逐项勾选确认。

## 转换前准备

- [ ] 已确认目标 skill 目录路径
- [ ] 已读取 SKILL.md，理解入参出参
- [ ] 已读取 process.ts，理清步骤顺序和依赖关系
- [ ] 已读取所有 step*.ts，理解每步的具体逻辑
- [ ] 已读取 references/url.md，整理所有接口地址
- [ ] 已读取 references/rules.md（如果有），提取规则内容
- [ ] 已识别哪些是 Bun 特有 API（`Bun.file` 等），规划替换方案

## 节点设计

- [ ] 每个步骤都映射为正确的 Dify 节点类型
- [ ] 保存类接口已识别（路径含 save/create/update/write，或使用 urllib 直发）
- [ ] 查询类接口使用 Dify http-request 节点
- [ ] 并行步骤识别正确（多条边从同一节点出发）
- [ ] Node ID 命名规范：`node-` 前缀 + 功能描述（小写+短横线）

## DSL 生成

- [ ] app 元信息正确（name 从 SKILL.md 提取，mode: workflow）
- [ ] environment_variables 定义了 BASE_URL 及所有需要的配置
- [ ] workflow.features 配置完整（从模板复制）

### 代码节点

- [ ] 输出类型使用合法枚举值（`boolean` 不是 `bool`）
- [ ] 所有 `return` 语句包含全部输出字段
- [ ] 错误分支使用 `_err_ret` 模板
- [ ] Python 代码能 `compile()` 通过
- [ ] 保存类节点用代码节点（urllib 直发），不是 http-request
- [ ] 保存节点有本地关键字段校验（encounterId 等不能为空）

### HTTP 节点（查询类）

- [ ] body type 为 `json`
- [ ] data item type 为 `text`（不是 `json`）
- [ ] URL 用 `{{#env.BASE_URL#}}/path` 格式
- [ ] 变量引用格式 `{{#node-id.variable#}}`
- [ ] 超时设置合理（150s）

### LLM 节点

- [ ] prompt 使用 `|`（保留换行），不是 `>-`
- [ ] prompt_template 不含 `id` 字段
- [ ] system prompt 包含完整的规则内容（从 rules.md 或代码中提取）
- [ ] user prompt 引用了正确的上游变量
- [ ] model 配置与实际接入的模型匹配

### Edge 连接

- [ ] 每条 edge 的 `sourceType` 与源节点类型一致
- [ ] 每条 edge 的 `targetType` 与目标节点类型一致
- [ ] 并行节点的边从同一节点出发
- [ ] 汇聚节点的边指向同一节点

## 本地验证

- [ ] 运行验证脚本（SKILL.md Step 5 中的 Python 脚本）
- [ ] 无 YAML 解析错误
- [ ] 无 Python 语法错误
- [ ] 无 edge 类型不匹配
- [ ] 无 return 字段缺失

## 导入后测试

- [ ] BASE_URL 环境变量已填写实际地址
- [ ] LLM 模型配置正确
- [ ] 从**开始节点**跑完整流程（不单独测试中间节点）
- [ ] 每个节点的输入输出数据正确
- [ ] HTTP 保存节点返回 success: true
- [ ] 最终输出 JSON 格式与原始 skill 的出参定义一致
