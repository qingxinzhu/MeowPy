#!/usr/bin/env python3
"""Meow++ v1.0.0-rc.2 — tokenizer, structural parser, AST and diagnostics prototype."""
from __future__ import annotations
import tempfile
import argparse, bisect, os, re, shutil, subprocess, sys
from dataclasses import dataclass, field
from pathlib import Path

VERSION = "1.0.0-rc.2"


@dataclass(frozen=True)
class TokenSpec:
    id: str
    spelling: str
    cpp: str
    category: str
    right: str
    legacy: bool
    left: str = "token_start"

    @property
    def reserved_prefix(self):
        return self.right == "sealed"


# IDs identify spellings. Keep them stable when reordering or adding entries.
TOKEN_REGISTRY = (
    TokenSpec("MPP001", "小猫命名空间喵", "namespace", "keyword", "whole", False),
    TokenSpec("MPP002", "小猫智能指针喵", "std::shared_ptr", "library", "whole", False),
    TokenSpec("MPP003", "小猫独占指针喵", "std::unique_ptr", "library", "whole", False),
    TokenSpec("MPP004", "小猫弱指针喵", "std::weak_ptr", "library", "whole", False),
    TokenSpec("MPP005", "小猫双精度浮点数", "double", "keyword", "whole", False),
    TokenSpec("MPP006", "小猫编译期常量", "constexpr", "keyword", "whole", False),
    TokenSpec("MPP007", "小猫自适应类型", "auto", "keyword", "whole", False),
    TokenSpec("MPP008", "小猫不可变", "const", "keyword", "whole", False),
    TokenSpec("MPP009", "小猫字符串", "std::string", "library", "whole", False),
    TokenSpec("MPP010", "小猫浮点数", "float", "keyword", "whole", False),
    TokenSpec("MPP011", "小猫长整数", "long", "keyword", "whole", False),
    TokenSpec("MPP012", "小猫整数", "int", "keyword", "whole", False),
    TokenSpec("MPP013", "小猫布尔", "bool", "keyword", "whole", False),
    TokenSpec("MPP014", "小猫字符", "char", "keyword", "whole", False),
    TokenSpec("MPP015", "小猫空", "void", "keyword", "whole", False),
    TokenSpec("MPP016", "小猫向量", "std::vector", "library", "whole", False),
    TokenSpec("MPP017", "小猫定长向量", "std::array", "library", "whole", False),
    TokenSpec("MPP018", "小猫字典", "std::map", "library", "whole", False),
    TokenSpec("MPP019", "小猫集合", "std::set", "library", "whole", False),
    TokenSpec("MPP020", "小猫双猫组", "std::pair", "library", "whole", False),
    TokenSpec("MPP021", "小猫多猫组", "std::tuple", "library", "whole", False),
    TokenSpec("MPP022", "小猫输出", "std::cout", "library", "whole", False),
    TokenSpec("MPP023", "小猫输入", "std::cin", "library", "whole", False),
    TokenSpec("MPP024", "小猫换行", "std::endl", "library", "whole", False),
    TokenSpec("MPP025", "领养共享猫", "std::make_shared", "library", "whole", False),
    TokenSpec("MPP026", "领养独占猫", "std::make_unique", "library", "whole", False),
    TokenSpec("MPP027", "声明猫猫类喵", "class", "keyword", "whole", False),
    TokenSpec("MPP028", "声明猫猫结构喵", "struct", "keyword", "whole", False),
    TokenSpec("MPP029", "公开声明喵", "public", "keyword", "whole", False),
    TokenSpec("MPP030", "私有的喵", "private", "keyword", "whole", False),
    TokenSpec("MPP031", "猫猫亲友可见喵", "protected", "keyword", "whole", False),
    TokenSpec("MPP032", "猫猫模板喵", "template", "keyword", "whole", False),
    TokenSpec("MPP033", "猫猫类型名", "typename", "keyword", "whole", False),
    TokenSpec("MPP034", "猫猫分支", "switch", "keyword", "whole", False),
    TokenSpec("MPP035", "其他情况", "default", "keyword", "whole", False),
    TokenSpec("MPP036", "继续巡逻喵", "continue", "keyword", "whole", False),
    TokenSpec("MPP037", "小猫静止", "static", "keyword", "whole", False),
    TokenSpec("MPP038", "小猫内联", "inline", "keyword", "whole", False),
    TokenSpec("MPP039", "小猫不炸毛", "noexcept", "keyword", "whole", False),
    TokenSpec("MPP040", "猫猫类型查询", "typeid", "keyword", "whole", False),
    TokenSpec("MPP041", "猫猫体型", "sizeof", "keyword", "whole", False),
    TokenSpec("MPP042", "猫猫对齐", "alignof", "keyword", "whole", False),
    TokenSpec("MPP043", "猫猫空指针", "nullptr", "keyword", "whole", False),
    TokenSpec("MPP044", "猫猫不是", "false", "keyword", "whole", False),
    TokenSpec("MPP045", "猫猫是", "true", "keyword", "whole", False),
    TokenSpec("MPP046", "猫的", "::", "operator", "whole", False),
    TokenSpec("MPP047", "猫猫的", "::", "operator", "whole", True),
    TokenSpec("MPP048", "猫爪指向", "->", "operator", "whole", False),
    TokenSpec("MPP049", "猫爪解引用", "*", "operator", "whole", False),
    TokenSpec("MPP050", "猫爪取地址", "&", "operator", "whole", False),
    TokenSpec("MPP051", "猫爪", ".", "operator", "whole", False),
    TokenSpec("MPP052", "小或等喵", "<=", "comparison", "sealed", False),
    TokenSpec("MPP053", "大或等喵", ">=", "comparison", "sealed", False),
    TokenSpec("MPP054", "小于喵", "<", "comparison", "sealed", False),
    TokenSpec("MPP055", "大于喵", ">", "comparison", "sealed", False),
    TokenSpec("MPP056", "小于等于", "<=", "comparison", "whole", True),
    TokenSpec("MPP057", "大于等于", ">=", "comparison", "whole", True),
    TokenSpec("MPP058", "不等于", "!=", "comparison", "whole", False),
    TokenSpec("MPP059", "等于", "==", "comparison", "whole", False),
    TokenSpec("MPP060", "并且", "&&", "operator", "whole", False),
    TokenSpec("MPP061", "或者", "||", "operator", "whole", False),
    TokenSpec("MPP062", "非", "!", "operator", "whole", False),
    TokenSpec("MPP063", "长一岁喵", "++", "operator", "whole", False),
    TokenSpec("MPP064", "短一岁喵", "--", "operator", "whole", False),
    TokenSpec("MPP065", "小于", "<", "comparison", "whole", True),
    TokenSpec("MPP066", "大于", ">", "comparison", "whole", True),
    TokenSpec("MPP067", "加", "+", "operator", "whole", False),
    TokenSpec("MPP068", "减", "-", "operator", "whole", False),
    TokenSpec("MPP069", "乘", "*", "operator", "whole", False),
    TokenSpec("MPP070", "除", "/", "operator", "whole", False),
    TokenSpec("MPP071", "取模", "%", "operator", "whole", False),
    TokenSpec("MPP072", "变成", "=", "operator", "whole", False),
    TokenSpec("MPP073", "加变成", "+=", "operator", "whole", False),
    TokenSpec("MPP074", "减变成", "-=", "operator", "whole", False),
    TokenSpec("MPP075", "乘变成", "*=", "operator", "whole", False),
    TokenSpec("MPP076", "除变成", "/=", "operator", "whole", False),
    TokenSpec("MPP077", "取模变成", "%=", "operator", "whole", False),
    TokenSpec("MPP078", "吐出", "<<", "operator", "whole", False),
    TokenSpec("MPP079", "吃进", ">>", "operator", "whole", False),
    TokenSpec("MPP080", "如果", "if", "keyword", "whole", False),
    TokenSpec("MPP081", "否则", "else", "keyword", "whole", False),
    TokenSpec("MPP082", "当", "while", "keyword", "whole", False),
    TokenSpec("MPP083", "巡逻喵", "for", "keyword", "whole", False),
    TokenSpec("MPP084", "先做喵", "do", "keyword", "whole", False),
    TokenSpec("MPP085", "遇到", "case", "keyword", "whole", False),
    TokenSpec("MPP086", "溜了喵", "break", "keyword", "whole", False),
    TokenSpec("MPP087", "返回", "return", "keyword", "whole", False),
    TokenSpec("MPP088", "使用", "using", "keyword", "whole", False),
    TokenSpec("MPP089", "本猫", "(*this)", "operator", "whole", False),
    TokenSpec("MPP090", "试试看喵", "try", "keyword", "whole", False),
    TokenSpec("MPP091", "被抓住喵", "catch", "keyword", "whole", False),
    TokenSpec("MPP092", "炸毛喵", "throw", "keyword", "whole", False),
    TokenSpec("MPP093", "猫猫好友", "friend", "keyword", "whole", False),
    TokenSpec("MPP094", "猫猫虚拟", "virtual", "keyword", "whole", False),
    TokenSpec("MPP095", "猫猫覆写", "override", "keyword", "whole", False),
    TokenSpec("MPP096", "猫猫枚举", "enum", "keyword", "whole", False),
    TokenSpec("MPP097", "嗷", ";", "structure", "marker_run", False),
    TokenSpec("MPP098", "喵", "{", "structure", "marker_run", False),
    TokenSpec("MPP099", "呜", "}", "structure", "marker_run", False),
)
TOKEN_BY_WORD = {spec.spelling: spec for spec in TOKEN_REGISTRY}
KEYWORDS = {spec.spelling: spec.cpp for spec in TOKEN_REGISTRY}
PHRASES = sorted(KEYWORDS, key=len, reverse=True)
MARKERS = {spec.spelling for spec in TOKEN_REGISTRY if spec.right == "marker_run"}
TERMINATED_OPERATOR_PHRASES = {spec.spelling for spec in TOKEN_REGISTRY if spec.reserved_prefix}
LEX_RE = re.compile(r'(?P<space>\s+)|(?P<line>//[^\n]*)|(?P<block>/\*.*?\*/)|(?P<string>"(?:\\.|[^"\\])*"?)|(?P<char>\'(?:\\.|[^\'\\])*\'?)|(?P<number>\d+(?:\.\d*)?(?:[eE][+-]?\d+)?|\.\d+(?:[eE][+-]?\d+)?)|(?P<ident>[A-Za-z_\u3400-\u9fff][\u3400-\u9fffA-Za-z_0-9]*)|(?P<op>::|->|\+=|-=|\*=|/=|%=|\+\+|--|<=|>=|==|!=|&&|\|\||<<|>>|.)', re.S)

