# 版本与实机兼容

目标适配最近实机或离线验证的构建，不固定旧版本。实际版本来源为 `inspect` 输出的 `metadata.game_version`，来自存档 `version` / `savegame_version`，不从项目 README、系统日期或模型回答推测。

## 受审查的可执行文件构建矩阵

| 游戏版本 | `stellaris.exe` SHA-256（大小） | 控制范围（`observation_only`） | 原生映射与当前验证状态 |
| --- | --- | --- | --- |
| **`Cygnus v4.5.2 (9776)`** | `400df27c82ddc845aa9dce79bd468d81f18f060d299cd263e3afa93aef4f7a83` | `False`（完整原生命令） | 原始基准构建；已在本机完成实机控制、延期核验与重载检查点验收（详见 [usage-4.5.2.md](usage-4.5.2.md) 与 [direct-control.md](direct-control.md)） |
| **`Cygnus v4.5.3`** | `2f0fc2a91ccec9f77d390a5d198195927158c22444216a03596a23007fb3eafb` | `True`（`observation_pause_checkpoint_only`） | 56 个重定位地址 + 32 条 32 字节代码前缀守卫；只允许观察、核验暂停为 true、连接探针与检查点，拒绝玩法与时间推进写入 |
| **`Corona Borealis v4.6.2 (9281)`** | `acacab222b23eac42b350ce6f0eb951b036cde3c6f282625dee33b2b3e710f38`（`47,419,512` 字节） | `False`（完整原生命令） | 经 `src/stellaris_autopilot/native_profile_462.py` 映射并带 78 条实时代码前缀守卫；`scan_native_profile.py --require-462`（`78/78` 实时代码前缀命中）、Node VM 模拟内存执行测试、4.6.2 存档解析与 4.6.2 知识包已验证，实机运行验收待本机启动 4.6.2 游戏后执行 |

其他构建或未匹配的哈希一律拒绝原生调用。未来 `4.6.*` 小补丁发布后，可先运行下述校验脚本核对二进制 SHA-256 与 78 条代码前缀签名：

```powershell
python scripts/scan_native_profile.py "<path-to-stellaris.exe>"
```

本机安装为 Cygnus v4.5.2 (9776)，不是对官方最新发行版的判断。单人非铁人隔离存档已真实通过 MCP 暂停/恢复、暂停观察、精确舰队等待/同系统环绕、三领域正常科研选择，以及实际扣费的城市区划和指定分区研究实验室建设入队。建设的殖民地 ID 与物理星球 ID 分别核对，旧的直接数值相等验证已废弃。精确 EXE SHA-256 和 Frida 17.9.4 同时锁定；其他构建禁止原生调用。建筑升级/拆除、造舰、跨系统勘察/建站/殖民等仍需各自验证。详见 [逐项直接控制](direct-control.md)。

全局机制资料包含本机 4.5.2（22,539 条、92 类、44 条歧义）与 4.6.2（`artifacts/qs-game-knowledge-462.json`，23,692 条、92 类、48 条歧义，对应 `game_version="Corona Borealis v4.6.2"`）的飞升、传统、起源、国民理念、内阁、特质、政策等定义，知识覆盖不会赋予操作权限。官方/灰机 Wiki 当前返回挑战页或 401/403，正文尚未导入。数据包版本不匹配会拒绝查询；安装数值 Mod 后需要重建资料。

## Corona Borealis v4.6.2 (9281) 适配要点

- **版本标识与 Mod**：存档 `metadata.game_version` 为 `"Corona Borealis v4.6.2"`；`mod/stellaris_ai_autopilot/descriptor.mod`、`mod/stellaris_ai_autopilot.mod.template` 与 `install-mod` 已更新为 `supported_version="v4.6.*"`（`serve_campaign.py` 临时桥接为 `supported_version="4.6.*"`）。
- **存档 schema 变化**：
  - 区域特化从 `districts.<id>.zones` 变为 `districts.<id>.zone_slots` → 顶层 `zone_slots` → `zones`；观察与规划保留 `zone_slot_id` 和 `slot_key`，`convert_zone` 传参透传 `zone_slot_id` 并按 `buildable_zone.zone_slot == int(zone_slot_id)` 核验；可用性匹配优先使用 `slot_key`（应对星球 `potential` 过滤导致的槽位序号前移）。
  - 0 进度入队科研在 `<area>_queue` 中省略 `progress` 字段，`saves.py` 在 `game_version >= 4.6` 时解析为 `0.0`（`progress_known=true`）。
  - 国家政策支持 `active_policies` 回退读取（不掩盖重复/冲突 `policies`）。
