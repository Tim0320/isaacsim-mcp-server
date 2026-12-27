# IsaacSim-MCP

讓 Codex 或其他 MCP 用戶端查詢與操作正在執行的 NVIDIA Isaac Sim。可讀取 USD 場景、設定剛體與材質、控制機器人、擷取相機與 LiDAR 資料，也能使用 ROS 2、Replicator 和人員模擬。

[Windows 安裝](docs/getting-started/INSTALLATION_WINDOWS.md) · [按需載入與完整範例](docs/reference/PROGRESSIVE_DISCLOSURE.md) · [逐工具參數表](docs/reference/DISCLOSURE_INVENTORY.md) · [所有文件](docs/README.md)

[AI 操作技能](skills/isaacsim-mcp/SKILL.md) · [繁體中文操作指南](skills/isaacsim-mcp/SKILL.zh-TW.md)

## 工具怎麼載入

在支援更新工具清單的用戶端，建議使用 `progressive`。連線時只列出 **5 個核心查詢和 3 個管理工具**。不知道工具名或群組時，可直接用中文或英文關鍵字搜尋。

```json
{"name":"discover_tools","arguments":{"query":"重啟"}}
```

這次查詢會找到 `diagnostics` 群組的 `runtime_control`。在 `data.matches[0]` 內，`prepare` 是前檢指令，`example` 是對應的呼叫範例。搜尋不會載入或執行範例。請先確認儲存選項和操作授權。詳見[從關鍵字取得呼叫範例](docs/reference/PROGRESSIVE_DISCLOSURE.md#從關鍵字取得呼叫範例)。

```text
IsaacSim MCP
│
├─ Core · 核心查詢常駐                                core
│  ├─ get_capabilities        版本、連線與支援範圍
│  ├─ get_runtime_status      程序與連線診斷
│  ├─ get_scene_info          場景摘要
│  ├─ get_simulation_state    時間軸與模擬狀態
│  └─ query_prim              列舉或讀取 Prim
│
├─ 管理工具常駐
│  ├─ discover_tools          搜尋操作與範例、查群組或指定參數
│  ├─ load_tools              取代目前連線的選擇
│  └─ preflight_plan          先檢查整份操作計畫
│
└─ 按需載入                                           群組 ID
   ├─ Physics                 剛體、碰撞與關節        physics
   ├─ Robot                   機器人與控制器          robot
   ├─ Camera / LiDAR          感測器與擷取            sensors
   ├─ Material                材質與綁定              materials
   ├─ ROS 2                   發布器與工作流程        ros2
   ├─ Human                   人員與導航              humans
   ├─ Stage                   場景與 USD 合成         stage
   ├─ Geometry                幾何與變換              geometry
   ├─ Lighting                燈光                    lighting
   ├─ Timeline                播放與步進              timeline
   ├─ Assets                  模型與匯入              assets
   ├─ Motion                  運動規劃                motion
   ├─ Artifacts               輸出檔案                artifacts
   ├─ OmniGraph               節點與連線              graphs
   ├─ Replicator              合成資料                sdg
   ├─ Jobs                    背景工作                jobs
   ├─ Diagnostics             記錄與稽核              diagnostics
   └─ Scripts                 受管制腳本              scripts
```

呼叫時使用右側小寫 ID。例如 Camera 與 LiDAR 共用 `sensors`。管理工具獨立於功能分組。群組只決定可見性，仍須確認目標、權限、物理後端和時間軸。

具名查詢 `discover_tools` 預設提供該操作的 `inputSchema` 和 `annotations`。例如 `physics_body_config` 的 `get` 標為唯讀，`configure` 會寫入。完整清單見[逐工具與操作標註表](docs/reference/DISCLOSURE_INVENTORY.md)。

四種模式預設按需提供輸出規格。要驗證剛體回覆，可讀取 `isaacsim://tools/physics_body_config/output-schema`。在 `progressive` 也可呼叫 `discover_tools`，傳入 `{"name":"physics_body_config","schema":"output"}`。需要在每個工具上看到 `outputSchema` 的用戶端，可設定 `ISAAC_MCP_OUTPUT_SCHEMA=inline` 後重連 MCP。詳見[按需載入範例](docs/reference/PROGRESSIVE_DISCLOSURE.md#按需取得輸出規格)。

呼叫後直接讀取 `structuredContent.status`、`code`、`data` 與 `readback`。舊用戶端可繼續解析 `structuredContent.result` 或首個文字區塊。詳細規則見[回覆格式與相容性](docs/reference/RESPONSE_SCHEMA.md)。

## 快速開始

主要驗證環境為 Windows、Isaac Sim 6.0.1 和 PhysX。本機操作無需外部 API key。請安裝 Python 3.10 以上版本與 `uv`，再執行下列 PowerShell 指令。若已有專案，直接進入原目錄更新相依套件。

```powershell
git clone https://github.com/Tim0320/isaacsim-mcp-server.git F:\IsaacSim-MCP
Set-Location F:\IsaacSim-MCP
uv sync --frozen
```

### 1. 載入 Isaac Sim Extension

已設定自動載入時，直接開啟 Isaac Sim 即可。第一次可在 Extensions 加入專案根目錄，啟用 `isaac.sim.mcp_extension` 並開啟自動載入。也可從專案執行 `.\scripts\run_isaac_sim.ps1` 啟動一次。兩種方式擇一，避免重複占用 `127.0.0.1:8766`。

主動重啟 Isaac Sim 時，從 `diagnostics` 載入 `runtime_control`。先停止時間軸並完成前檢，再送出 `{"action":"restart","save":true,"save_path":null}`。有來源檔就寫回原檔，未命名場景會產生新檔。詳見[儲存、重啟與重新連線](docs/concepts/RUNTIME_SUPERVISION.md)。

只有需要監控異常退出與有限次自動重啟時，才使用 `.\scripts\run_isaac_sim_supervised.ps1`。多 GPU 選擇、Extension 搜尋路徑及連線檢查見 [Windows 安裝指南](docs/getting-started/INSTALLATION_WINDOWS.md)。

### 2. 讓 Codex 啟動 MCP Server

在 `%USERPROFILE%\.codex\config.toml` 合併以下設定。若已經有對應區段，直接修改區段內的鍵。請保留既有工具權限，並將路徑改成實際安裝位置。

```toml
[mcp_servers."isaac-sim-live"]
command = 'F:\IsaacSim-MCP\.venv\Scripts\python.exe'
args = ["-m", "isaac_mcp.server"]

[mcp_servers."isaac-sim-live".env]
ISAAC_MCP_TRANSPORT = "stdio"
ISAAC_MCP_HOST = "127.0.0.1"
ISAAC_MCP_PORT = "8766"
ISAAC_MCP_TOOL_PROFILE = "progressive"

[features]
mcp_tool_list_changed = true
```

`mcp_tool_list_changed` 是 **Codex 全域功能**。本機驗證版本 `0.179.0-alpha.5.1` 將它列為開發中。以 `codex features list` 核對版本支援。修改後重啟 Codex，再用 `get_capabilities(detail="summary")` 確認 `data.mcp_server.tool_profile` 和 `public_tool_count`。只改用戶端設定時，Isaac Sim 可保持開啟。

[.env.example](.env.example) 示範 `progressive`。MCP Server 的連線與工具模式不會自動讀取 `.env` 或 `.env.example`，省略 profile 時仍使用 `legacy`。支援 JSON 設定或有狀態 Streamable HTTP 的用戶端見[其他連線方式](docs/getting-started/INSTALLATION_WINDOWS.md)。

只有使用 [USD Search 或 Beaver3D](docs/getting-started/INSTALLATION_WINDOWS.md#選用外部服務) 時才需要在 Isaac Sim 設定金鑰。Extension 可從專案根目錄的本機 `.env` 讀取 `NVIDIA_API_KEY`、`ARK_API_KEY` 與 `BEAVER3D_MODEL`。請勿把真實值寫進 `.env.example`。

| 使用情境 | `ISAAC_MCP_TOOL_PROFILE` | 清單 |
|---|---|---|
| 可在同一連線重新取得 `tools/list` | `progressive` | 核心與管理工具常駐，依操作更新參數，寫入前檢查計畫 |
| 只在啟動時讀取工具 | `consolidated` | 固定的合併名稱，適合不支援動態清單的用戶端 |
| 舊版工作流程或未設定 | `legacy` | 固定的舊名稱 |
| 遷移與契約測試 | `full` | 同時提供新舊名稱 |

### 3. 用唯讀操作確認動態載入

以下每段 JSON 都是一次 MCP `tools/call` 的 `params`。若介面已選擇工具，只填 `arguments` 內的欄位。

直接搜尋「讀取剛體」。這一步不改變工具清單。已知群組時也可以用 `{"group":"physics"}` 列舉成員。

```json
{"name":"discover_tools","arguments":{"query":"讀取剛體"}}
```

接著只載入讀取剛體的操作。收到 `notifications/tools/list_changed` 後，用戶端應重新取得 `tools/list`。此時 `physics_body_config` 的 `action` 只有 `get`，不會顯示質量等寫入參數。

```json
{"name":"load_tools","arguments":{"tools":[{"name":"physics_body_config","selectors":{"action":"get"}}]}}
```

以 `query_prim` 找到場景內已存在的物件，再將下例路徑換成實際路徑。

```json
{"name":"physics_body_config","arguments":{"action":"get","prim_path":"/World/Cube"}}
```

呼叫 `load_tools` 並傳入空物件即可回到起始清單。每次載入都會取代之前的選擇，並取消待執行計畫。

### 4. 寫入前先檢查整份計畫

以「建立方塊、設定 5 kg 動態剛體、建立物理材質、綁定並讀回」為例，先把每一步的 `name` 和 `arguments` 放入 `preflight_plan.steps`。若第 3 步指定 `restitution=2.0`，整份計畫會以 `PLAN_INVALID` 拒絕，方塊也不會建立。反彈係數的有效範圍為 0 到 1。

前檢只做靜態檢查。通過後仍須按順序呼叫原具名工具，每一步的參數須與計畫一致。遇到失敗或部分完成就停止並讀回現況。已完成的步驟不會自動復原。完整 JSON、預覽限制及錯誤處理見[方塊範例](docs/reference/PROGRESSIVE_DISCLOSURE.md)與[呼叫契約](docs/reference/CALL_CONTRACT.md)。

## 常見問題

| 現象 | 先檢查哪裡 |
|---|---|
| 啟動後仍有大量舊工具 | 看 `get_capabilities` 回報的 profile。確認用戶端真正啟動的 Python 路徑、環境變數與安裝版本。 |
| `load_tools` 成功，清單或欄位卻沒變 | 保持同一個 session，確認用戶端收到通知後會再列舉。同名工具的 schema 也要更新。 |
| `ISAAC_RUNTIME_UNAVAILABLE` | 用 `get_runtime_status` 查連線，確認 Extension 在正確的 Isaac Sim 中監聽 8766。詳見[復原流程](docs/concepts/RUNTIME_SUPERVISION.md)。 |
| `PLAN_REQUIRED`、`TOOL_NOT_LOADED` | 已核准的寫入需先前檢。唯讀操作可先載入。參閱[錯誤碼](docs/reference/ERROR_CODES.md)。 |
| 看不到相機圖片 | 用 `sensors` 的 `capture_camera_output`，RGB 搭配 `return_mode="image"` 並先前檢。參閱[相機輸出](docs/reference/CAMERA_RGB.md)。 |

MCP Server 透過 TCP 連到 Extension。`127.0.0.1:8000/mcp` 只供選用的 HTTP 用戶端連到 MCP Server。請勿公開轉送未經驗證的控制介面。詳見[安全政策](SECURITY.md)。

## 開發與維護

執行 `python -m scripts.check_mcp_quality --out test_outputs/quality.json` 可檢查工具定義、參數單位、操作選擇器、前檢與清單大小。加上 `--live --port 8766` 可透過 MCP 唯讀驗收錯誤回覆、修正後的查詢和場景狀態。詳見[品質檢查](docs/reference/AUTHORITY.md#工具品質檢查)。

工具失敗時，先看 `structuredContent.recovery`。例如 `PHYSICS_PARAMS_READ_FAILED` 可能是缺少 PhysicsScene、存在多個場景或 PhysX 尚無法回讀。請依[錯誤恢復指引](docs/reference/ERROR_CODES.md)確認原因，避免重複建立場景。

- [架構](ARCHITECTURE.md) · [文件索引](docs/README.md) · [版本與遷移](docs/concepts/PROTOCOL_VERSIONING_AND_MIGRATION.md) · [工具名稱對照](docs/reference/TOOL_PROFILES.md)
- [資料來源](docs/reference/AUTHORITY.md) · [安全測試場景](docs/development/LIVE_TEST_HARNESS.md) · [發布檢查](docs/development/RELEASE_GATE.md) · [貢獻指南](CONTRIBUTING.md)
- [MIT License](LICENSE) · [上游授權說明](LICENSE_README.md)
