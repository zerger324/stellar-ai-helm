# 4.6.2 附加模式使用说明与工具清单

本文是“手动启动的 4.6.2 游戏 + `serve_existing_game.py`”日常入口的速查。4.5.2 历史实机逐项记录见 [usage-4.5.2.md](usage-4.5.2.md)，版本兼容矩阵与实机验收口径见 [compatibility.md](compatibility.md)，连接细节和身份校验见 [attach-existing.md](attach-existing.md)，早期工具的逐项证据见 [direct-control.md](direct-control.md)。

> **验证状态提示**：本页记录的 `Corona Borealis v4.6.2 (9281)` 已完成静态 PE/地址映射、`scripts/scan_native_profile.py --require-462`（78/78 唯一签名命中）、Node VM 守卫与模拟内存执行测试、4.6.2 存档 schema 解析、4.6.2 知识包编译与离线单元测试；**4.6.2 实机运行验收待本机启动 4.6.2 游戏后执行**，下表未将 4.5.2 的实机结果外推为 4.6.2 已实机通过。

## 1. 准备

1. **游戏与可执行文件校验**：目标构建为 **`Corona Borealis v4.6.2 (9281)`**（存档 `metadata.game_version` 为 `"Corona Borealis v4.6.2"`），本机 `stellaris.exe` 精确 SHA-256 为 `acacab222b23eac42b350ce6f0eb951b036cde3c6f282625dee33b2b3e710f38`（`47,419,512` 字节）。对应完整原生命令配置（`observation_only=False`），通过 `src/stellaris_autopilot/native_profile_462.py` 映射并带 78 条实时代码前缀守卫；SHA-256 或实时代码签名不符直接拒绝原生控制。单人、非铁人存档。
2. **补丁后核对**：未来 `4.6.*` 小补丁发布后，先运行 `python scripts/scan_native_profile.py <path-to-stellaris.exe>` 验证二进制 SHA-256 与 78 条代码前缀签名。
3. **可选 Mod 版本**：`mod/stellaris_ai_autopilot/descriptor.mod`、`mod/stellaris_ai_autopilot.mod.template` 与 `install-mod` 已声明 `supported_version="v4.6.*"`（持久战役桥接为 `supported_version="4.6.*"`）。
4. **用户目录与语言/分辨率**：游戏按 `<Steam>\steamapps\common\Stellaris\userdir.txt` 选择用户目录（或默认 Documents），MCP 的 `--user-dir` 必须指向同一个目录。`scripts/serve_existing_game.py` 会读取用户目录 `settings.txt` 中的语言设置（如 `language="l_simp_chinese"` → `localisation/simp_chinese`，找不到时回退 `english`）用于解析待处理事件标题与选项；兼容常见 `2560×1600` / `2560×1440` 中文桌面环境。
5. **启动方式**：正常启动游戏（不要带 `-qsowned=`，那是持久战役启动器的标记），读档后保持**暂停**。一台机器只开一个游戏；多开时由人在本机用 `--pid` 指定。

## 2. 编译知识包与启动 MCP

先为本机 4.6.2 编译版本化知识库（已在本机编译验证 `artifacts/qs-game-knowledge-462.json`，含 23,692 条、92 类定义、48 条歧义，`--out` 也可作为 `--output` 简写）：

```powershell
.\.venv\Scripts\python.exe -m stellaris_autopilot.knowledge `
  --game-dir "<Steam>\steamapps\common\Stellaris" `
  --output artifacts/qs-game-knowledge-462.json `
  --game-version "Corona Borealis v4.6.2"
```

启动附加模式 MCP 服务：

```powershell
.\.venv\Scripts\python.exe scripts\serve_existing_game.py `
  --state-dir <附加状态目录> `
  --game-dir "<Steam>\steamapps\common\Stellaris" `
  --extended `
  --knowledge-bundle artifacts\qs-game-knowledge-462.json