- **本地化与桌面环境**：`scripts/serve_existing_game.py` 会从解析到的用户目录 `settings.txt` 自动识别 `l_simp_chinese`（`localisation/simp_chinese`）用于待处理事件展示；兼容 `2560×1600` 与 `2560×1440` 中文环境，`profile_settings.py` 在持久战役中保留既有显示配置不覆盖分辨率。
- **知识包编译命令**：
  ```powershell
  python -m stellaris_autopilot.knowledge --game-dir "<Steam>\steamapps\common\Stellaris" --output artifacts/qs-game-knowledge-462.json --game-version "Corona Borealis v4.6.2"
  ```
  （`--out` 也可作为 `--output` 简写；`serve_existing_game.py` 与 `serve_campaign.py` 在省略 `--knowledge-bundle` 时均已支持回退查找 `artifacts/qs-game-knowledge-462.json`。）

## Live 4.6.2 Runtime Verification (Pending Live Game Session)

> **4.6.2 实机运行验收：待本机启动 4.6.2 游戏后执行**

- **当前已完成（离线 / 静态 / 模拟 VM）**：
  - 本地 `Corona Borealis v4.6.2 (9281)` `stellaris.exe`（`47,419,512` 字节，SHA-256 `acacab222b23eac42b350ce6f0eb951b036cde3c6f282625dee33b2b3e710f38`）静态 PE 分析与 `scripts/scan_native_profile.py --require-462` 校验（`78 / 78` 唯一前缀命中本地 `stellaris.exe`）；
  - `tests/test_native_builds_462.py`（含 Node VM 守卫与模拟内存执行测试，覆盖核心与扩展脚本翻译）；
  - 真实 4.6.2 存档 schema 只读解析（`zone_slots`、`buildable_zone.zone_slot`、0 进度科研队列、`active_policies`）；
  - 本机 4.6.2 知识包编译（`artifacts/qs-game-knowledge-462.json`，23,692 条定义，92 类目录）；
  - 全量 `pytest`、`ruff` 与 `uv build` 构建验证。
- **待实机验证（尚未在运行中的 4.6.2 进程上执行，待本机启动游戏实测后勾选）**：
  - `[ ]` Frida `17.9.4` 注入 `Corona Borealis v4.6.2` 进程并全部通过 78 条 live-code 签名守卫
  - `[ ]` `connect_game` / `session_brief` / 暂停态核验与私有窗口消息唤醒（`set_paused`）
  - `[ ]` `observe_empire` / `request_observation` 与游戏中可用性校验器调用（决议/政策/法令/区划/建筑/区域特化/战争目标/星港）
  - `[ ]` 4.6.2 写入闭环与延期核验：`select_research`、`queue_district`、`queue_building`、`convert_zone`（`buildable_zone.zone_slot` 句柄）、舰队订单、外交/事件/造舰及 `checkpoint_game` / 重载验证

## 历史记录（4.5.2 与早期版本）

此前 Windows 原生驱动初始化、文件 ChangeTime、源码包与独立 wheel、4.2.4/4.4.6/4.5.2 真实存档读取仍保留。旧 UI 宏与全面外交尚无兼容认证。版本配置或 `doctor` 的 policy-ready 输出不能理解为自动操作兼容认证。

本机运行游戏后，实际前台窗口身份、客户区尺寸读取及 DPI 坐标检查已通过，客户区为 2560×1600。Windows 窗口截图接口返回 `SetIsBorderRequired failed: unsupported interface (0x80004002)`；已通过 Steam 的 F12 本地截图读取实际界面，并核对暂停、物理学候选项及保存菜单。项目点击路径已增加目标点的根窗口命中检查，拒绝前台仍为游戏但点击点被其他窗口遮挡的情况。具体科研与保存宏的完整闭环尚待验收，不能把窗口读取或 UI 导航成功当成动作结果。

每次游戏升级后：

1. 安装升级后的可选 Mod，观察 `error.log`；先运行只记录日志的 `event saa.1 <国家ID>`。
2. 用该版本的新非铁人单人存档运行 `inspect`，确认玩家、战役、资源、战争、科技及动作验证所需字段。字段未知时停止相应动作，不对旧字段名猜测补值。
3. 重新核对本机的 UI 宏与后置条件。中文、2560×1440 是当前目标；启用 UI Mod 或修改 UI 缩放后使用单独配置并重新校准。
4. 手动试验对应事件/宏，然后验证新存档中的具体队列或订单；日志和按键不算结果。
5. 完成本机验证后把观察到的完整版本写入本地 `verified_game_version`，并锁定 `campaign_id`。游戏再次升级后版本不匹配会拒绝实时操作。

云网络当前阻止指定 Wiki；官方最新补丁查询也需要允许官方信息域名。环境配置草稿保存不等于运行时已经联网。研究记录保留参考项目的历史版本，仅作为来源信息。