@dataclass
class Token:
    kind: str; value: str; translated: str; offset: int; end: int; line: int; col: int
@dataclass
class FunctionSignature:
    name: str
    return_type: str
    parameter_types: list[str]
    required_parameter_count: int | None = None

@dataclass
class Diagnostic:
    code: str; message: str; detail: str; token: Token | None = None; severity: str = "error"
@dataclass
class Node:
    kind: str
    start: Token | None = None
    end: Token | None = None
    children: list["Node"] = field(default_factory=list)
    text: str = ""
    value: str = ""
    inferred_type: str = "unknown"
    tokens: list[Token] = field(default_factory=list)

class MeowFailure(Exception):
    def __init__(self, diagnostic: Diagnostic): self.diagnostic = diagnostic

def _line_starts(source: str) -> list[int]:
    return [0] + [i + 1 for i, ch in enumerate(source) if ch == "\n"]

def _position(source: str, offset: int, starts: list[int] | None = None) -> tuple[int,int]:
    starts = starts if starts is not None else _line_starts(source)
    row = bisect.bisect_right(starts, offset) - 1
    return row + 1, offset - starts[row] + 1

IDENT_CONT = re.compile(r"[A-Za-z0-9_\u3400-\u9fff]")

def lex(source: str, *, reserve_paw_prefix: bool = True) -> list[Token]:
    # A UTF-8 BOM is accepted at the very start of a source file.
    if source.startswith("\ufeff"):
        source = source[1:]
    out=[]; i=0; starts=_line_starts(source)
    while i < len(source):
        # Preprocessor directives are opaque C++ input. Keep the whole logical
        # directive (including backslash-continued physical lines) unchanged.
        if source[i] == "#":
            line_start = source.rfind("\n", 0, i) + 1
            if not source[line_start:i].strip():
                end = i
                while end < len(source):
                    nl = source.find("\n", end)
                    if nl < 0:
                        end = len(source)
                        break
                    physical = source[end:nl]
                    end = nl + 1
                    if not physical.endswith("\\"):
                        break
                line, col = _position(source, i, starts)
                raw = source[i:end]
                out.append(Token("preprocessor", raw, raw, i, end, line, col))
                i = end
                continue
        # A keyword phrase must end at an identifier boundary. Otherwise a
        # names such as 喵呜声 must remain whole identifiers.
        phrase = next((p for p in PHRASES if source.startswith(p, i)), None)
        if phrase and i + len(phrase) < len(source) and IDENT_CONT.match(source[i + len(phrase)]):
            # The four comparison words ending in 喵 have an explicit lexical
            # seal: the next token may begin immediately (e.g. 大于喵喵 => >{).
            # Structural markers may also touch each other (喵呜 => {}).
            if reserve_paw_prefix and phrase in TERMINATED_OPERATOR_PHRASES:
                pass
            elif phrase in MARKERS:
                run_match=re.match(r"[A-Za-z0-9_\u3400-\u9fff]+",source[i:])
                run=run_match.group(0) if run_match else ""
                if not run or not all(ch in MARKERS for ch in run):
                    phrase = None
            else:
                phrase = None
        if phrase:
            line,col=_position(source,i,starts); out.append(Token("keyword",phrase,KEYWORDS[phrase],i,i+len(phrase),line,col)); i+=len(phrase)
            continue
        m=LEX_RE.match(source,i)
        if not m: raise AssertionError("lexer stalled")
        kind=m.lastgroup or "op"; raw=m.group(); line,col=_position(source,i,starts)
        if kind != "block" and source.startswith("/*", i):
            _diag("E1002", "注释还没结束喵！", "块注释缺少 */。", Token("block","/*","/*",i,i+2,line,col))
        if kind in ("space","line","block"):
            out.append(Token(kind,raw,raw,i,i+len(raw),line,col))
        elif kind in ("string","char"):
            quote='"' if kind=='string' else "'"
            if (len(raw) < 2 or not raw.endswith(quote)
                    or (len(raw[:-1]) - len(raw[:-1].rstrip("\\"))) % 2
                    or "\n" in raw.replace("\\\n", "")):
                raise MeowFailure(Diagnostic("E1002","这句话还没说完喵！","字符串或字符字面量缺少结束引号。",Token(kind,raw,raw,i,i+len(raw),line,col)))
            out.append(Token(kind,raw,raw,i,i+len(raw),line,col))
        elif kind in ("ident", "number"): out.append(Token(kind,raw,raw,i,i+len(raw),line,col))
        else:
            if raw in ("{", "}"):
                raise MeowFailure(Diagnostic("E1009", "花括号猫猫退休啦喵！", "Meow++ 代码块请使用 `喵` 开始、`呜` 结束；原始 `{` / `}` 不属于 Meow++ 源代码语法。", Token("punct",raw,raw,i,i+len(raw),line,col)))
            if raw == ";":
                raise MeowFailure(Diagnostic("E1010", "分号猫猫也退休啦喵！", "Meow++ 语句请使用 `嗷` 结束；原始 `;` 只属于转换后的 C++，不属于 Meow++ 源代码语法。", Token("punct",raw,raw,i,i+len(raw),line,col)))
            out.append(Token("punct",raw,raw,i,i+len(raw),line,col))
        i=m.end()
    line,col=_position(source,len(source),starts); out.append(Token("eof","<EOF>","",len(source),len(source),line,col))
    return out

