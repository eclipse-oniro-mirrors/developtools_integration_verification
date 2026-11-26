# xDevice 用例命名与 CodeCheck G.NAM.01

OpenHarmony **G.NAM.01** 要求 Python 模块文件名为 **snake_case**。

`testcases/toolchain/debug/`（docs/11 A–O）已统一：

| 项 | 约定 |
|----|------|
| 文件名 | `test_<module>_verify.py`（及少量 `test_session_enable_disable.py` 等） |
| 类名 | 与文件名**完全一致**（含大小写），继承 `TestCase` |
| JSON | `toolchain/debug/<同名>.py` |
| `main.py run -l` | 与类名相同，如 `test_breakpoint_hit_verify` |

**实测（Script-0203016）**：若仅改 `.py` 文件名、类名仍用 `test_xxxVerify`，xDevice 会在加载阶段失败。须 **py + 类名 + json + `-l`** 同步改名。

批量工具：`debug_optimization/tools/codecheck_snake_debug_cases.py`（Windows 下 `Test*.py` glob 会误匹配已改名的 `test_*.py`，脚本内已加 `stem.startswith("Test")` 防护）。

`exception`、`hotreload` 及 CPU/堆采样用例子目录（与 debug 同级，见仓库 `testcases/toolchain/` 树形布局）命名整改可复用 `tools/codecheck_snake_debug_cases.py`。

**CodeCheck 整改范围**：仅修改 `debug_optimization/testcases/` 与 `debug_optimization/resource/` 下的文件（**不含** `resource/md/`、`resource/hap/`，见仓库根 `SUBMIT_SCOPE.md`）；**不改** `aw/`、`docs/`、`skills/`、`scripts/` 等。WordsTool / G.CLS.06 / OAT.4 等脚本默认只扫可提交范围（`codecheck_wordtool_md.py` 已跳过 `resource/md/`）。

**integration 仓同步**：`skills/integration-verify-sync/integration_verify_sync.py` 镜像 `testcases/` + `resource/` 到 `developtools_integration_verification/.../debug_optimization/`；`resource/md/`、`resource/hap/` 同样不提交。**push 后**执行 `integration_verify_sync.py gate --mr 1169`（`check dco` + `start build`）。