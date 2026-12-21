#!/usr/bin/env python3
"""meowpy — Meow++ → Python 3 转译器（完整版）

    meowpy 程序.meow                编译成 .py 并运行
    meowpy 程序.meow --emit-py      只打印生成的 Python
    meowpy 程序.meow --check        只做语法检查
    meowpy 程序.meow -o out.py --no-run
"""
from __future__ import annotations
import argparse, re, subprocess, sys
from pathlib import Path

_HERE = str(Path(__file__).resolve().parent)
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import meowc
from meowc import Node, MeowFailure

VERSION = "0.1.0"


class PyUnsupported(Exception):
    pass


def _split_tokens(tokens, sep):
    parts, cur, depth = [], [], 0
    for t in tokens:
        v = t.translated
        if v in ("(", "[", "{"):
            depth += 1
        elif v in (")", "]", "}"):
            depth -= 1
        if depth == 0 and v == sep:
            parts.append(cur); cur = []
        else:
            cur.append(t)
    parts.append(cur)
    return parts


class PyEmitter:
    def __init__(self):
        self.lines = []
        self.indent = 0
        self.class_name = None
        self.class_fields = set()
        self.needs_time = False
        self.needs_read = False
        self.has_main = False

    def line(self, text=""):
        self.lines.append("    " * self.indent + text)

    def block_children(self, children):
        before = len(self.lines)
        self.indent += 1
        for c in children:
            self.stmt(c)
        if len(self.lines) == before:
            self.line("pass")
        self.indent -= 1

    def body(self, node):
        if node is None:
            self.block_children([])
        elif node.kind == "Block":
            self.block_children(node.children)
        else:
            self.block_children([node])

    # ------------------------------------------------------------ 语句

    def stmt(self, node):
        if node is None:
            return
        k = node.kind
        if k in ("Program", "Block"):
            for c in node.children:
                self.stmt(c)
            return
        if k in ("Empty", "AccessLabel", "Friend"):
            return
        if k == "FunctionDeclaration":
            self.function_decl(node); return
        if k == "Return":
            if node.children and node.children[0] is not None:
                self.line("return " + self.expr(node.children[0]))
            else:
                self.line("return")
            return
        if k == "VariableDeclaration":
            toks = node.tokens or []
            if (any(t.translated in ("+=", "-=", "*=", "/=", "%=", "<<", ">>") for t in toks)
                    and not any(t.translated == "=" for t in toks)):
                e = meowc._checked_expression(toks)
                fake = Node("ExpressionStatement", node.start, node.end, [e], tokens=toks)
                self.expr_stmt(fake)
                return
            init = node.children[0] if node.children else None
            if init is not None:
                self.line(f"{node.value} = {self.expr(init)}")
            else:
                self.line(f"{node.value} = None")
            return
        if k == "ExpressionStatement":
            self.expr_stmt(node); return
        if k == "if":
            self.if_chain(node); return
        if k == "while":
            cond = self.expr(node.children[0].children[0])
            self.line(f"while {cond}:")
            self.body(node.children[1]); return
        if k == "do":
            self.do_stmt(node); return
        if k == "for":
            self.for_stmt(node); return
        if k == "try":
            self.try_stmt(node); return
        if k == "throw":
            e = node.children[0] if node.children else None
            self.line("raise " + self.expr(e) if e is not None else "raise"); return
        if k == "Construct":
            self.construct(node); return
        if k in ("switch", "Case", "Default"):
            raise PyUnsupported("switch / case 还在学喵")
        raise PyUnsupported("未支持的语句类型: " + k)

    def if_chain(self, node, kw="if"):
        cond = self.expr(node.children[0].children[0])
        self.line(f"{kw} {cond}:")
        self.body(node.children[1])
        if len(node.children) > 2 and node.children[2] is not None:
            els = node.children[2]
            if els.kind == "if":
                self.if_chain(els, "elif")
            else:
                self.line("else:")
                self.body(els)

    def do_stmt(self, node):
        self.line("while True:")
        before = len(self.lines)
        self.indent += 1
        b = node.children[0]
        if b.kind == "Block":
            for c in b.children:
                self.stmt(c)
        else:
            self.stmt(b)
        cond = self.expr(node.children[1].children[0])
        self.line(f"if not ({cond}):")
        self.line("    break")
        if len(self.lines) == before:
            self.line("pass")
        self.indent -= 1

    def try_stmt(self, node):
        self.line("try:")
        self.body(node.children[0])
        for c in node.children[1:]:
            evar = None
            for t in (c.tokens or []):
                if t.kind == "ident":
                    evar = t.value
            self.line("except Exception as %s:" % evar if evar else "except Exception:")
            self.body(c.children[0])

    def for_stmt(self, node):
        parts = _split_tokens(node.tokens or [], ";")
        while len(parts) < 3:
            parts.append([])
        init_t, cond_t, step_t = parts[0], parts[1], parts[2]
        init_node = cond_node = step_node = None
        try:
            if init_t: init_node = meowc.parse_simple_ast(init_t)
        except MeowFailure:
            pass
        try:
            if cond_t: cond_node = meowc._checked_expression(cond_t)
        except MeowFailure:
            pass
        try:
            if step_t: step_node = meowc.parse_simple_ast(step_t)
        except MeowFailure:
            pass

        rng = self.try_range(init_node, cond_node, step_node)
        if rng:
            self.line(rng)
            self.body(node.children[0])
            return

        if init_node is not None:
            self.stmt(init_node)
        cond = self.expr(cond_node) if cond_node is not None else "True"
        self.line(f"while {cond}:")
        before = len(self.lines)
        self.indent += 1
        b = node.children[0]
        if b.kind == "Block":
            for c in b.children:
                self.stmt(c)
        else:
            self.stmt(b)
        if step_node is not None:
            self.stmt(step_node)
        if len(self.lines) == before:
            self.line("pass")
        self.indent -= 1

    def try_range(self, init_node, cond_node, step_node):
        if not init_node or init_node.kind != "VariableDeclaration" or not init_node.children:
            return None
        name = init_node.value
        start = self.expr(init_node.children[0])
        if not cond_node or cond_node.kind != "Binary" or cond_node.value not in ("<", "<="):
            return None
        left = cond_node.children[0]
        if left.kind != "Identifier" or left.value != name:
            return None
        step = "1"
        ok = False
        if step_node and step_node.kind == "ExpressionStatement" and step_node.children:
            e = step_node.children[0]
            if e.kind == "Unary" and e.value in ("post++", "++"):
                inner = e.children[0]
                if inner.kind == "Identifier" and inner.value == name:
                    ok = True
            elif e.kind == "CompoundAssignment" and e.value == "+=":
                ok = True; step = self.expr(e.children[1])
        if not ok:
            return None
        stop = self.expr(cond_node.children[1])
        if cond_node.value == "<=":
            stop = f"({stop}) + 1"
        if step == "1":
            return f"for {name} in range({start}, {stop}):"
        return f"for {name} in range({start}, {stop}, {step}):"

    # ------------------------------------------------------------ 声明类

    def function_decl(self, node):
        info = meowc._function_info(node.tokens or [])
        if not info:
            return
        name, rtype = info[0], info[1]
        flat = "".join(t.translated for t in node.tokens)
        if "getline" in flat:
            m = re.match(r".*?getline\((.*?),(.*)\)$", flat)
            if m:
                self.line(f"{m.group(2).strip()} = {m.group(1).strip()}.readline().strip()")
                return
        if "ifstream" in flat:
            m = re.match(r".*?ifstream\s*([^\s(]+)\s*\((.*)\)$", flat)
            if m:
                self.line(f"{m.group(1)} = open({m.group(2)})")
                return
        return

    def construct(self, node):
        toks = node.tokens or []
        trans = [t.translated for t in toks]

        if "namespace" in trans:
            for c in node.children:
                self.stmt(c)
            return

        if "class" in trans or "struct" in trans:
            idx = trans.index("class") if "class" in trans else trans.index("struct")
            name = None
            for t in toks[idx + 1:]:
                if t.kind == "ident":
                    name = t.value; break
            if not name:
                raise PyUnsupported("class 没有名字")
            self.line(f"class {name}:")
            old = self.class_name; self.class_name = name
            self.class_fields = {c.value for c in node.children if c.kind == "VariableDeclaration"}
            if not node.children:
                self.indent += 1; self.line("pass"); self.indent -= 1
            else:
                self.block_children(node.children)
            self.class_name = old
            return

        if "template" in trans:
            raise PyUnsupported("template 喵还不会转 Python")

        info = meowc._function_info(toks)
        if info:
            fname = info[0]
            pnames = list(info[3].keys())
            is_class = self.class_name is not None
            if is_class and fname == self.class_name:
                pyname, plist = "__init__", ["self"] + pnames
            elif is_class:
                pyname, plist = fname, ["self"] + pnames
            else:
                pyname, plist = fname, pnames
                if fname == "main":
                    self.has_main = True
            self.line(f"def {pyname}({', '.join(plist)}):")
            self.block_children(node.children)
            return

        raise PyUnsupported("认不出来的声明: " + "".join(trans)[:60])

    # ------------------------------------------------------------ 表达式语句

    def expr_stmt(self, node):
        toks = node.tokens or []
        texts = [t.translated for t in toks]
        flat = "".join(texts)

        if texts and texts[0] == "std::cout":
            self.emit_cout(toks); return
        if texts and texts[0] == "std::cin":
            self.emit_cin(toks); return
        if flat.startswith("std::getline"):
            m = re.match(r"std::getline\((.*?),(.*)\)$", flat)
            if m:
                self.line(f"{m.group(2).strip()} = {m.group(1).strip()}.readline().strip()")
                return
        if "sleep_for" in flat:
            m = re.search(r"(?:seconds|milliseconds)\((\d+)\)", flat)
            if m:
                n = m.group(1)
                if "milliseconds" in flat:
                    n = f"{n} / 1000"
                self.needs_time = True
                self.line(f"time.sleep({n})")
                return

        expr = node.children[0] if node.children else None
        if expr is None:
            return
        self.line(self.expr(expr))

    def emit_cout(self, toks):
        parts = _split_tokens(toks[1:], "<<")
        buf = []
        first = True
        for part in parts:
            if first:
                first = False
                if not part:
                    continue
            if not part:
                continue
            ptxt = "".join(t.translated for t in part).strip()
            if ptxt == "std::endl":
                self.line(f"print({', '.join(buf)}, sep='')" if buf else "print()")
                buf = []
                continue
            try:
                e = meowc._checked_expression(part)
                buf.append(self.expr(e))
            except MeowFailure:
                buf.append(ptxt)
        if buf:
            self.line(f"print({', '.join(buf)}, sep='', end='')")

    def emit_cin(self, toks):
        parts = _split_tokens(toks[1:], ">>")
        for part in parts:
            if not part:
                continue
            name = "".join(t.translated for t in part).strip()
            self.line(f"{name} = _meow_read()")
            self.needs_read = True

    # ------------------------------------------------------------ 表达式

    def expr(self, node):
        if node is None:
            return ""
        k = node.kind
        if k == "Literal":
            v = node.value
            return {"true": "True", "false": "False", "nullptr": "None"}.get(v, v)
        if k == "Identifier":
            if self.class_name and node.value in self.class_fields:
                return "self." + node.value
            return node.value
        if k == "RawExpression":
            return {"(*this)": "self", "true": "True", "false": "False",
                    "nullptr": "None"}.get(node.value, node.value)
        if k == "Unary":
            v = node.value
            inner = self.expr(node.children[0]) if node.children else ""
            if v == "!":
                return f"(not {inner})"
            if v in ("++", "--"):
                op = "+" if v == "++" else "-"
                return f"({inner} := {inner} {op} 1)"
            if v in ("post++", "post--"):
                op = "+" if v == "post++" else "-"
                return f"({inner} := {inner} {op} 1)"
            if v in ("*", "&"):
                return inner
            return f"{v}{inner}"
        if k == "Binary":
            op = {"&&": "and", "||": "or"}.get(node.value, node.value)
            return f"({self.expr(node.children[0])} {op} {self.expr(node.children[1])})"
        if k == "Assignment":
            return f"{self.expr(node.children[0])} = {self.expr(node.children[1])}"
        if k == "CompoundAssignment":
            return f"{self.expr(node.children[0])} {node.value} {self.expr(node.children[1])}"
        if k == "Ternary":
            return f"({self.expr(node.children[1])} if {self.expr(node.children[0])} else {self.expr(node.children[2])})"
        if k == "Member":
            left = self.expr(node.children[0])
            rn = node.children[1]
            right = rn.value if rn.kind == "Identifier" else self.expr(rn)
            if node.value == "::":
                return right
            return f"{left}.{right}"
        if k == "Index":
            i = self.expr(node.children[1]) if len(node.children) > 1 else ""
            return f"{self.expr(node.children[0])}[{i}]"
        if k == "Call":
            return self.call_expr(node)
        return node.value or ""

    @staticmethod
    def _callee_name(node):
        if node is None:
            return None
        if node.kind == "Identifier":
            return node.value
        if node.kind == "Member" and node.value == "::":
            l = PyEmitter._callee_name(node.children[0])
            r = PyEmitter._callee_name(node.children[1])
            if l and r:
                return l + "::" + r
        return None

    def call_expr(self, node):
        callee = node.children[0] if node.children else None
        args = [self.expr(a) for a in node.children[1:]]
        name = self._callee_name(callee)
        if name in ("std::stod", "std::stoi", "std::stol"):
            fn = "float" if name == "std::stod" else "int"
            return f"{fn}({args[0] if args else ''})"
        if name and name.endswith("::milliseconds"):
            return f"(({args[0] if args else '0'}) / 1000)"
        if name and name.endswith("::seconds"):
            return args[0] if args else "0"
        if name == "std::this_thread::sleep_for":
            self.needs_time = True
            return f"time.sleep({args[0] if args else '0'})"
        if name and name.startswith("std::"):
            return f"{name.split('::')[-1]}({', '.join(args)})"
        return f"{self.expr(callee) if callee is not None else '?'}({', '.join(args)})"

    # ------------------------------------------------------------ 组装

    def assemble(self):
        out = ["#!/usr/bin/env python3", "# generated by meowpy — Meow++ → Python 3", ""]
        if self.needs_time:
            out.append("import time")
        if self.needs_read:
            out += ["", "def _meow_read():", "    s = input()", "    for cast in (int, float):",
                    "        try:", "            return cast(s)", "        except ValueError:",
                    "            pass", "    return s", ""]
        out += self.lines
        if self.has_main:
            out += ["", 'if __name__ == "__main__":', "    main()"]
        return "\n".join(out) + "\n"