def _diag(code, message, detail, token): raise MeowFailure(Diagnostic(code,message,detail,token))

DECL_STARTERS = {
    "int", "float", "double", "long", "bool", "char", "void", "auto",
    "std::string", "std::vector", "std::array", "std::map", "std::set",
    "std::pair", "std::tuple", "std::shared_ptr", "std::unique_ptr", "std::weak_ptr",
    "class", "struct", "enum", "using", "namespace", "const", "constexpr", "static",
    "template", "typename", "virtual", "friend",
}


# Expression AST and Pratt parser. Binding powers follow C++-like precedence.
BINARY_BP = {
    "=": (1, 1), "+=": (1, 1), "-=": (1, 1), "*=": (1, 1), "/=": (1, 1), "%=": (1, 1), "||": (2, 3), "&&": (4, 5),
    "==": (6, 7), "!=": (6, 7),
    "<": (8, 9), ">": (8, 9), "<=": (8, 9), ">=": (8, 9),
    "<<": (9, 10), ">>": (9, 10),
    "+": (10, 11), "-": (10, 11),
    "*": (12, 13), "/": (12, 13), "%": (12, 13),
}

class ExpressionParser:
    def __init__(self, tokens):
        self.tokens = [t for t in tokens if t.kind not in ("space", "line", "block")]
        self.i = 0
    def peek(self):
        return self.tokens[self.i] if self.i < len(self.tokens) else None
    def take(self):
        t = self.peek()
        if t is not None: self.i += 1
        return t
    def parse(self, min_bp=0):
        t = self.take()
        if t is None: return None
        v = t.translated
        if v in ("!", "-", "+", "*", "&", "++", "--"):
            next_token = self.peek()
            if next_token is None or next_token.translated in (")", "]", ",", ":"):
                _diag("E1001", "这个错了喵！", f"运算符 `{v}` 后面缺少表达式。", t)
            rhs = self.parse(14)
            lhs = Node("Unary", t, rhs.end, [rhs], value=v)
        elif v == "(":
            if self.peek() is None or self.peek().translated == ")":
                _diag("E1001", "这个错了喵！", "括号里需要一条表达式。", self.peek() or t)
            lhs = self.parse(0)
            if self.peek() and self.peek().translated == ")":
                lhs.end = self.take()
            else:
                _diag("E1006", "括号猫猫打结了喵！", "表达式中的左括号没有对应的右括号。", self.peek() or t)
        elif t.kind in ("string", "char"):
            typ = "string" if t.kind == "string" else "char"
            lhs = Node("Literal", t, t, value=t.value, inferred_type=typ)
        elif t.kind == "ident":
            lhs = Node("Identifier", t, t, value=t.value, inferred_type="unknown")
        elif re.fullmatch(r"(?:\d+\.\d*|\d*\.\d+)(?:[eE][+-]?\d+)?", v):
            lhs = Node("Literal", t, t, value=v, inferred_type="double")
        elif re.fullmatch(r"\d+", v):
            lhs = Node("Literal", t, t, value=v, inferred_type="int")
        elif v in ("true", "false"):
            lhs = Node("Literal", t, t, value=v, inferred_type="bool")
        else:
            if v in BINARY_BP or v in ("?", ":", ",", ";", ")", "]", ".", "->"):
                _diag("E1001", "这个错了喵！", "这里需要一个操作数。", t)
            lhs = Node("RawExpression", t, t, value=v)
        while self.peek() is not None:
            op = self.peek().translated
            # Postfix calls, member access and indexing bind most tightly.
            if op in ("++", "--") and 16 >= min_bp:
                op_t=self.take(); lhs=Node("Unary",lhs.start,op_t,[lhs],value="post"+op); continue
            if op == "(" and 16 >= min_bp:
                open_t = self.take(); args=[]
                if self.peek() and self.peek().translated != ")":
                    while True:
                        args.append(self.parse(0))
                        if self.peek() and self.peek().translated == ",": self.take(); continue
                        break
                close = self.take() if self.peek() and self.peek().translated == ")" else None
                if close is None: _diag("E1006", "括号猫猫打结了喵！", "函数调用缺少右括号 `)`。", self.peek() or open_t)
                lhs = Node("Call", lhs.start, close, [lhs] + [a for a in args if a])
                continue
            if op in (".", "->", "::") and 16 >= min_bp:
                self.take(); member=self.take()
                if member is None or member.kind not in ("ident", "keyword"): _diag("E1001", "这个错了喵！", "成员访问符后面需要成员名称。", self.tokens[-1])
                rhs=Node("Identifier",member,member,value=member.value)
                lhs=Node("Member",lhs.start,member,[lhs,rhs],value=op); continue
            if op == "[" and 16 >= min_bp:
                self.take(); index=self.parse(0); close=self.take() if self.peek() and self.peek().translated=="]" else None
                if close is None: _diag("E1006","括号猫猫打结了喵！","数组下标缺少 `]`。",self.peek() or t)
                lhs=Node("Index",lhs.start,close,[lhs,index] if index else [lhs]); continue
            if op == "?" and min_bp <= 2:
                question=self.take(); yes=self.parse(0)
                if not self.peek() or self.peek().translated != ":":
                    _diag("E1001","这个错了喵！","三元表达式的 `?` 后面需要 `:`。",self.peek() or question)
                self.take(); no=self.parse(2)
                if not no:
                    _diag("E1001","这个错了喵！","三元表达式缺少最后一个分支。",question)
                lhs=Node("Ternary",lhs.start,no.end if no else question,[lhs,yes,no] if yes and no else [lhs],value="?:")
                continue
            bp = BINARY_BP.get(op)
            if bp is None or bp[0] < min_bp: break
            op_t=self.take(); rhs=self.parse(bp[1])
            if rhs is None: _diag("E1001","这个错了喵！",f"运算符 `{op}` 后面缺少表达式。",op_t)
            kind="Assignment" if op == "=" else "CompoundAssignment" if op in ("+=", "-=", "*=", "/=", "%=") else "Binary"
            lhs=Node(kind,lhs.start,rhs.end,[lhs,rhs],value=op)
        return lhs

