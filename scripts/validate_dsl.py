#!/usr/bin/env python3
"""Dify 工作流 DSL 本地校验脚本。

用法:
    python3 validate_dsl.py <workflow.yml> [更多文件...]

校验项:
    1.  YAML 语法与顶层骨架（app/version/workflow）
    2.  DSL version 合法性（已知版本对照表）
    3.  节点 id 唯一性与命名规范（连字符 id 无法被 {{#...#}} 插值）
    4.  节点 data.type 合法性
    5.  code 节点: code_language、输出类型枚举、Python 代码编译、
        value_selector 二元数组、边-变量一致性（引用节点必须在祖先链上）
    6.  llm 节点: prompt_template、max_tokens、模型配置提醒
    7.  http-request 节点: body type 与 data item type 合法性
    8.  模板插值引用 {{#...#}}: 格式合法性、节点存在性、祖先链可达性、
        env/conversation 变量已定义
    9.  边: source/target 存在、重复边、start 可达性、收尾节点存在性
    10. 环境变量定义完整性

退出码: 0 = 无 ERROR；1 = 存在 ERROR 或文件读取失败。
依赖: pyyaml
"""

import re
import sys

try:
    import yaml
except ImportError:
    print("ERROR: 需要 pyyaml（pip install pyyaml）")
    sys.exit(1)

# Dify 插值 selector 的严格正则（与运行时一致）
STRICT_REF = re.compile(r"^#[a-zA-Z0-9_]{1,50}(\.[a-zA-Z_][a-zA-Z0-9_]{0,29}){1,10}#$")
# 宽松匹配所有 {{#...#}} 尝试（用于发现连字符 id 等无法插值的引用）
LOOSE_REF = re.compile(r"\{\{#([^{}#]+?)#\}\}")

NODE_ID_OK = re.compile(r"^[a-zA-Z0-9_]{1,50}$")

KNOWN_DSL_VERSIONS = {
    "0.1.0", "0.1.5", "0.2.0", "0.3.0", "0.3.1",
    "0.4.0", "0.5.0", "0.6.0", "0.7.0",
}

NODE_TYPES = {
    "start", "end", "answer", "llm", "knowledge-retrieval", "if-else",
    "code", "template-transform", "question-classifier", "http-request",
    "tool", "variable-aggregator", "variable-assigner", "assigner",
    "loop", "loop-start", "loop-end", "iteration", "iteration-start",
    "parameter-extractor", "document-extractor", "list-operator",
    "agent", "human-input", "datasource",
    "trigger-schedule", "trigger-webhook", "trigger-plugin",
}

CODE_LANGUAGES = {"python3", "javascript"}

CODE_OUTPUT_TYPES = {
    "string", "number", "boolean", "object",
    "array[string]", "array[number]", "array[object]", "array[boolean]",
}

HTTP_BODY_TYPES = {"none", "form-data", "x-www-form-urlencoded", "raw-text", "json", "binary"}
HTTP_BODY_DATA_TYPES = {"text", "file"}

START_VAR_TYPES = {
    "text-input", "select", "paragraph", "number",
    "external_data_tool", "file", "file-list", "checkbox", "json_object",
}

SPECIAL_PREFIXES = {"env", "sys", "conversation"}
BUILTIN_TEMPLATE_VARS = {"context"}  # {{#context#}} 为 LLM 节点内置变量
HTTP_OUTPUT_FIELDS = {"status_code", "body", "headers", "files"}
LLM_OUTPUT_FIELDS = {"text", "reasoning_content", "message", "structured_output"}


class Reporter:
    def __init__(self):
        self.errors = 0
        self.warnings = 0

    def error(self, msg):
        self.errors += 1
        print(f"ERROR  {msg}")

    def warn(self, msg):
        self.warnings += 1
        print(f"WARN   {msg}")

    def info(self, msg):
        print(f"INFO   {msg}")


def walk_strings(obj, path=""):
    """递归产出 (路径, 字符串)。"""
    if isinstance(obj, str):
        yield path, obj
    elif isinstance(obj, dict):
        for k, v in obj.items():
            yield from walk_strings(v, f"{path}.{k}" if path else str(k))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from walk_strings(v, f"{path}[{i}]")