def compile_meow(source: str) -> str:
    tokens = meowc.lex(source)
    root = meowc.Parser(tokens).parse()
    em = PyEmitter()
    em.stmt(root)
    return em.assemble()


def main(argv=None):
    ap = argparse.ArgumentParser(prog="meowpy", description="Meow++ → Python 3 转译器")
    ap.add_argument("file", help=".meow 源文件")
    ap.add_argument("-o", "--output", default=None)
    ap.add_argument("--emit-py", action="store_true", help="只打印生成的 Python")
    ap.add_argument("--check", action="store_true", help="只做语法检查")
    ap.add_argument("--no-run", action="store_true", help="只生成 .py，不运行")
    args = ap.parse_args(argv)

    src = Path(args.file).read_text(encoding="utf-8")
    try:
        code = compile_meow(src)
    except MeowFailure as e:
        d = e.diagnostic
        print(f"[{d.code}] {d.message}", file=sys.stderr)
        print(f"  {d.detail}", file=sys.stderr)
        return 1
    except PyUnsupported as e:
        print(f"meowpy: {e}", file=sys.stderr)
        return 2

    if args.emit_py:
        print(code); return 0
    if args.check:
        try:
            compile(code, args.file, "exec")
        except SyntaxError as e:
            print(f"meowpy: 生成的 Python 有语法错误: {e}", file=sys.stderr)
            return 1
        print("语法检查通过喵！：" + args.file)
        return 0

    out = Path(args.output) if args.output else Path(args.file).with_suffix(".py")
    out.write_text(code, encoding="utf-8")
    print(f"→ {out}")
    if args.no_run:
        return 0
    return subprocess.call([sys.executable, str(out)])


if __name__ == "__main__":
    sys.exit(main())