def parse_simple_ast(tokens):
    clean=[t for t in tokens if t.kind not in ("space","line","block") and t.translated != ";"]
    if not clean: return Node("Empty")
    if clean[0].translated == "return":
        parser=ExpressionParser(clean[1:]) if len(clean)>1 else None
        expr=parser.parse() if parser else None
        if parser and parser.i != len(parser.tokens):
            _diag("E1001","这个错了喵！","返回语句中的表达式还有无法识别的部分。",parser.peek())
        return Node("Return",clean[0],clean[-1],[expr] if expr else [],tokens=clean)
    # A semicolon-terminated function prototype is a declaration, not a call
    # expression. Keep it as a first-class node so signature collection can
    # see declarations before their definitions and callers.
    if any(t.translated == "(" for t in clean):
        info = _function_info(clean)
        forbidden_header_ops = {"=", "+=", "-=", "*=", "/=", "%=", "+", "-", "/", "%", ".", "->"}
        if (info and info[1] not in ("", "unknown") and clean[-1].translated == ")"
                and not any(t.translated in forbidden_header_ops for t in clean[:next(i for i,t in enumerate(clean) if t.translated == "(")])
                and _looks_like_parameter_list(clean)):
            return Node("FunctionDeclaration", clean[0], clean[-1], tokens=clean)
    # Recognize simple built-in type declarations. Complex/template types remain opaque.
    type_names={"int":"int","float":"float","double":"double","long":"long","bool":"bool","char":"char","std::string":"string","auto":"auto"}
    j=0
    while j < len(clean) and clean[j].translated in ("const","static","constexpr"): j+=1
    eq=next((k for k,x in enumerate(clean[j:],j) if x.translated=="="),None)
    # A declaration is a type prefix followed by an identifier, with or without an initializer.
    name_index = (eq - 1) if eq is not None else (len(clean) - 1)
    if name_index > j and clean[name_index].kind=="ident":
        name=clean[name_index]
        type_tokens=clean[j:name_index]
        allowed_prefix=all(t.kind in ("ident","keyword","punct") and t.translated not in ("+","-","*","/","%",".","->") for t in type_tokens)
        ends_like_type = bool(type_tokens) and (type_tokens[-1].translated in (">", ">>") or type_tokens[-1].kind in ("ident", "keyword"))
        allowed_prefix = allowed_prefix and ends_like_type and type_tokens[-1].translated != "::"
        if type_tokens and allowed_prefix:
            raw_type="".join(t.translated for t in type_tokens)
            typ=type_names.get(raw_type,raw_type)
            init=None
            if eq is not None:
                if eq+1 == len(clean):
                    _diag("E1001","这个错了喵！","初始化缺少表达式。",clean[eq])
                parser=ExpressionParser(clean[eq+1:]) if eq+1<len(clean) else None
                init=parser.parse() if parser else None
                if parser and parser.i != len(parser.tokens):
                    _diag("E1001","这个错了喵！","变量初始化表达式中有无法识别的部分。",parser.peek())
            return Node("VariableDeclaration",clean[0],clean[-1],[init] if init else [],value=name.value,inferred_type=typ,tokens=clean)
    ep=ExpressionParser(clean)
    expr=ep.parse()
    if expr is not None and ep.i != len(ep.tokens):
        _diag("E1001", "这个错了喵！", "表达式后还有无法识别的部分。", ep.peek())
    if expr is None or ep.i == 0:
        _diag("E1001", "这个错了喵！", "这里需要一条完整的表达式。", clean[0])
    return Node("ExpressionStatement",clean[0],clean[-1],[expr],tokens=clean)

def _checked_expression(tokens):
    parser = ExpressionParser(tokens)
    expr = parser.parse()
    if parser.peek() is not None:
        _diag("E1001", "这个错了喵！", "表达式后还有无法识别的部分。", parser.peek())
    return expr