def build_ancestors(edges):
    parents = {}
    for e in edges:
        parents.setdefault(e.get("target"), set()).add(e.get("source"))

    def ancestors(node_id):
        seen = set()
        stack = list(parents.get(node_id, ()))
        while stack:
            cur = stack.pop()
            if cur in seen:
                continue
            seen.add(cur)
            stack.extend(parents.get(cur, ()))
        return seen

    return ancestors


def validate_file(path):
    rep = Reporter()
    print(f"== {path} ==")

    try:
        with open(path, encoding="utf-8") as f:
            doc = yaml.safe_load(f)
    except Exception as e:
        rep.error(f"YAML 解析失败: {e}")
        return rep

    if not isinstance(doc, dict):
        rep.error("顶层不是 YAML 对象")
        return rep

    # ---- 顶层骨架 ----
    app = doc.get("app") or {}
    if not app.get("name"):
        rep.warn("app.name 缺失")
    mode = app.get("mode")
    if mode not in ("workflow", "chatflow", "advanced-chat", "agent-chat", "chat", "completion"):
        rep.warn(f"app.mode 异常: {mode!r}（workflow 应用应为 'workflow'，chatflow 为 'advanced-chat'）")

    version = str(doc.get("version", ""))
    if not version:
        rep.warn("version 缺失（导入时按 0.1.0 处理）")
    elif version not in KNOWN_DSL_VERSIONS:
        rep.warn(f"version {version!r} 不在已知版本表 {sorted(KNOWN_DSL_VERSIONS)} 中")

    wf = doc.get("workflow")
    if not isinstance(wf, dict):
        rep.error("缺少 workflow 块")
        return rep
    graph = wf.get("graph")
    if not isinstance(graph, dict):
        rep.error("缺少 workflow.graph")
        return rep

    # ---- 环境变量 ----
    env_names = set()
    for i, ev in enumerate(wf.get("environment_variables") or []):
        if not isinstance(ev, dict):
            rep.error(f"environment_variables[{i}] 不是对象")
            continue
        for field in ("name", "value_type", "value"):
            if field not in ev:
                rep.error(f"环境变量 environment_variables[{i}] 缺少必填字段 {field!r}")
        name = ev.get("name")
        if name:
            if name in env_names:
                rep.error(f"环境变量名重复: {name}")
            env_names.add(name)

    conv_names = {
        cv.get("name")
        for cv in (wf.get("conversation_variables") or [])
        if isinstance(cv, dict) and cv.get("name")
    }

    # ---- 节点 ----
    nodes = graph.get("nodes") or []
    edges = graph.get("edges") or []
    node_by_id = {}
    node_types = {}
    for i, n in enumerate(nodes):
        if not isinstance(n, dict):
            rep.error(f"nodes[{i}] 不是对象")
            continue
        nid = n.get("id")
        if not nid:
            rep.error(f"nodes[{i}] 缺少 id")
            continue
        if nid in node_by_id:
            rep.error(f"节点 id 重复: {nid}")
        node_by_id[nid] = n
        if not NODE_ID_OK.match(str(nid)):
            rep.warn(f"节点 id {nid!r} 含连字符或特殊字符：{{{{#{nid}.var#}}}} 形式的插值将静默失效，建议改为下划线命名")
        data = n.get("data")
        if not isinstance(data, dict) or not data.get("type"):
            rep.error(f"节点 {nid} 缺少 data.type")
            continue
        ntype = data["type"]
        node_types[nid] = ntype
        if ntype not in NODE_TYPES:
            rep.warn(f"节点 {nid} 类型 {ntype!r} 不在已知枚举中")

    ancestors_of = build_ancestors([e for e in edges if isinstance(e, dict)])

    # ---- 边 ----
    seen_edges = set()
    for i, e in enumerate(edges):
        if not isinstance(e, dict):
            rep.error(f"edges[{i}] 不是对象")
            continue
        src, tgt = e.get("source"), e.get("target")
        for label, val in (("source", src), ("target", tgt)):
            if not val:
                rep.error(f"edges[{i}] 缺少 {label}")
            elif val not in node_by_id:
                rep.error(f"edges[{i}].{label} 指向不存在的节点: {val}")
        if src and tgt:
            key = (src, tgt, e.get("sourceHandle", "source"))
            if key in seen_edges:
                rep.warn(f"重复边: {src} -> {tgt} (handle={key[2]})")
            seen_edges.add(key)

    # start 可达性
    starts = [nid for nid, t in node_types.items() if t == "start"]
    if not starts:
        rep.error("缺少 start 节点")
    else:
        children = {}
        for e in edges:
            if isinstance(e, dict):
                children.setdefault(e.get("source"), set()).add(e.get("target"))
        reachable = set()
        stack = list(starts)
        while stack:
            cur = stack.pop()
            if cur in reachable:
                continue
            reachable.add(cur)
            stack.extend(children.get(cur, ()))
        for nid in node_by_id:
            if nid not in reachable and node_types.get(nid) not in ("iteration-start", "loop-start"):
                rep.warn(f"节点 {nid} 从 start 不可达")

    # 收尾节点
    if mode == "workflow" and "end" not in node_types.values():
        rep.error("workflow 应用缺少 end 节点")
    if mode in ("advanced-chat", "chatflow") and "answer" not in node_types.values():
        rep.warn("chatflow 应用未发现 answer 节点")

    # ---- code 节点 ----
    for nid, n in node_by_id.items():
        data = n.get("data") or {}
        if data.get("type") != "code":
            continue
        lang = data.get("code_language")
        if lang not in CODE_LANGUAGES:
            rep.error(f"{nid}: code_language 必须是 python3|javascript，当前 {lang!r}")
        outputs = data.get("outputs") or {}
        for oname, odef in outputs.items():
            otype = (odef or {}).get("type") if isinstance(odef, dict) else None
            if otype not in CODE_OUTPUT_TYPES:
                rep.error(f"{nid}: 输出 {oname!r} 类型 {otype!r} 非法（无 integer/bool，用 number/boolean）")
        if lang == "python3":
            code = data.get("code") or ""
            try:
                compile(code, f"<{nid}>", "exec")
            except SyntaxError as e:
                rep.error(f"{nid}: Python 代码编译失败: {e}")
        anc = ancestors_of(nid)
        for v in data.get("variables") or []:
            if not isinstance(v, dict):
                continue
            sel = v.get("value_selector") or []
            vname = v.get("variable", "?")
            if len(sel) != 2:
                rep.error(f"{nid}: 变量 {vname!r} 的 value_selector 必须是 [node_id, field] 二元数组")
                continue
            ref_node, ref_field = sel
            if ref_node in SPECIAL_PREFIXES:
                if ref_node == "env" and ref_field not in env_names:
                    rep.error(f"{nid}: 引用了未定义的环境变量 env.{ref_field}")
                if ref_node == "conversation" and ref_field not in conv_names:
                    rep.warn(f"{nid}: 引用了未定义的会话变量 conversation.{ref_field}")
                continue
            if ref_node not in node_by_id:
                rep.error(f"{nid}: 变量 {vname!r} 引用了不存在的节点 {ref_node}")
            elif ref_node not in anc:
                rep.error(f"{nid}: 变量 {vname!r} 引用了 {ref_node}，但 {ref_node} 不在其祖先链上（缺边）")
            _check_ref_field(rep, nid, vname, ref_node, ref_field, node_by_id, node_types)

    # ---- llm 节点 ----
    for nid, n in node_by_id.items():
        data = n.get("data") or {}
        if data.get("type") != "llm":
            continue
        pt = data.get("prompt_template")
        if not pt:
            rep.error(f"{nid}: 缺少 prompt_template")
        model = data.get("model") or {}
        if not model.get("provider") or not model.get("name"):
            rep.info(f"{nid}: model.provider/name 为空，导入后需在 Dify 中选择模型")
        params = model.get("completion_params") or {}
        if "max_tokens" not in params:
            rep.warn(f"{nid}: completion_params 缺少 max_tokens（部分提供商会报 Missing required arguments）")
        ctx = data.get("context") or {}
        if ctx.get("enabled") and not ctx.get("variable_selector"):
            rep.error(f"{nid}: context.enabled 为 true 但 variable_selector 为空")

    # ---- http-request 节点 ----
    for nid, n in node_by_id.items():
        data = n.get("data") or {}
        if data.get("type") != "http-request":
            continue
        if not data.get("url"):
            rep.error(f"{nid}: 缺少 url")
        body = data.get("body") or {}
        btype = body.get("type")
        if btype is not None and btype not in HTTP_BODY_TYPES:
            rep.error(f"{nid}: body.type {btype!r} 非法（无 'raw'，应为 raw-text/json/...）")
        bdata = body.get("data")
        if isinstance(bdata, list):
            for j, item in enumerate(bdata):
                if isinstance(item, dict):
                    itype = item.get("type", "text")
                    if itype not in HTTP_BODY_DATA_TYPES:
                        rep.error(f"{nid}: body.data[{j}].type {itype!r} 非法（只有 text/file）")

    # ---- start 节点变量类型 ----
    for nid, n in node_by_id.items():
        data = n.get("data") or {}
        if data.get("type") != "start":
            continue
        for v in data.get("variables") or []:
            if isinstance(v, dict):
                vtype = v.get("type")
                if vtype and vtype not in START_VAR_TYPES:
                    rep.error(f"{nid}: 输入变量 {v.get('variable')!r} 类型 {vtype!r} 非法（数字用 number，无 integer）")

    # ---- 模板插值引用检查（扫描每个节点的所有字符串字段）----
    for nid, n in node_by_id.items():
        data = n.get("data")
        anc = ancestors_of(nid)
        for spath, s in walk_strings(data):
            for m in LOOSE_REF.finditer(s):
                if m.group(1) in BUILTIN_TEMPLATE_VARS:
                    continue
                inner = "#" + m.group(1) + "#"
                if not STRICT_REF.match(inner):
                    rep.error(f"{nid} ({spath}): 引用 {{{{{inner}}}}} 不符合插值语法（节点 id 含连字符？），运行时将静默失效")
                    continue
                parts = m.group(1).split(".")
                head = parts[0]
                if head in SPECIAL_PREFIXES:
                    if head == "env" and len(parts) > 1 and parts[1] not in env_names:
                        rep.error(f"{nid} ({spath}): 引用了未定义的环境变量 env.{parts[1]}")
                    continue
                if head not in node_by_id:
                    rep.error(f"{nid} ({spath}): 引用了不存在的节点 {head}")
                elif head not in anc and head != nid:
                    rep.error(f"{nid} ({spath}): 引用了 {head}，但它不在祖先链上（缺边）")
                elif len(parts) > 1:
                    _check_ref_field(rep, nid, parts[-1], head, parts[1], node_by_id, node_types, where=spath)

    print(f"-- {rep.errors} error(s), {rep.warnings} warning(s)\n")
    return rep


