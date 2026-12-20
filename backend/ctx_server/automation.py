"""Qt Automation.cpp wire validation and publication risk classification."""

from datetime import date

EVENTS = set(
    "schedule date interval first last break start exit switch lock unlock sleep wake opened closed fullscreen manual plugin".split()
)
TESTS = set("all any not 科目 节次 星期 日期 时间 成功 结果 code var plugin".split())
SAFE = set("notify beep speech set wait if loop stop barOn barOff timerOn timerOff".split())
ACTIONS = SAFE | set(
    "cmd powershell launch open volume mute unmute lock shutdown restart show hide minimize close switch get post plugin".split()
)
REQUIRED = set(
    "notify cmd powershell launch open speech volume show hide minimize close switch get post set wait loop".split()
)


def validate_flow(flow):
    event = flow.get("event")
    arg = flow.get("a", "")
    remaining = 512

    def check(ok, path):
        if not ok:
            raise ValueError(f"自动化配置无效：{path}")

    def plugin(node, path):
        check(
            all(isinstance(node.get(k), str) and node[k] for k in ("plugin", "id"))
            and isinstance(node.get("args"), dict),
            path,
        )

    def number(value, limit):
        return (
            value.strip().isascii()
            and value.strip().isdigit()
            and len(value.strip()) <= 6
            and 1 <= int(value) <= limit
        )

    def visit(nodes, path, depth=0, test=False):
        nonlocal remaining
        check(isinstance(nodes, list) and depth <= 12, path)
        for i, node in enumerate(nodes):
            remaining -= 1
            loc = f"{path}[{i}]"
            check(remaining >= 0 and isinstance(node, dict), loc)
            kind = node.get("type")
            if kind == "audio":
                raise ValueError(f"{loc} 不支持自定义音频，请换为系统铃声或移除")
            check(isinstance(kind, str) and kind in (TESTS if test else ACTIONS), loc)
            check(all(isinstance(node.get(k, ""), str) for k in ("a", "b", "c", "op", "save")), loc)
            a = node.get("a", "")
            if kind == "plugin":
                plugin(node, loc)
            if kind in ("if", "all", "any", "not"):
                check(node.get("tests"), loc)
                visit(node["tests"], loc + ".tests", depth + 1, True)
            if test:
                check(node.get("op", "==") in ("==", "!=", ">", ">=", "<", "<=", "contains"), loc)
                check(kind != "var" or node.get("b", "").strip(), loc)
            if kind in REQUIRED:
                check(a.strip(), loc)
            if kind in ("loop", "wait"):
                check(number(a, 100 if kind == "loop" else 86400), loc)
            if kind == "notify" and node.get("c"):
                check(number(node["c"], 3600), loc)
            if kind in ("if", "loop"):
                visit(node.get("steps"), loc + ".steps", depth + 1)
            if kind == "if":
                visit(node.get("else"), loc + ".else", depth + 1)

    check(type(flow.get("version")) is int and flow["version"] == 1, "version")
    check(isinstance(event, str) and event in EVENTS and isinstance(arg, str), "event")
    if event == "date":
        check(date.fromisoformat(arg).isoformat() == arg, "日期")
    if event == "interval":
        check(number(arg, 86400), "周期")
    if event in ("opened", "closed", "fullscreen"):
        check(arg.strip(), "程序名称")
    if event == "plugin":
        plugin(flow, "触发器")
    check(flow.get("steps"), "至少需要一个动作")
    visit(flow["steps"], "steps")
    if flow.get("legacy"):
        check(
            event == "schedule" and len(flow["steps"]) == 1 and flow["steps"][0]["type"] == "notify", "旧提醒"
        )


def risks(rule):
    flow = rule.get("automation")
    if not flow:
        return []
    found = {"plugin"} if flow["event"] == "plugin" else set()

    def scan(nodes, test=False):
        for node in nodes:
            kind = node["type"]
            if kind == "plugin" or (not test and kind not in SAFE):
                found.add(kind)
            if kind in ("if", "all", "any", "not"):
                scan(node["tests"], True)
            if kind in ("if", "loop"):
                scan(node["steps"])
            if kind == "if":
                scan(node["else"])

    scan(flow["steps"])
    return sorted(found)