class Parser:
    """Structural recursive-descent parser. Expressions remain C++ token sequences for v0.2."""
    def __init__(self,tokens): self.t=[x for x in tokens if x.kind not in ("space","line","block","preprocessor")]; self.i=0; self.nodes=[]
    def peek(self): return self.t[self.i]
    def take(self): x=self.peek(); self.i+=1; return x
    def accept(self,v):
        if self.peek().translated==v or self.peek().value==v: return self.take()
        return None
    def expect(self,v, code="E1001", message="这个错了喵！", detail=None):
        x=self.accept(v)
        if x:return x
        _diag(code,message,detail or f"这里需要 `{v}`，但遇到了 `{self.peek().value}`。",self.peek())
    def parse(self):
        root=Node("Program")
        while self.peek().kind!="eof": root.children.append(self.statement())
        return root
    def _until_statement_delimiter(self, delimiter):
        """Read a case expression or semicolon-terminated statement body."""
        begin = self.i
        stack = []
        pairs = {"(": ")", "[": "]"}
        pending_ternaries = 0
        while True:
            tok = self.peek()
            v = tok.translated
            if not stack and v == delimiter and not pending_ternaries:
                return self.t[begin:self.i], self.take()
            if tok.kind == "eof" or v in ("{", "}", ";"):
                if stack:
                    _diag("E1006", "括号猫猫打结了喵！", f"缺少 `{stack[-1]}`。", tok)
                symbol = "嗷" if delimiter == ";" else ":"
                _diag("E1007", "句子还没说完喵！", f"这条语句缺少 `{symbol}`。", tok)
            if v in pairs:
                stack.append(pairs[v])
            elif v in (")", "]"):
                if not stack or stack.pop() != v:
                    _diag("E1006", "括号猫猫打结了喵！", f"没有匹配的 `{v}`。", tok)
            elif delimiter == ":" and not stack:
                if v == "?":
                    pending_ternaries += 1
                elif v == ":" and pending_ternaries:
                    pending_ternaries -= 1
            self.take()

    def statement(self):
        begin=self.i
        start=self.peek()
        if self.accept(";"): return Node("Empty",start,self.t[self.i-1])
        # C++ access labels inside class/struct bodies are declarations of
        # visibility, not statements that require a semicolon.
        if self.peek().translated in ("public", "private", "protected") and self.i + 1 < len(self.t) and self.t[self.i + 1].translated == ":":
            self.take(); end = self.take()
            return Node("AccessLabel", start, end)
        if self.accept("{"):
            n=Node("Block",start)
            while self.peek().kind!="eof" and self.peek().translated!="}": n.children.append(self.statement())
            n.end=self.expect("}","E1003","门没关好喵！","代码块开始了，但一直没有找到对应的 `呜`。")
            return n
        if start.translated in ("case", "default"):
            self.take()
            children = []
            if start.translated == "case":
                expr_tokens, end = self._until_statement_delimiter(":")
                if not expr_tokens:
                    _diag("E1001", "这个错了喵！", "`遇到` 后面需要一个值。", end)
                children.append(_checked_expression(expr_tokens))
            else:
                end = self.expect(":", "E1007", "句子还没说完喵！", "`其他情况` 后面需要 `:`。")
            if self.peek().kind == "eof" or self.peek().translated == "}":
                _diag("E1001", "这个错了喵！", "分支标签后面需要一条语句。", self.peek())
            body = self.statement()
            children.append(body)
            return Node("Case" if start.translated == "case" else "Default",
                        start, body.end, children, tokens=self.t[begin:self.i])
        if start.translated in ("throw", "friend"):
            self.take()
            body, end = self._until_statement_delimiter(";")
            if start.translated == "throw":
                expr = _checked_expression(body) if body else None
                return Node("Throw", start, end, [expr] if expr else [], tokens=body)
            # Parse the statement boundary here; C++ still validates the friend declaration.
            if not body or (body[0].translated in ("class", "struct") and len(body) == 1):
                _diag("E1001", "这个错了喵！", "`猫猫好友` 后面需要一个声明。", end)
            return Node("Friend", start, end, tokens=body)
        # Control flow: parse condition parentheses, then body; else/catch handled as continuation.
        if self.peek().translated in ("if","while","for","switch","catch"):
            kw=self.take(); n=Node(kw.translated,kw)
            self.expect("(","E1004","括号猫猫走丢了喵！","控制语句后面需要一个左括号 `(`。")
            condition_tokens = self._balanced_until_close("(",")")
            if kw.translated in ("for", "catch"): n.tokens=condition_tokens
            if kw.translated in ("if", "while", "switch"):
                if not condition_tokens:
                    _diag("E1001", "这个错了喵！", "条件不能为空。", kw)
                expr=_checked_expression(condition_tokens)
                n.children.append(Node("Condition",condition_tokens[0],condition_tokens[-1],[expr] if expr else []))
            n.children.append(self.statement())
            if kw.translated=="if" and self.accept("else"): n.children.append(self.statement())
            n.end=n.children[-1].end or self.t[self.i-1]
            return n
        if self.peek().translated == "else":
            _diag("E1001","这个错了喵！","否则前面需要对应的如果。",start)
        if self.peek().translated == "do":
            self.take()
            body = self.statement()
            self.expect("while")
            self.expect("(")
            tokens = self._balanced_until_close("(", ")")
            if not tokens:
                _diag("E1001","这个错了喵！","循环条件不能为空。",start)
            cond = Node("Condition",tokens[0],tokens[-1],[_checked_expression(tokens)])
            return Node("do",start,self.expect(";"),[body,cond])
        if self.peek().translated == "try":
            kw=self.take(); n=Node(kw.translated,kw); n.children.append(self.statement())
            if self.peek().translated != "catch":
                _diag("E1001","这个错了喵！","试试看喵后面需要被抓住喵。",kw)
            while kw.translated=="try" and self.peek().translated=="catch": n.children.append(self.statement())
            n.end=n.children[-1].end or self.t[self.i-1]; return n
        if self.peek().translated=="}":
            _diag("E1005","这只括号是不是多出来了喵？","发现没有对应开始位置的右花括号。",self.peek())
        # Generic C++-style declaration/expression/function/class/namespace construct.
        par=brack=angle=0; seen=False
        while self.peek().kind!="eof":
            x=self.peek(); v=x.translated
            if v=="(" : par+=1
            elif v==")":
                if par==0: _diag("E1006","括号猫猫配错对了喵！","出现了没有匹配左括号的 `)`。",x)
                par-=1
            elif v=="[": brack+=1
            elif v=="]":
                if brack==0:_diag("E1006","括号猫猫配错对了喵！","出现了没有匹配左方括号的 `]`。",x)
                brack-=1
            elif v=="<": angle+=1
            elif v==">" and angle: angle-=1
            elif v==">>" and angle: angle=max(0, angle-2)
            if v=="{" and par==0 and brack==0:
                # Initializer-list braces are not declaration/function bodies.
                previous = self.t[self.i - 1].translated if self.i > 0 else ""
                if previous in ("=", ","):
                    _diag("E1008", "初始化列表喵还在学！", "当前版本暂不支持初始化列表 `喵 ... 呜`；可暂时改用容器构造函数。", x)
                # Header followed by a body (function, class, namespace).
                # Keep the declaration/function header for later semantic analysis.
                header = self.t[begin:self.i]
                self.take(); n=Node("Construct",start,tokens=header)
                while self.peek().kind!="eof" and self.peek().translated!="}": n.children.append(self.statement())
                n.end=self.expect("}","E1003","门没关好喵！","这个声明开启了代码块，但缺少 `呜`。")
                if self.accept(";"): n.end=self.t[self.i-1]
                return n
            if v==";" and par==0 and brack==0:
                self.take()
                statement_tokens = []
                # Recover tokens from the statement's starting index through the semicolon.
                statement_tokens = self.t[begin:self.i]
                node = parse_simple_ast(statement_tokens)
                node.start = start; node.end = x
                return node
            previous = self.t[self.i - 1] if self.i > 0 else None
            can_end_statement = bool(previous and (
                previous.kind in ("ident", "string", "char")
                or previous.translated in (")", "]", "++", "--", "true", "false"
                )
                or bool(re.match(r"\d", previous.translated))
            ))
            if seen and par==0 and brack==0 and angle==0 and can_end_statement and (v in ("return", "if", "while", "for", "switch", "throw", "break", "continue") or v in DECL_STARTERS):
                _diag("E1007","句子还没说完喵！","上一条语句缺少 `嗷`，编译器遇到了下一条语句。",x)
            if v=="}" and par==0 and brack==0:
                if seen:
                    _diag("E1007","句子还没说完喵！","这条语句在代码块结束前缺少 `嗷`。",x)
                return Node("Empty",start,x)
            if x.kind=="eof": break
            seen=True; self.take()
        if par or brack:
            _diag("E1006","括号猫猫配错对了喵！","有左括号或左方括号没有找到对应的右括号。",self.peek())
        if seen: _diag("E1007","句子还没说完喵！","文件结束前，这条语句没有以 `嗷` 结束。",self.peek())
        return Node("Empty",start,self.peek())
    def _balanced_until_close(self,opener,closer):
        depth=1
        start_index=self.i
        while self.peek().kind!="eof":
            x=self.take(); v=x.translated
            if v==opener: depth+=1
            elif v==closer:
                depth-=1
                if depth==0:return self.t[start_index:self.i-1]
        _diag("E1006","括号猫猫配错对了喵！",f"缺少与 `{opener}` 对应的 `{closer}`。",self.peek())

def transpile(source: str) -> str:
    return "".join(t.translated for t in lex(source) if t.kind!="eof")

def _type_compatible(expected: str, actual: str) -> bool:
    if expected in ("auto", "unknown") or actual in ("unknown", "auto"):
        return True
    if expected == actual:
        return True
    numeric={"char","int","long","float","double"}
    return (expected in numeric and actual in numeric) or (expected == "bool" and actual in numeric) or (actual == "bool" and expected in numeric)

def _qualified_name(node: Node | None) -> str:
    if node is None:
        return ""
    if node.kind == "Identifier":
        return node.value
    if node.kind == "Member" and node.value == "::" and len(node.children) == 2:
        return _qualified_name(node.children[0]) + "::" + _qualified_name(node.children[1])
    return ""