def _check_ref_field(rep, nid, vname, ref_node, ref_field, node_by_id, node_types, where=None):
    """对被引用的上游字段做存在性提示（仅对输出契约明确的节点类型）。"""
    loc = f"{nid}" + (f" ({where})" if where else "")
    rtype = node_types.get(ref_node)
    if rtype == "code":
        declared = ((node_by_id[ref_node].get("data") or {}).get("outputs") or {})
        if declared and ref_field not in declared:
            rep.error(f"{loc}: 引用了 {ref_node}.{ref_field}，但该 code 节点未声明此输出")
    elif rtype == "http-request" and ref_field not in HTTP_OUTPUT_FIELDS:
        rep.warn(f"{loc}: http-request 节点输出通常为 {sorted(HTTP_OUTPUT_FIELDS)}，{ref_node}.{ref_field} 存疑")
    elif rtype == "llm" and ref_field not in LLM_OUTPUT_FIELDS:
        rep.warn(f"{loc}: llm 节点输出通常为 text/structured_output，{ref_node}.{ref_field} 存疑")


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    total_errors = 0
    for path in argv[1:]:
        total_errors += validate_file(path).errors
    if total_errors:
        print(f"FAILED: 共 {total_errors} 个错误")
        return 1
    print("OK: 未发现错误")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
