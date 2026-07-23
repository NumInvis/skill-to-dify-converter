<div align="center">

# 🔄 Skill to Dify Converter

**把脚本 / Skill / Agent 流程，变成可在 Dify 中导入运行的工作流 DSL**

一套面向 AI 编程助手的转换方法论：结构化规范 + 节点模板 + 避坑清单 + 本地校验脚本

[![Skill Version](https://img.shields.io/badge/skill-v4.0.0-blue)](https://github.com/NumInvis/skill-to-dify-converter)
[![Dify DSL](https://img.shields.io/badge/Dify%20DSL-0.1.5%20~%200.7.0-1C64F2)](references/dsl-structure.md)
[![Dify](https://img.shields.io/badge/Dify-0.6.x%20~%201.16.x-0E9F6E)](https://github.com/langgenius/dify)
[![Validator](https://img.shields.io/badge/validator-Python%203.8%2B-yellow)](scripts/validate_dsl.py)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen)](../../contributing)

</div>

---

## ✨ 这是什么

一个 [Agent Skill](SKILL.md)，教 AI 助手（Kimi Code / Claude Code 等）把命令行脚本、多步骤自动化技能、agent 流程转换为 **Dify Workflow / Chatflow 的 DSL YAML**，生成即可导入、导入即可运行。

它不是一次性 prompt，而是经过多轮真实转换项目沉淀的**工程化知识库**：

- 📐 **经过源码核实的 DSL 规范** — 每条结论都对齐 Dify（含 `graphon` 引擎）源码与官方文档，不靠道听途说
- 🧩 **开箱即用的节点模板** — start / code / llm / http-request / if-else / end 全覆盖，复制改名即用
- 🕳️ **分类避坑清单** — 每个坑都附"现象 → 原因 → 修复"与报错速查表
- ✅ **可执行校验脚本** — 导入 Dify 之前在本地抓出 10 类错误，把调试回合降到最低

## 🚀 快速开始

把本仓库放入你的 skills 目录（如 `~/.kimi-code/skills/` 或项目 `.claude/skills/`），然后对 AI 助手说：

> 用 skill-to-dify-converter 把 `./my-script-skill` 转换成 Dify 工作流，目标 Dify 1.5.x，自托管。

助手会按 6 步流程工作：

```mermaid
flowchart LR
    A["1️⃣ 分析原始脚本<br/>步骤 / 依赖 / I/O 契约"] --> B["2️⃣ 划分节点<br/>副作用与逻辑分离"]
    B --> C["3️⃣ 设计数据流<br/>线性拓扑 · 下划线 id"]
    C --> D["4️⃣ 生成 DSL YAML<br/>照抄节点模板"]
    D --> E["5️⃣ 本地校验<br/>validate_dsl.py"]
    E --> F["6️⃣ 导入 Dify 联调<br/>对照检查清单"]
```

生成后一键本地校验：

```bash
python3 scripts/validate_dsl.py your-workflow.yml
```

```
== your-workflow.yml ==
ERROR  node-b (prompt_template[0].text): 引用 {{#node-a.n#}} 不符合插值语法（节点 id 含连字符？），运行时将静默失效
ERROR  node-b: 变量 'x' 引用了 node_a，但 node_a 不在其祖先链上（缺边）
-- 2 error(s), 1 warning(s)
```

## 🎯 为什么需要它

手写 Dify DSL 有一堆**静默失败**的坑——流程跑完无报错，结果却是错的。本 skill 把它们全部变成了显式规则：

| 坑 | 后果 | 本 skill 的对策 |
|----|------|----------------|
| 节点 id 含连字符（`node-a`） | `{{#node-a.var#}}` **插值静默失效**，LLM 收到字面文本 | id 强制下划线命名 + 校验脚本拦截 |
| 数据拉取失败吞错继续 | 空数据进 LLM → **幻觉输出**，流程显示"成功" | fail-fast 原则（`raise` / `fail-branch`） |
| 变量引用了节点但忘了连边 | 变量为空，下游**静默失败** | 边-变量祖先链一致性检查 |
| boolean 变量插值进 JSON body | 产出 `True/False`，**非法 JSON** | 序列化一律在 code 节点内 `json.dumps` |
| code 节点里 `urllib` 调外部接口 | Cloud 沙箱禁网 / SSRF 代理拦内网 → 404 | HTTP 调用优先 http-request 节点 |
| DSL `version` 高于目标 Dify | 导入**挂起**不完成 | 版本对照表 + 导入兼容规则 |

> [!IMPORTANT]
> 本 skill 的每条规则都经过 Dify 源码（`langgenius/dify`、`langgenius/graphon`、`langgenius/dify-sandbox`）核实，并标注了版本适用范围。网上流传的不少"Dify 经验帖"结论是错误的（例如"prompt 里不能插值节点变量"——真相是连字符 id 不能被插值），本库均已纠正。

## 📚 文档导航

| 文档 | 内容 |
|------|------|
| [SKILL.md](SKILL.md) | 转换总纲：6 步流程、TOP 6 核心原则、关键约束速查 |
| [references/dsl-structure.md](references/dsl-structure.md) | DSL 骨架规范：version 对照表、导入兼容性、节点/边结构、变量引用机制 |
| [references/node-mapping.md](references/node-mapping.md) | 脚本模式 → Dify 节点类型映射、节点拆分五原则 |
| [references/node-patterns.md](references/node-patterns.md) | 各类节点通用 YAML / Python 模板 |
| [references/pitfalls.md](references/pitfalls.md) | 7 大类避坑清单 + 报错速查表 |
| [references/checklist.md](references/checklist.md) | 转换前 / 生成 / 校验 / 导入后 四阶段检查清单 |
| [examples/minimal-workflow.yml](examples/minimal-workflow.yml) | 完整可导入示例：查询 → LLM 分析 → 保存 |
| [scripts/validate_dsl.py](scripts/validate_dsl.py) | DSL 本地校验脚本（仅依赖 pyyaml） |

## 🔧 校验脚本能力

`validate_dsl.py` 在导入 Dify 之前拦截：

<details>
<summary><b>展开查看 10 类检查项</b></summary>

1. YAML 语法与顶层骨架（`app` / `version` / `workflow`）
2. DSL `version` 合法性（已知版本对照表 `0.1.0` ~ `0.7.0`）
3. 节点 id 唯一性与命名规范（连字符 id 无法被插值）
4. 节点 `data.type` 合法性（全量节点类型枚举，含 iteration / loop / trigger）
5. code 节点：`code_language`、输出类型枚举、**Python 代码编译**、`value_selector` 二元数组
6. llm 节点：`prompt_template`、`max_tokens`、模型配置提醒、context 配置闭环
7. http-request 节点：body type 与 data item type 合法性
8. 模板插值引用 `{{#...#}}`：语法合法性、节点存在性、**祖先链可达性**、env/conversation 变量已定义
9. 边：source/target 存在、重复边、start 可达性、workflow/chatflow 收尾节点
10. 环境变量定义完整性（`name` / `value_type` / `value`）

退出码 `0` = 无错误，`1` = 存在错误，可直接接入 CI。

</details>

## 🗺️ DSL 版本 ↔ Dify 版本

| Dify 版本 | DSL `version` | | Dify 版本 | DSL `version` |
|-----------|---------------|---|-----------|---------------|
| 0.6.x ~ 1.1.0 | `0.1.5` | | 1.9.0 | `0.4.0` |
| 1.3.0 | `0.2.0` | | 1.10.0 ~ 1.11.x | `0.5.0` |
| 1.4.0 ~ 1.5.0 | `0.3.0` | | 1.13.0 ~ 1.15.0 | `0.6.0` |
| 1.7.0 | `0.3.1` | | 1.16.0+ | `0.7.0` |

> [!TIP]
> 旧 DSL 可以导入新 Dify（带警告），新 DSL 导入旧 Dify 会挂起待确认。**不确定目标版本时用 `0.3.0`**，兼容面最广。

## 🙏 鸣谢

> ### 🏗️ 架构师 swd
>
> 本 skill 的原始创作者与架构设计者。他完成了最初多个真实业务系统的脚本 → Dify 工作流迁移，并从实战中沉淀出第一版转换方法论——边-变量一致性、fail-fast、保存节点模式等核心思想均源自他的实践。v4.0 在其基础上做了泛化、源码核实与工程化重构。

也感谢 [Dify](https://github.com/langgenius/dify) 开源社区，本库所有规范均以其源码与官方文档为准。

## 🤝 贡献

欢迎 PR / Issue：

- 踩到新坑 → 补充 [pitfalls.md](references/pitfalls.md)
- Dify 新版本行为变化 → 更新 [dsl-structure.md](references/dsl-structure.md) 的版本对照
- 校验脚本漏检 → 附上一个能复现的坏 DSL

---

<div align="center">
<sub>Built with real-world migration scars. Every rule here was earned the hard way.</sub>
</div>