def _expr_type(node: Node | None, scopes: list[dict[str,str]], check_names=True, functions=None, namespace_prefix="") -> str:
    if node is None: return "void"
    if node.kind == "Literal": return node.inferred_type
    if node.kind == "Identifier":
        for scope in reversed(scopes):
            if node.value in scope:
                node.inferred_type=scope[node.value]
                return node.inferred_type
        if functions and (node.value in functions or namespace_prefix + node.value in functions):
            node.inferred_type = "function"
            return "function"
        if check_names:
            _diag("E2001", "这只变量猫猫不认识喵！", f"变量 `{node.value}` 在当前作用域中尚未声明。", node.start)
        return "unknown"
    if node.kind == "Member":
        # Namespace-qualified names are resolved as one symbol (n::value),
        # never by leaking namespace members into the enclosing scope.
        if node.value == "::":
            qualified = _qualified_name(node)
            for scope in reversed(scopes):
                if qualified in scope:
                    node.inferred_type = scope[qualified]
                    return node.inferred_type
            if functions and qualified in functions:
                node.inferred_type = "function"
                return "function"
            if check_names:
                _diag("E2001", "这只变量猫猫不认识喵！", f"限定名称 `{qualified}` 在当前作用域中尚未声明。", node.start)
            return "unknown"
        # A member's right-hand identifier is a field/method name, not a local variable.
        _expr_type(node.children[0],scopes,check_names,functions,namespace_prefix)
        return "unknown"
    if node.kind == "Call":
        arg_types = [_expr_type(arg,scopes,check_names,functions,namespace_prefix) for arg in node.children[1:]]
        callee = node.children[0] if node.children else None
        call_name = _qualified_name(callee) or (callee.value if callee and callee.kind == "Identifier" else "")
        candidates = (functions or {}).get(namespace_prefix + call_name, [])
        if not candidates:
            candidates = (functions or {}).get(call_name, [])
        if candidates:
            same_arity = [sig for sig in candidates
                          if (sig.required_parameter_count if sig.required_parameter_count is not None else len(sig.parameter_types))
                          <= len(arg_types) <= len(sig.parameter_types)]
            if not same_arity:
                expected = sorted({(sig.required_parameter_count if sig.required_parameter_count is not None else len(sig.parameter_types), len(sig.parameter_types)) for sig in candidates})
                _diag("E2003", "参数数量对不上喵！", f"函数 `{call_name}` 的参数数量范围为 {expected}，但收到了 {len(arg_types)} 个。", node.start)
            exact = [sig for sig in same_arity if all(p == a or a == "unknown" for p, a in zip(sig.parameter_types, arg_types))]
            compatible = exact or [sig for sig in same_arity if all(_type_compatible(p, a) for p, a in zip(sig.parameter_types, arg_types))]
            if not compatible:
                expected = [sig.parameter_types for sig in same_arity]
                _diag("E2004", "参数好像放错位置喵！", f"函数 `{call_name}` 的参数类型与实参不匹配；候选参数类型：{expected}，实际类型：{arg_types}。", node.start)
            returns = {sig.return_type for sig in compatible}
            return next(iter(returns)) if len(returns) == 1 else "unknown"
        return "unknown"
    if node.kind == "Index":
        _expr_type(node.children[0],scopes,check_names,functions,namespace_prefix)
        if len(node.children)>1: _expr_type(node.children[1],scopes,check_names,functions,namespace_prefix)
        return "unknown"
    if node.kind == "Unary":
        typ=_expr_type(node.children[0],scopes,check_names,functions,namespace_prefix) if node.children else "unknown"
        return "bool" if node.value=="!" else typ
    if node.kind == "Ternary" and len(node.children)==3:
        _expr_type(node.children[0],scopes,check_names,functions,namespace_prefix)
        yes=_expr_type(node.children[1],scopes,check_names,functions,namespace_prefix); no=_expr_type(node.children[2],scopes,check_names,functions,namespace_prefix)
        return yes if yes==no else "unknown"
    if node.kind in ("Binary","Assignment","CompoundAssignment") and len(node.children)==2:
        left=_expr_type(node.children[0],scopes,check_names,functions,namespace_prefix)
        right=_expr_type(node.children[1],scopes,check_names,functions,namespace_prefix)
        if node.kind in ("Assignment", "CompoundAssignment"):
            if not _type_compatible(left,right):
                _diag("E2002", "这两只猫合不来喵！", f"赋值两侧类型不兼容：左侧 `{left}`，右侧 `{right}`。", node.start)
            return left
        if node.value in ("==","!=","<",">","<=",">=","&&","||"): return "bool"
        if left==right: return left
        if left in ("int","long","char") and right in ("int","long","char"): return "int"
        if left in ("int","long","char","float","double") and right in ("int","long","char","float","double"): return "double" if "double" in (left,right) else "float"
        return "unknown"
    return node.inferred_type or "unknown"

def _normalize_type(tokens: list[Token]) -> str:
    raw = "".join(t.translated for t in tokens if t.translated not in ("const", "static", "constexpr", "inline", "virtual"))
    return {"std::string": "string"}.get(raw, raw or "unknown")


def _matching_paren(tokens, left: int) -> int:
    """Return the index of the ')' matching the '(' at *left*, or len(tokens)."""
    depth = 0
    for i in range(left + 1, len(tokens)):
        v = tokens[i].translated
        if v == "(":
            depth += 1
        elif v == ")":
            if depth == 0:
                return i
            depth -= 1
    return len(tokens)


def _parameter_parts(header, left):
    """Split once at top-level commas. A default value may compare with <."""
    right = _matching_paren(header, left)
    parts, part = [], []
    angle = paren = bracket = 0
    default = False
    for token in header[left+1:right]:
        v = token.translated
        if not (paren or bracket or angle):
            if v == ",":
                parts.append(part)
                part = []
                default = False
                continue
            if v == "=":
                default = True
        if v == "(":
            paren += 1
        elif v == ")":
            paren -= 1
        elif v == "[":
            bracket += 1
        elif v == "]":
            bracket -= 1
        elif not default and not (paren or bracket):
            if v == "<":
                angle += 1
            elif v in (">", ">>"):
                angle = max(0, angle - len(v))
        part.append(token)
    if part:
        parts.append(part)
    return [p for p in parts if not (len(p) == 1 and p[0].translated == "void")]


def _looks_like_parameter_list(tokens) -> bool:
    """True when the parenthesized part of *tokens* looks like a parameter list.

    A direct-initialization variable such as `int x(1)` or `string s("hi")`
    must not be mistaken for a prototype: their arguments are expressions, not
    declarations. Unnamed parameters such as `int f(int)` are still accepted.
    """
    left = next((i for i, t in enumerate(tokens) if t.translated == "("), None)
    if left is None:
        return False
    chunks = _parameter_parts(tokens, left)
    for part in chunks:
        part = part[:next((i for i, t in enumerate(part) if t.translated == "="), len(part))]
        if not part:
            return False
        if any(t.kind in ("number", "string", "char") for t in part):
            return False
    return True

def _function_info(header: list[Token]):
    left = next((i for i,t in enumerate(header) if t.translated == "("), None)
    if left is None or left == 0:
        return None
    name_token = header[left - 1]
    if name_token.kind != "ident":
        return None
    return_type = _normalize_type(header[:left - 1])
    if return_type.startswith("template") or return_type in ("", "unknown"):
        return_type = "unknown"
    chunks = _parameter_parts(header, left)
    parameter_types=[]; parameter_names={}
    for part in chunks:
        part = part[:next((i for i,t in enumerate(part) if t.translated == "="), len(part))]
        if len(part) == 1 and part[0].translated == "void":
            continue
        if not part:
            continue
        named = (len(part) > 1 and part[-1].kind == "ident"
                 and part[-2].translated != "::"
                 and any(t.translated not in ("const","volatile") for t in part[:-1]))
        typ = _normalize_type(part[:-1] if named else part)
        parameter_types.append(typ)
        if named:
            parameter_names[part[-1].value] = typ
    return name_token.value, return_type, parameter_types, parameter_names

def _function_parameters(header: list[Token]) -> dict[str,str]:
    info = _function_info(header)
    return info[3] if info else {}

def _required_parameter_count(header: list[Token]) -> int:
    """Count parameters without defaults; nested template/call commas do not split."""
    left = next((i for i, t in enumerate(header) if t.translated == "("), None)
    if left is None:
        return 0
    chunks = _parameter_parts(header, left)
    return sum(not any(t.translated == "=" for t in part) for part in chunks)


