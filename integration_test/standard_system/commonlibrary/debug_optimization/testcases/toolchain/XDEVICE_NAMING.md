# xDevice 用例命名与 CodeCheck G.NAM.01

OpenHarmony Python 规则 **G.NAM.01** 要求模块文件名为 **snake_case**。

本目录 xDevice / Hypium 用例沿用上游惯例：

- 文件名：`Test<Module>Verify.py`（与 `toolchain/**/<Class>.json` 中 `py_file` 一致）
- 类名：与文件名同名的 PascalCase

重命名为 `test_module_verify.py` 会破坏现有 `main.py run -l` 列表与 JSON 配置，且与 integration 仓历史用例不一致。

**建议在 MR / CodeCheck 中为 `integration_test/.../debug_optimization/testcases/toolchain/**` 配置 G.NAM.01 豁免或白名单。**