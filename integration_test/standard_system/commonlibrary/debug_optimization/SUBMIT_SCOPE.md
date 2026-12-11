# debug_optimization 提交范围（integration 仓）

自上游 `arkcompiler/debug_optimization` 同步 **`testcases/`**、**`resource/`**（`skills/integration-verify-sync/integration_verify_sync.py`）。

## 不提交（仅本地对照 / 设备安装）

| 路径 | 说明 |
|------|------|
| `resource/md/` | 完整测试设计 md（11/12/13/15 等），**不进 MR** |
| `resource/hap/` | 预编译 HAP，本地构建或拷贝，**不进 MR**（见 `.gitignore`） |
| `resource/baseline/` | 本地 baseline zip，**不进 MR** |
| `resource/hqf/` | 热重载 HQF 与补丁，本地/DevEco 产出，**不进 MR** |
| `resource/project/ExceptionTestDemo/` 等 | 仅 **DebugTestDemo** 进 MR，其它 Demo 工程本地对照 |
| `testcases/toolchain/exception/` 等 | 仅 **`testcases/toolchain/debug/`** 用例进 MR |
| `testcases/toolchain/XDEVICE_NAMING.md` | CodeCheck 命名说明，本地对照 |
| `testcases/toolchain/debug/03-条件断点-Demo映射.md` | 设计映射，本地对照 |
| `testcases/toolchain/debug/用例与设计文档对照.md` | 覆盖统计，本地对照 |
| `testcases/toolchain/debug/_gen_module_tests.py` | 用例生成脚本，本地维护 |

## 可提交（integration 仓 MR 范围）

- `testcases/toolchain/debug/test_*_verify.py`、**`*.json`**（不含 `_gen_module_tests.py`）
- `resource/project/DebugTestDemo/**`

其余目录仍可由 `integration_verify_sync.py sync` 镜像到本地，但 **不得** `git add` / 提交。