def _collect_function_signatures(nodes: list[Node], prefix="", result=None):
    result = result if result is not None else {}
    for node in nodes:
        if node.kind == "FunctionDeclaration":
            info = _function_info(node.tokens)
            if info:
                name, return_type, parameter_types, _ = info
                key = prefix + name
                result.setdefault(key, []).append(FunctionSignature(
                    key, return_type, parameter_types, _required_parameter_count(node.tokens)))
                if not prefix:
                    result.setdefault(name, result[key])
            continue
        if node.kind != "Construct":
            continue
        is_namespace = any(t.translated == "namespace" for t in node.tokens)
        is_class = any(t.translated in ("class", "struct") for t in node.tokens)
        has_parens = any(t.translated == "(" for t in node.tokens)
        if is_namespace:
            ns_name = next((t.value for t in node.tokens if t.kind == "ident"), None)
            _collect_function_signatures(node.children, prefix + (f"{ns_name}::" if ns_name else ""), result)
        elif is_class:
            class_name = next((t.value for t in node.tokens if t.kind == "ident"), None)
            _collect_function_signatures(node.children, prefix + (f"{class_name}::" if class_name else ""), result)
        elif has_parens and not any(t.translated == "template" for t in node.tokens):
            info = _function_info(node.tokens)
            if info:
                name, return_type, parameter_types, _ = info
                key = prefix + name
                result.setdefault(key, []).append(FunctionSignature(
                    key, return_type, parameter_types, _required_parameter_count(node.tokens)))
                # Class-free unqualified functions are available by their ordinary name.
                if not prefix:
                    result.setdefault(name, result[key])
    return result

def _analyze_nodes(nodes: list[Node], scopes: list[dict[str,str]], functions=None, return_type=None, namespace_prefix=""):
    functions = functions or {}
    for node in nodes:
        if node.kind=="VariableDeclaration":
            init_type=_expr_type(node.children[0],scopes,functions=functions,namespace_prefix=namespace_prefix) if node.children else "unknown"
            if node.children and not _type_compatible(node.inferred_type,init_type):
                _diag("E2002", "这两只猫合不来喵！", f"变量 `{node.value}` 声明为 `{node.inferred_type}`，但初始值是 `{init_type}`。", node.start)
            scopes[-1][node.value]=node.inferred_type if node.inferred_type!="auto" else init_type
        elif node.kind=="Return":
            actual = _expr_type(node.children[0],scopes,functions=functions,namespace_prefix=namespace_prefix) if node.children else "void"
            if return_type is None:
                _diag("E2006", "这里不是函数喵！", "`返回` 只能出现在函数体内部。", node.start)
            if return_type and return_type != "unknown":
                if return_type == "void" and node.children:
                    _diag("E2005", "这只函数猫猫不需要返回值喵！", f"void 函数不能返回 `{actual}`。", node.start)
                if return_type != "void" and not node.children:
                    _diag("E2005", "函数还少了一个返回值喵！", f"函数返回类型是 `{return_type}`，但这里没有返回值。", node.start)
                if node.children and not _type_compatible(return_type, actual):
                    _diag("E2005", "返回值类型对不上喵！", f"函数需要返回 `{return_type}`，但实际返回 `{actual}`。", node.start)
        elif node.kind in ("Case", "Default"):
            # The label does not create a scope. The backend checks constant
            # expressions and forbids illegal jumps across initializations.
            _analyze_nodes(node.children[-1:], scopes, functions, return_type, namespace_prefix)
        elif node.kind=="Throw":
            if node.children:
                _expr_type(node.children[0], scopes, check_names=False,
                           functions=functions, namespace_prefix=namespace_prefix)
        elif node.kind=="catch":
            params = node.tokens
            # Handle the ordinary named catch declaration, not catch (...) or
            # an unnamed type such as `const ns::Error&`.
            prefix = [t for t in params[:-1] if t.translated not in ("const", "&", "*")]
            binding = {}
            if params and params[-1].kind == "ident" and prefix and prefix[-1].translated != "::":
                if prefix[-1].translated not in ("volatile", "const"):
                    binding[params[-1].value] = _normalize_type(prefix)
            _analyze_nodes(node.children, scopes + [binding], functions, return_type, namespace_prefix)
        elif node.kind=="Condition":
            if node.children: _expr_type(node.children[0],scopes,functions=functions,namespace_prefix=namespace_prefix)
        elif node.kind=="ExpressionStatement":
            if node.children: _expr_type(node.children[0],scopes,functions=functions,namespace_prefix=namespace_prefix)
        elif node.kind=="Block":
            scopes.append({}); _analyze_nodes(node.children,scopes,functions,return_type,namespace_prefix); scopes.pop()
        elif node.kind=="for":
            scopes.append({})
            parts=[]; chunk=[]; depth=0
            for tok in node.tokens:
                if tok.translated=="(": depth+=1
                elif tok.translated==")": depth-=1
                if tok.translated==";" and depth==0:
                    parts.append(chunk); chunk=[]
                else: chunk.append(tok)
            parts.append(chunk)
            if len(parts) != 3:
                _diag("E1001", "这个错了喵！", "巡逻喵需要两个分隔符。", node.start)
            if parts and parts[0]: _analyze_nodes([parse_simple_ast(parts[0])],scopes,functions,return_type,namespace_prefix)
            if len(parts)>1 and parts[1]:
                cond=_checked_expression(parts[1])
                if cond: _expr_type(cond,scopes,functions=functions,namespace_prefix=namespace_prefix)
            if len(parts)>2 and parts[2]:
                inc=_checked_expression(parts[2])
                if inc: _expr_type(inc,scopes,functions=functions,namespace_prefix=namespace_prefix)
            for child in node.children:
                if child.kind=="Block": scopes.append({}); _analyze_nodes(child.children,scopes,functions,return_type,namespace_prefix); scopes.pop()
                else: _analyze_nodes([child],scopes,functions,return_type,namespace_prefix)
            scopes.pop()
        elif node.kind in ("if","while","switch","try","else","do"):
            for child in node.children:
                if child.kind=="Block": scopes.append({}); _analyze_nodes(child.children,scopes,functions,return_type,namespace_prefix); scopes.pop()
                else: _analyze_nodes([child],scopes + [{}],functions,return_type,namespace_prefix)
        elif node.kind=="Construct":
            has_parens=any(t.translated=="(" for t in node.tokens)
            is_class=any(t.translated in ("class","struct") for t in node.tokens)
            is_namespace=any(t.translated=="namespace" for t in node.tokens)
            if is_namespace:
                ns_name = next((t.value for t in node.tokens if t.kind=="ident"), None)
                namespace_scope = {}
                nested_prefix = namespace_prefix + (f"{ns_name}::" if ns_name else "")
                _analyze_nodes(node.children, scopes + [namespace_scope], functions, return_type, nested_prefix)
                if ns_name:
                    for name, typ in namespace_scope.items():
                        scopes[-1][f"{ns_name}::{name}"] = typ
                else:
                    # Members of an anonymous namespace are visible in this
                    # translation unit through the enclosing namespace scope.
                    scopes[-1].update(namespace_scope)
            elif has_parens and not is_class:
                info = _function_info(node.tokens)
                fn_return = info[1] if info else "unknown"
                scopes.append(_function_parameters(node.tokens))
                _analyze_nodes(node.children,scopes,functions,fn_return,namespace_prefix)
                scopes.pop()
            elif is_class:
                class_name = next((t.value for t in node.tokens if t.kind == "ident"), None)
                scopes.append({})
                class_prefix = namespace_prefix + (f"{class_name}::" if class_name else "")
                _analyze_nodes(node.children,scopes,functions,return_type,class_prefix)
                scopes.pop()
            else:
                _analyze_nodes(node.children,scopes,functions,return_type,namespace_prefix)

def analyze(root: Node, macro_names=None) -> None:
    functions = _collect_function_signatures(root.children)
    # Macro identifiers are expanded by the C++ preprocessor, so the Meow++
    # front end knows their existence but deliberately does not infer a type.
    global_scope = {name: "unknown" for name in (macro_names or set())}
    _analyze_nodes(root.children,[global_scope],functions)