```

- `--extended`：开放本文第 5 节的全部玩法工具（不加时只有研究/区划/建筑/暂停与 `fleet_wait` / `fleet_orbit` 两种舰队订单）。
- `--allow-test-event`：仅测试档使用。开放 `test_setup_*` 与 `establish_test_contact` 等测试动作，**不要在正式存档上开启**。
- `--knowledge-bundle`：可选的版本化知识库；政策、物种权利、恒星基地模块/建筑、陆军类型、事件与舰船知识等工具需要它来核对定义。省略时默认依次查找仓库相对路径 `artifacts/qs-game-knowledge.json` 与 `artifacts/qs-game-knowledge-462.json`。

## 3. 4.6.2 存档结构与指令适配变化

- **区域特化三级映射（`zone_slots`）**：4.6.2 将原本直接挂在区划下的 `zones` 拆为 `districts.<id>.zone_slots` → 顶层 `zone_slots.<zone_slot_id>`（含 `zone_slot` 槽位键与可选 `zone` 句柄）→ `zones.<zone_id>`。`saves.py` 在 `planets_by_id[].zones_by_id[]` 与 `zone_slots[].slots[]` 中保留 `zone_slot_id` 与 `slot_key`；`availability.py` 优先按 `slot_key` 匹配槽位定义（应对星球 `potential` 过滤导致槽位序号前移，例如 `slot_energy_urban` 出现在 `slot_index: 0`）。调用 `convert_zone(planet_id, district_id, slot_index, target_zone_id)` 时参数格式不变，后端会解析并透传 `zone_slot_id`，后置核验检查 `buildable_zone.zone_slot == int(zone_slot_id)`（不再混用位置下标）。
- **0 进度科研队列省略 `progress`**：4.6.2 中刚入队且尚未推进的 `<area>_queue` 条目会省略 `progress` 字段。`saves.py` 对 `game_version >= 4.6` 的此类条目解析为 `progress: 0.0`、`progress_known: true`；队列缺失或出现非法的 `progress` 值仍严格判为未知。
- **帝国政策回退读取**：当 4.6.2 存档在国家块使用 `active_policies` 而省略 `policies` 时，`_empire_build` 回退读取 `active_policies`（存在重复/歧义 `policies` 块时保持未知）。

## 4. 典型流程

1. `session_brief()`（尚未连接时内部调用一次 `connect_game(retry=false)`；游戏须已暂停）或 `connect_game()` → `attached_status()` 确认 `connected`。
2. `observe_empire()` 默认返回 `view="brief"` 规划视图；需要完整状态时传 `view="full"`。需要最新数据时先 `request_observation()`。每次观察（会话已连接且暂停时）都会用游戏自带的 potential/allow 校验刷新可用性：决议/政策/法令/区域特化只返回通过 potential 的项，并标 `enactable` 与失败原因。
3. 调用玩法工具。默认是 **fast 模式**：游戏自带校验器接受命令后立即返回 `command_accepted`（`deferred_verification: pending`），不做逐条核验 dump。随后一次 `request_observation` 或（若有待核验项）`session_brief` 会打一份 dump，用 `deferred_verification.verifications[]`（字段 `id` / `action` / `status` / `reason`，status 为 `verified` / `failed` / `unverified`）结算所有已接受的操作。`observe_empire` 只读、不 dump；若有未结算的 accepted 写操作，会标 `deferred_verification.pending=true`。需要逐步严格核验时，给 `execute_plan(..., verify=true)` 或设置 `STELLARIS_AUTOPILOT_VERIFY=1`（此时返回 `command_verified`）。`blocked` 带原因，未发出命令。未在延期核验中确定的操作会留在日志（`unverified`），**不要换 ID 重放**。
4. 推进时间：`set_paused(false)` / `set_paused(true)`，或 `execute_plan` 批量执行（支持 1 到 20 步串行）。`convert_zone` 传 `planet_id`、`district_id`、`slot_index`、`target_zone_id`，目标只从 `zone_slots[].slots[].available_zones` 里 `enactable=true` 的项选。外交仍用已有 `propose_*` / `close_borders` 等 kind，没有 `propose_diplomacy` kind。
5. 结束：`checkpoint_game()`（检查点写入 `save games/qs_mcp`，不覆盖原存档）→ `disconnect_game(save=true)` 或 `disconnect_game(save=false)`。游戏保持运行。

## 5. 玩法工具与验证状态（4.6.2）

> 说明：`4.5.2` 实机逐项证据请查阅 [usage-4.5.2.md](usage-4.5.2.md) 与 [direct-control.md](direct-control.md)。下表严格区分已完成离线验证的部分与**待实机验证**的部分。

| 类别 | 工具 | 4.6.2 当前状态 |
| --- | --- | --- |
| 连接/时间 | `connect_game` `attached_status` `checkpoint_game` `disconnect_game` `set_paused` `probe_connection` | `attached_runtime` 读入 `Corona Borealis v4.6.2` 版本校验与知识包回退已通过离线测试；4.6.2 实机连接/暂停/检查点待实机验证 |
| 观察 | `observe_empire(view)` `request_observation(view)` `session_brief` `list_actions` `status` | 4.6.2 存档解析（`zone_slots` / `slot_key` / `zone_slot_id`、0 进度科研队列、`active_policies`）、`brief` 视图输出与 `l_simp_chinese` 事件目录已通过离线测试；实机 dump 待实机验证 |
| 研究/建设 | `select_research` `queue_district` `queue_building` `upgrade_building` `demolish_building` `convert_zone` `cancel_construction` `move_queue_item` | `convert_zone` 的 `zone_slot_id` 解析与 `buildable_zone.zone_slot` 后置核验、按 `slot_key` 匹配可用性已通过离线测试；4.6.2 实机运行待实机验证 |
| 造舰/舰队 | `queue_ship` `queue_colony_ship` `issue_order` `survey_planet` `build_station` `colonize_planet` `set_fleet_stance` | 原生地址经 `native_profile_462.py` 静态映射并带 78 条守卫（78/78 磁盘命中 + Node VM 测试）；4.6.2 实机运行待实机验证 |
| 政策/法令 | `list_policies` `set_policy` `activate_edict` `deactivate_edict` | `active_policies` 解析与知识库编译已离线验证；4.6.2 实机运行待实机验证 |
| 物种权利 | `list_species_rights` `set_species_right` | 知识库编译与原生映射已准备（非主物种仍保持 `options_known=false`）；4.6.2 实机运行待实机验证 |
| 星球决议 | `list_planet_decisions` `enact_planet_decision` | 知识库编译与原生映射已准备；4.6.2 实机运行待实机验证 |
| 恒星基地 | `queue_starbase_module` `queue_starbase_building` `queue_defense_platform` | 知识库编译与原生映射已准备；4.6.2 实机运行待实机验证 |
| 陆军 | `recruit_army` `recruit_armies_at_starbase` | 知识库编译与原生映射已准备；4.6.2 实机运行待实机验证 |
| 宣称 | `add_system_claim` | 原生映射已准备；4.6.2 实机运行待实机验证 |
| 事件 | `list_pending_events` `choose_event_option` | `serve_existing_game.py` 已支持按 `settings.txt` 自动检测 `l_simp_chinese`；4.6.2 实机选择选项待实机验证 |
| 外交 | `list_diplomacy` `close_borders` `open_borders` `insult` `make_rival` `end_rivalry` `recall_embassy` `improve_relations` `harm_relations` `propose_diplomacy` | 原生映射已准备；4.6.2 实机运行待实机验证 |
| 战争 | `list_wars` `declare_war(target_country_id, war_goal)` `offer_peace(target_country_id, terms, war_id)` | 原生映射已准备；4.6.2 实机运行待实机验证 |
| 舰船设计 | `list_ships` `set_ship_design(ship_id, design_id)` | 原生映射已准备；4.6.2 实机运行待实机验证 |
| 舰船知识 | `list_ship_sizes()` `list_ship_sections(ship_size)` `list_ship_components(slot_size, component_type, query)` `list_ship_designs()` | 已从本机 4.6.2 安装数据编译知识库（23,692 条、92 类）供离线/只读查询 |

## 6. 已知限制

- **4.6.2 实机运行验收尚待在本机运行中的 4.6.2 游戏上执行**：在完成真实游戏附加与后置条件复验前，不能将 4.5.2 的实机通过记录视为 4.6.2 实机证明。
- **未实现**：联邦与附庸、星区管理、领袖招募与任命、新建/编辑舰船设计。
- **非主物种权利**：游戏原生命令路径只处理主物种，非主物种权利选项保持未知。
- **互不侵犯条约与结束宿敌**：互不侵犯条约在 4.5.2 中曾被引擎硬编码逻辑静默拒绝；`end_rivalry` 受宣布后 10 年冷却限制。
- 宏观国策、内阁、传统和飞升仍由使用者决定；本项目不会切换到游戏原生 AI 托管。
