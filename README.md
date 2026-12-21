# MeowPy — Meow++ → Python 3 转译器

把 [Meow++](https://github.com/BornToSave-R/MeowPlusPlus)（猫猫语）转译成 Python 3。
`meowc.py` 的词法/语法分析得到 AST，`meowpy.py` 再把 AST 发成 Python 代码，`python3` 直接跑——不用编译。

## 用法

```sh
meowpy hello.meow            # 转成 hello.py 并运行
meowpy hello.meow --emit-py  # 只打印生成的 Python
meowpy hello.meow --check    # 只做语法检查
meowpy hello.meow -o out.py --no-run
```

也可以直接 `python3 meowpy.py hello.meow`。

## 例子

`examples/hello.meow`：

```meow
小猫整数 main() 喵
  小猫输出 吐出 "你好，世界！喵～" 吐出 小猫换行 嗷
  返回 0 嗷
呜
```

转成：

```python
def main():
    print("你好，世界！喵～", sep='')
    return 0

if __name__ == "__main__":
    main()
```

## 支持

- 变量声明、赋值与复合赋值（`变成`、`加变成` …）
- `如果 / 否则`、`当`、`先做喵 … 当`、`巡逻喵`（能识别 `for i in range(...)` 模式，其余自动降级为 while）
- 函数、`类 / 结构`、构造（自动变 `__init__`）、方法（自动补 `self`）
- `小猫输出`（`<<` 链 → `print(..., sep='')`）、`小猫输入`（`>>` → `_meow_read()`）
- 比较/逻辑运算（`&&` → `and`、`||` → `or`、`!` → `not`）、三元表达式
- `std::stod/stoi` → `float/int`，`std::ifstream` → `open`，`std::getline` → `readline`，`std::chrono::seconds` + `sleep_for` → `time.sleep`
- `--check` 用 Python 自己的 `compile()` 验证输出

## 限制

- `switch / case`、`template`、STL 容器（`std::vector` 等）、指针算术还没转
- `meowc.py` 和 `meowpy.py` 要放在同一目录（复用词法器和 AST）
- `meowc.py` 来自 [BornToSave-R/MeowPlusPlus](https://github.com/BornToSave-R/MeowPlusPlus)（MIT）

## License

MIT