def _preprocessor_macros(tokens: list[Token]) -> set[str]:
    names=set()
    for token in tokens:
        if token.kind != "preprocessor":
            continue
        define = re.match(r"#\s*define\s+([A-Za-z_][A-Za-z_0-9]*)", token.value)
        undef = re.match(r"#\s*undef\s+([A-Za-z_][A-Za-z_0-9]*)", token.value)
        if define:
            names.add(define.group(1))
        elif undef:
            names.discard(undef.group(1))
    return names

def parse(source: str) -> Node:
    tokens=lex(source)
    root=Parser(tokens).parse()
    analyze(root,_preprocessor_macros(tokens))
    return root

def render_diagnostic(d: Diagnostic, filename: str, source: str, mood="cute"):
    t=d.token; line=t.line if t else 1; col=t.col if t else 1
    lines=source.splitlines(); excerpt=lines[line-1] if 0 < line <= len(lines) else ""
    playful={"E1001":"这个错了喵！","E1003":"门没关好喵！","E1006":"括号猫猫打结了喵！","E1007":"句子还没说完喵！","E1002":"这句话还没说完喵！"}
    playful.update({"E2001":"这只变量猫猫躲哪儿去了喵？","E2002":"这两只猫合不来喵！","E1009":"花括号猫猫退休啦喵！","E1010":"分号猫猫也退休啦喵！","E2003":"参数数量对不上喵！","E2004":"参数好像放错位置喵！","E2005":"返回值和函数约定不一样喵！","E2006":"这里不是函数喵！"})
    serious={"E1001":"语法错误","E1003":"代码块未闭合","E1006":"括号不匹配","E1007":"语句未结束","E1002":"字面量未闭合","E2001":"使用了未声明的变量","E2002":"类型不匹配","E1009":"请使用喵和呜替代花括号","E1010":"请使用嗷替代分号","E2003":"函数参数数量不匹配","E2004":"函数参数类型不匹配","E2005":"函数返回值类型不匹配","E2006":"函数外使用 return"}
    title=serious.get(d.code,d.message) if mood=="serious" else playful.get(d.code,d.message) if mood=="playful" else d.message
    print(f"{filename}:{line}:{col}: {d.severity} {d.code}: {title}",file=sys.stderr)
    if excerpt:
        print(f"  {excerpt}",file=sys.stderr); print("  "+" "*(max(col,1)-1)+"^",file=sys.stderr)
    print(f"  {d.detail}",file=sys.stderr)

def find_compiler(requested):
    candidates = ["clang++", "g++", "c++"]
    if os.name == "nt":
        # Match the STL configured by the Visual Studio developer shell.
        if os.environ.get("VSCMD_VER") or os.environ.get("VCToolsInstallDir"):
            candidates.insert(0, "cl")
        else:
            candidates.append("cl")
    if requested:
        candidates = [requested]
    for c in candidates:
        if c and shutil.which(c): return [shutil.which(c)]
    return None

def main():
    try:
        return _main()
    except OSError as exc:
        print(f"文件或编译器操作失败：{exc}", file=sys.stderr)
        return 3


def _main():
    # Keep diagnostics readable in Windows PowerShell and UTF-8 terminals.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, OSError, ValueError):
            pass
    ap=argparse.ArgumentParser(prog="meowc",description="Meow++ compiler — parse cat-flavoured C++ and compile it.")
    ap.add_argument("source")
    modes = ap.add_mutually_exclusive_group()
    modes.add_argument("-o", "--output")
    modes.add_argument("--emit-cpp")
    modes.add_argument("--check", action="store_true", help="front-end checks only")
    modes.add_argument("--verify", action="store_true", help="also type-check generated C++ without linking")
    ap.add_argument("--static", action="store_true", help="link statically on Windows (MSVC /MT, MinGW -static)")
    ap.add_argument("--compiler")
    ap.add_argument("--std", default="c++17")
    ap.add_argument("--keep-cpp", action="store_true")
    ap.add_argument("--mood",choices=["cute","playful","serious"],default="cute",help="diagnostic voice")
    ap.add_argument("--version",action="version",version=f"Meow++ {VERSION}")
    a=ap.parse_args(); src=Path(a.source)
    if a.static and os.name != "nt":
        ap.error("--static is supported only on Windows")
    if not src.is_file():
        print("这只源文件猫猫不见啦喵！",file=sys.stderr); return 2
    try: source=src.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        print("源文件编码不对喵！请使用 UTF-8。",file=sys.stderr); return 2
    try:
        parse(source)
        line_name=str(src).replace("\\", "\\\\").replace('"', '\\"')
        generated=("// Generated by Meow++ v"+VERSION+"\n#include <iostream>\n#include <string>\n#include <vector>\n#include <array>\n#include <map>\n#include <set>\n#include <tuple>\n#include <memory>\n#include <utility>\n#include <stdexcept>\n\n"+f'#line 1 "{line_name}"\n'+transpile(source)+"\n")
    except MeowFailure as e: render_diagnostic(e.diagnostic,str(src),source,a.mood); return 2
    except Exception as e:
        d=Diagnostic("E9000","哈——代码在咬我喵！",f"编译器内部异常：{type(e).__name__}: {e}")
        render_diagnostic(d,str(src),source,a.mood); return 70
    if a.check:
        print(f"语法检查通过喵！：{src}"); return 0
    output = Path(a.emit_cpp or a.output) if (a.emit_cpp or a.output) else src.with_suffix(".exe" if os.name=="nt" else "")
    keep = src.with_suffix(".meow.generated.cpp")
    destinations = [] if a.verify else [output]
    if a.keep_cpp and not a.emit_cpp:
        destinations.append(keep)
    seen = [src]
    for target in destinations:
        if any(target.resolve() == other.resolve() or
               (target.exists() and other.exists() and target.samefile(other)) for other in seen):
            print(f"输出路径冲突：{target}", file=sys.stderr)
            return 2
        seen.append(target)
    if a.emit_cpp:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(generated, encoding="utf-8")
        print(f"已生成 C++：{output}")
        return 0
    compiler = find_compiler(a.compiler)
    if not compiler:
        print("找不到 C++ 编译器。请安装 GCC、Clang 或使用 VS 开发者命令行。", file=sys.stderr)
        return 3
    if not a.verify:
        output.parent.mkdir(parents=True, exist_ok=True)
    # Stage alongside the destination, so publishing a successful build is atomic.
    with tempfile.TemporaryDirectory(dir=None if a.verify else output.parent) as tmp:
        work = Path(tmp).resolve()
        cpp = work / "source.cpp"
        binary = work / ("program.exe" if os.name == "nt" else "program")
        cpp.write_text(generated, encoding="utf-8")
        include = str(src.resolve().parent)
        if Path(compiler[0]).name.lower() in ("cl", "cl.exe"):
            cmd = compiler + ["/nologo", "/EHsc", "/utf-8", f"/std:{a.std}", "/I"+include, str(cpp)]
            if a.static:
                cmd.append("/MT")
            cmd += ["/Zs"] if a.verify else [f"/Fo:{work / 'source.obj'}", f"/Fe:{binary}"]
        else:
            cmd = compiler + [f"-std={a.std}", "-iquote", include, str(cpp)]
            if a.static and not a.verify:
                cmd.append("-static")
            cmd += ["-fsyntax-only"] if a.verify else ["-o", str(binary)]
        result = subprocess.run(cmd, check=False)
        if result.returncode:
            print("后端 C++ 检查失败，请查看上方诊断。", file=sys.stderr)
            return result.returncode
        if a.keep_cpp:
            keep.write_text(generated, encoding="utf-8")
        if a.verify:
            print(f"前端和 C++ 检查通过喵！{src}")
        else:
            binary.replace(output)
            print(f"编译成功喵！\n输出文件：{output}")
    return 0

if __name__=="__main__": raise SystemExit(main())
