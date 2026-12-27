# MCP Tool Profiles

四種模式各自支援 `ISAAC_MCP_OUTPUT_SCHEMA=on_demand`（預設）和 `inline`。前者透過 [MCP 資源](PROGRESSIVE_DISCLOSURE.md#按需取得輸出規格) 讀取這個模式中的工具規格，後者隨每次清單一起提供。只有 `progressive` 另支援在同一連線內指定工具載入輸出規格。兩者都保留結構化回覆與語意標註。

`ISAAC_MCP_TOOL_PROFILE` 由啟動 MCP Server 的程序提供。[.env.example](../../.env.example) 建議使用 `progressive`。未提供時保留 `legacy`。切換模式不會改變 Extension 的 TCP 連接埠或命令註冊表。

| 模式 | 首次列舉 | 如何選擇 |
|---|---|---|
| `progressive` | [核心查詢與管理工具](DISCLOSURE_INVENTORY.md) | 可更新清單的用戶端。按需取得操作欄位，受保護操作先提交整份計畫 |
| `consolidated` | [合併名稱清單](TOOL_INVENTORY_CONSOLIDATED.md) | 用戶端只在啟動時列舉。使用下方的主要名稱 |
| `legacy` | [相容名稱清單](TOOL_INVENTORY.md) | 未設定時的相容模式，保留舊流程 |
| `full` | 新舊名稱的聯集 | 遷移和契約測試。相同名稱只計一次 |

啟動獨立服務時，在同一個 PowerShell 指定模式。若由 Codex 啟動，請直接修改[用戶端設定](PROGRESSIVE_DISCLOSURE.md)。

```powershell
$env:ISAAC_MCP_TOOL_PROFILE = "progressive"
.\.venv\Scripts\python.exe -m isaac_mcp.server
```

## Runtime discovery

不要從 README、connector 畫面或歷史 task 推測 active profile。連到實際 endpoint 後查詢 MCP `tools/list` 與 `get_capabilities(detail="summary")` 的 `data.mcp_server`：

| Active profile | `public_tool_count` | Probe tools |
|---|---:|---|
| `progressive` | session-specific | `discover_tools`、`load_tools`、`preflight_plan` 與核心查詢常駐，其他工具和操作依選擇變更。 |
| `legacy` | source-derived | 有 `play_simulation`、`open_gripper`；沒有 `control_timeline`、`control_gripper`。 |
| `consolidated` | source-derived | 有 `control_timeline`、`control_gripper`；沒有 `play_simulation`、`open_gripper`。 |
| `full` | source-derived | 新舊名稱都存在，只供 migration 與 contract verification。 |

若 client 顯示 legacy 名稱，但 active endpoint 回報 `consolidated` 並對 legacy call 回 `Unknown tool`，代表 client 保存了舊 tool schema，或 public URL 指向另一個 server instance。先核對 public endpoint 的 `tools/list`，再重新連線並讓 connector 重新 discovery。短期 migration 可使用 `full`；完成更新後應回到選定的 production profile。

## 合併對照

下表的主要名稱同時適用於 `consolidated` 和 `progressive`。後者只會在已選擇工具或輪到該計畫步驟時列出非核心工具。`discover_tools` 可在載入前查詢指定分支的 schema。

| 類別 | Consolidated tool | `action` / selector | 被取代的 legacy tools |
|---|---|---|---|
| Prim | `query_prim` | `list`, `get` | `list_prims`, `get_prim_info` |
| USD Semantic | `semantic_labels` | `get`, `set` | `get_semantic_labels`, `set_semantic_labels` |
| USD Attribute | `typed_attribute` | `get`, `set` | `get_typed_attribute`, `set_typed_attribute` |
| Rigid Body | `physics_body_config` | `get`, `configure` | `get_physics_body`, `configure_physics_body` |
| Collision | `collision_group` | `get`, `create` | `get_collision_group`, `create_collision_group` |
| Physics Joint | `physics_joint` | `get`, `create` | `get_physics_joint`, `create_physics_joint` |
| Simulation | `control_timeline` | `play`, `pause`, `stop` | `play_simulation`, `pause_simulation`, `stop_simulation` |
| Robot Library | `robot_library` | `list`, `refresh` | `list_available_robots`, `refresh_robot_library` |
| Robot Joint Read | `get_joint_state` | 原 schema | `get_joint_positions` |
| Robot Joint Control | `set_joint_command` | `mode=position\|velocity\|effort` | `set_joint_positions` |
| Gripper | `control_gripper` | `set_width`, `open`, `close` | `set_gripper_width`, `open_gripper`, `close_gripper` |
| AGV / Mobile Base | `control_mobile_base_velocity` | `set`, `stop` | `set_mobile_base_velocity`, `stop_mobile_base` |
| Robot Motion | `motion_job` | `get`, `cancel` | `get_motion_status`, `cancel_motion` |
| Camera Capture | `capture_camera_output` | `output_type=rgb\|depth\|...` | `capture_image` |
| Material Definition | `material_definition` | `get`, `create` | `get_material`, `create_material` |
| Material Binding | `material_binding` | `get`, `apply` | `get_material_binding`, `apply_material` |
| Lighting | `light_config` | `create`, `modify` | `create_light`, `modify_light` |
| Human | `query_human` | `list`, `get` | `list_humans`, `get_human` |
| Human Action | `set_human_action` | `target`, `look_at`, `idle` | `set_human_target`, `set_human_look_at`, `set_human_idle` |
| ROS 2 Publisher | `create_ros2_publisher` | `publisher_type=clock\|tf\|joint_state\|camera\|lidar` | `create_ros2_clock_publisher`、`create_ros2_tf_publisher`、`create_ros2_joint_state_publisher`、`create_ros2_camera_publisher`、`create_ros2_lidar_publisher` |
| SDG | `sdg_job_control` | `get`, `cancel` | `get_sdg_job_status`, `cancel_sdg_job` |
| Generic Job | `job_control` | `get`, `cancel` | `get_job_status`, `cancel_job` |
| Action Graph | `query_action_graph` | `list`, `get` | `list_action_graphs`, `get_action_graph` |
| Action Graph Connection | `action_graph_connection` | `connect`, `disconnect` | `connect_action_graph`, `disconnect_action_graph` |
| ScriptNode | `script_node_source` | `configure`, `reload` | `configure_script_node`, `reload_script_node` |

每個 consolidated tool 都呼叫原本的 legacy wrapper，而不是複製 Extension payload 邏輯。缺少 branch-specific 必填參數時回 `INVALID_ARGUMENT`，不會送出 runtime command。

## 相容性規則

- 沒有設定環境變數時仍為 `legacy`。
- `legacy` 保留既有名稱。剛體設定改為只更新指定欄位，所有 profile 都會在型別轉換前拒絕未知鍵，詳見[呼叫契約](CALL_CONTRACT.md)。
- `consolidated` 只隱藏被取代的 public wrappers；未參與合併的 tools 保持原樣。
- `full` 同時公開新舊入口，適合遷移與比對。日常操作選用 `progressive` 或 `consolidated`。
- `get_capabilities` 回報目前 profile 與 public tool count；client 不應硬編碼數量。
