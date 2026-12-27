# 按需載入與整份計畫前檢

## 從關鍵字取得呼叫範例

不確定名稱時，直接用 `query` 搜尋中文或英文關鍵字，例如 `重啟`、`restart`、`相機深度圖`、`設定剛體質量`。搜尋在 MCP Server 本機進行，依正式名稱、舊名、操作、參數、群組和中英文詞彙比對。它不連線到 Isaac Sim，不使用外部模型，也不改變工具清單或已通過的計畫。

```json
{"name":"discover_tools","arguments":{"query":"重啟"}}
```

以下是這次回覆的 `data.matches[0]`。每筆結果的 `group` 指出分類，`name` 和 `selectors` 可供精確查詢。直接使用 MCP 時，`prepare` 和 `example` 各是一份 `tools/call` 的 `params`。

```json
{
  "group": "diagnostics",
  "name": "runtime_control",
  "selectors": {"action": "restart"},
  "prepare": {
    "name": "preflight_plan",
    "arguments": {
      "steps": [
        {"name": "runtime_control", "arguments": {"action": "restart", "save": true, "save_path": null}}
      ]
    }
  },
  "example": {
    "name": "runtime_control",
    "arguments": {"action": "restart", "save": true, "save_path": null}
  }
}
```

1. 選一筆結果，確認權限、目標、實際參數和前置條件。範例值只示範格式，`/World/Example`、`<job_id>` 和示意數值須換成實際資料。即使範例包含 `scratch_stage=true`，也要先核實該場景確實可供測試。若有 `choices`，可改選操作後依 `name` 與 `selectors` 查該分支。
2. 若 `prepare` 是 `load_tools`，先載入讀取操作。若是 `preflight_plan`，先將修改後的 `example` 放入 `steps`，多步作業應提交整份計畫。確認 `data.valid=true`。這兩種準備指令都會取代舊計畫，請勿在計畫中途另送。常駐查詢省略 `prepare`。
3. 清單變更後刷新 `tools/list`，再送出核對過的 `example`。受管操作的參數要與前檢完全一致。若有 `preview=true`，執行的只有預覽，正式寫入前須再前檢。

重啟須先停止時間軸並確認儲存決定。上例會寫回原檔，未命名場景會產生新檔。指定新路徑可另存，明確同意放棄變更才用 `save=false`。詳見[主動重啟](../concepts/RUNTIME_SUPERVISION.md#主動重啟-isaac-sim)。

### 搜尋範圍

| `discover_tools` 的參數 | 用途 |
|---|---|
| `{"query":"runtime"}` | 同時找到常駐狀態查詢與按需重啟 |
| `{"query":"runtime","group":"diagnostics","limit":1}` | 限定群組並只取首筆 |
| `{"query":"open_gripper"}` | 由舊名取得 `control_gripper` 的 `open` 操作 |
| `{"query":"讀取剛體"}` | 取得 `load_tools` 與 `physics_body_config` 的 `get` 範例 |

`query` 最長 128 字元，僅可另搭配 `group` 和 `limit`。預設取 3 筆，可選 1 至 10 筆。`data.total` 是截斷前的符合工具數。沒有符合項時 `matches` 是空陣列，可換關鍵字或移除範圍限制。關鍵字搜尋不會從句子擷取路徑、數值或授權。若已知正式名稱，可跳過搜尋直接查詢規格。

## 依操作判讀工具

不帶參數的 `discover_tools` 列出群組，指定 `group` 取得名稱與可用選擇器。指定 `name` 預設取得該工具的說明、輸入 Schema 和行為標註。可再指定 `selectors` 取得單一操作的欄位。正式呼叫仍須傳入該選擇器。

```json
{"name":"physics_body_config","selectors":{"action":"get"}}
```

| 標註 | 使用方式 |
|---|---|
| `readOnlyHint` | 此檢視允許的所有呼叫都可唯讀執行時為 true。剛體 `get` 為 true，`configure` 與未選操作的混合入口為 false。 |
| `destructiveHint` | 可能覆寫、移除或重設既有狀態。包含會取代工作階段計畫的本機控制。 |
| `idempotentHint` | 相同輸入重複執行的副作用提示。不能據此假定逾時的命令未執行，也不保證支援 `idempotency_key`。 |
| `openWorldHint` | 可能涉及外部資產、檔案、ROS 2、腳本或圖形節點等開放環境。 |

標註供用戶端選擇工具。前檢、授權和 runtime 限制各自生效。例如 `get_isaac_logs` 能清空緩衝區，所以整支工具採保守標註。只有 `clear=true` 要前檢。相機可觸發預熱和建立渲染資源，擷取需要前檢。只載入當前需要的工具，回覆優先讀結構化欄位，避免把完整探索結果及相容用文字反覆加入對話。

詳見[逐工具與操作標註表](DISCLOSURE_INVENTORY.md)和[結構化回覆](RESPONSE_SCHEMA.md)。

若收到 `PLAN_INVALID`，依 `data.errors[].step` 修正整份未執行的計畫。若收到 `PLAN_MISMATCH` 或 `PLAN_EXPIRED`，先確認已完成步驟，再前檢剩餘操作。用戶端可讀取 [`recovery`](ERROR_CODES.md) 取得下一步提示。

## 按需取得輸出規格

`ISAAC_MCP_OUTPUT_SCHEMA=on_demand` 是四種工具模式的預設值。一般呼叫直接讀取 `structuredContent`，無須先取得 Schema。下列操作只影響用戶端取得的規格，均不派送至 Isaac Sim。

| 需求 | 做法 |
|---|---|
| 只取一份 JSON Schema | 用 MCP `resources/read` 讀取 `isaacsim://tools/{name}/output-schema`，將 `{name}` 換成該模式的工具名。用戶端可快取至本次連線結束。 |
| 只支援工具呼叫 | 在 `progressive` 使用 `discover_tools`，以 `schema` 選擇 `input`、`output` 或 `both`。此欄位必須搭配 `name`。 |
| 由 SDK 自動驗證部分工具 | 在 `progressive` 用 `load_tools.output_schemas` 指定哪些工具要在 `tools/list` 附帶輸出規格。 |
| 需要每項工具都附規格 | 設定 `ISAAC_MCP_OUTPUT_SCHEMA=inline` 後重連 MCP。具名探索也會預設回傳 `both`。 |

以下為 `resources/read` 的 `params` 範例。解析 `contents[0].text` 即可取得該工具的 JSON Schema。

```json
{"uri":"isaacsim://tools/physics_body_config/output-schema"}
```

以下兩例為 `tools/call` 的 `params`。第一例只查詢輸出規格，讀取 `structuredContent.data.outputSchema`。第二例載入剛體查詢，並讓清單只為這個工具附上輸出規格。

```json
{"name":"discover_tools","arguments":{"name":"physics_body_config","schema":"output"}}
```

```json
{"name":"load_tools","arguments":{"tools":[{"name":"physics_body_config","selectors":{"action":"get"}}],"output_schemas":["physics_body_config"]}}
```

輸出規格按工具共用，`selectors` 決定輸入欄位與行為標註。讀取規格不會載入工具、取得寫入權或消耗計畫步驟。`output_schemas` 只接受本次選取後可見的名稱，包含核心與本機控制工具。每次 `load_tools` 都會取代選取並清除計畫，省略 `output_schemas` 即取消上次指定的規格。即使只改變規格，收到 `notifications/tools/list_changed` 也要刷新清單。計畫執行中請使用資源讀取或具名探索。

## 靜態參數限制

- `spawn_human` 選擇 `behavior="patrol"` 時，`patrol_points` 至少包含一組 XYZ 座標，例如 `[[0,0,0],[2,0,0]]`。導航網格與人物資產仍須在執行時確認。
- `set_human_action` 的 `target` 與 `look_at` 各需一個座標或目標 Prim。只有 `look_at` 使用 `duration_seconds`。`idle` 可省略面向目標。要持續調整速度、導航或避障，使用 `set_human_behavior`。
- `edit_action_graph` 需要停止時間軸。至少提供一筆包含 `attr` 和 `value` 的編輯，或一組來源與目的字串組成的 `connections`。另一個清單可以留空。值為 `false` 或 `0` 仍算有提供值。
- 如果同一份計畫已暫停或停止時間軸，設定非零底盤速度前需要先播放。前檢不會自動插入播放指令。

MCP 與 Isaac Sim Extension 共用 [參數限制表](../../isaac.sim.mcp_extension/config/tool_limits.json)。啟動時載入，更新後請重新連線到新版 MCP，Extension 亦須使用同一份版本。參數限制依工具與操作套用。例如 `list_jobs.count` 允許 1–64，`spawn_human.count` 允許 1–25，這兩個範圍都不適用於日誌查詢。

ROS 2 發布器的 `domain_id` 可省略或填入 0–232 的整數。`qos_profile` 可省略或選擇 `default`、`sensor_data`、`system_default`、`services`。檢查整份計畫時，即使只有最後一步違反限制，`preflight_plan` 也會回傳 `PLAN_INVALID`、錯誤步驟和 `dispatched=false`。修正後請重新提交完整計畫。

靜態前檢不連線到 Kit。成功只表示已通過已知的輸入與步驟檢查。ROS 2 擴充狀態、Prim 是否存在、目前時間軸與資產可用性仍由執行端檢查。

## 啟用方式

將啟動 MCP Server 的用戶端環境變數 `ISAAC_MCP_TOOL_PROFILE` 設成 `progressive`，重啟該 MCP Server，再做一次 `tools/list`。Isaac Sim Extension 仍使用同一份命令表。無須變更場景、重新安裝 Extension 或改用 supervisor。要回復原來的工具清單，改回原 profile 並重連。

```json
{
  "command": "F:\\IsaacSim-MCP\\.venv\\Scripts\\python.exe",
  "args": ["-m", "isaac_mcp.server"],
  "env": {
    "ISAAC_MCP_TRANSPORT": "stdio",
    "ISAAC_MCP_HOST": "127.0.0.1",
    "ISAAC_MCP_PORT": "8766",
    "ISAAC_MCP_TOOL_PROFILE": "progressive"
  }
}
```

上例假設用戶端可從專案根目錄啟動或已安裝本套件。路徑依實際安裝位置修改。現有 `legacy`、`consolidated` 和 `full` 保持固定清單，仍採原本的單次輸入驗證。請勿同時向同一模型公開 `progressive` 和 `full`，以免重複提供同一操作。

這項實作採用 [MCP 工具清單與變更通知](https://modelcontextprotocol.io/specification/2025-11-25/server/tools)，功能分組參考 [Progressive Disclosure WG PR #19](https://github.com/modelcontextprotocol/progressive-disclosure-wg/pull/19#discussion_bucket)。三個管理工具屬於本專案。此版本沒有實作該提案的 `groups/list` 或 `groups/get` 方法。

| 使用端 | 行為 |
|---|---|
| 支援動態清單的 stdio 或有狀態 Streamable HTTP | 保持同一個 MCP session，收到 `notifications/tools/list_changed` 後重新取得 `tools/list`，以新清單取代舊清單 |
| 可自行呼叫 `tools/list` 的 client | 載入、前檢及每次執行後主動重新列舉。相同工具名的欄位可能已改變 |
| 只在初始化時記住工具的 host | 使用 `consolidated` 可保留固定工具。必須先讓 host 支援更新清單才能完整使用本模式 |

## Codex 的動態清單設定

在 Windows 的 Codex 預設設定檔 `%USERPROFILE%\.codex\config.toml` 中，分別更新下列兩個既有區段的鍵。若指定了 `CODEX_HOME`，請使用該目錄下的設定檔。伺服器名稱請依實際註冊名稱調整。保留其餘環境變數、啟動命令和工具權限，避免重複宣告 TOML 表格。

```toml
[mcp_servers."isaac-sim-live".env]
ISAAC_MCP_TOOL_PROFILE = "progressive"

[features]
mcp_tool_list_changed = true
```

專案的 `.env.example` 只提供範例。直接執行 `python -m isaac_mcp.server` 時，MCP Server 從啟動程序取得環境變數，不會載入這份範例。

本機實測 `codex-cli 0.179.0-alpha.5.1` 的 `mcp_tool_list_changed` 預設關閉，標示為開發中。這是 Codex 全域開關，其他 MCP 也會受影響。用 `codex features list` 確認版本支援和開關狀態。在此版本，關閉時伺服器成功載入工具後，Codex 仍傳送初始清單。開啟時同一輪可新增工具、替換同名工具的參數並移除用完的工具。使用 [Codex App Server](https://developers.openai.com/codex/app-server/) 的測試以本機固定回覆驅動模型請求，驗證清單和呼叫流程，沒有評估模型的工具選擇品質。另在正式 Codex 對話中確認同名材質操作可動態縮減參數，並完成場景組成、Prim 清單和時間軸的三步唯讀計畫。

改完後重新啟動 Codex 讓功能開關與 MCP 連線一併更新，Isaac Sim 可保持開啟。驗收時請在同一個新連線依序檢查：

1. `get_capabilities(detail="summary")` 回傳 `tool_profile="progressive"`、`public_tool_count=8`，並能找到三個管理工具。
2. 執行 `load_tools({"tools":[{"name":"material_definition","selectors":{"action":"create","material_type":"physics"}}]})`。清單應有 9 個工具，材質操作包含 `restitution`。
3. 改用 `load_tools({"tools":[{"name":"material_definition","selectors":{"action":"get"}}]})`。清單仍有 9 個工具，該操作應顯示 `material_path`，並移除 `restitution`。
4. 執行 `load_tools({})` 後回到 8 個工具。以上檢查不會建立材質。若用戶端無法更新，請還原原本的 profile 和功能開關，重新啟動 Codex。

## 從群組到欄位

起始清單包含核心的連線、狀態、場景、時間軸和 Prim 查詢，以及三個本機管理工具。伺服器內保留所有主要入口的定義，按需揭露的是送到用戶端的清單與參數。分類依據與可重建的逐項清單見 [工具分組與欄位表](DISCLOSURE_INVENTORY.md)。

以下 JSON 都是單次 `tools/call` 的 `params`。如已在 UI 選擇工具，只填入 `arguments`。

```json
{"name":"discover_tools","arguments":{}}
```

```json
{"name":"discover_tools","arguments":{"group":"materials"}}
```

```json
{"name":"discover_tools","arguments":{"name":"material_definition","selectors":{"action":"create","material_type":"physics"}}}
```

第一個請求只列出分組。第二個列出成員和選擇欄位。第三個回傳物理材質的輸入 schema，排除顏色、粗糙度和金屬度。`discover_tools` 不改變現有選擇。若要讀取現有物件，載入該操作後使用具名工具。

```json
{"name":"load_tools","arguments":{"tools":[{"name":"physics_body_config","selectors":{"action":"get"}},{"name":"material_binding","selectors":{"action":"get"}}]}}
```

```json
{"name":"physics_body_config","arguments":{"action":"get","prim_path":"/World/Cube"}}
```

也可用 `{"groups":["physics","materials"]}` 載入整組。同一個請求若另外指定個別工具的 selectors，該工具以縮小後的 schema 為準。每次 `load_tools` 取代先前選項並取消待執行計畫。空物件會回到初始清單。指定 selectors 後，實際調用仍要依 schema 傳入必填的 `action` 等欄位。

`get_capabilities()` 在此模式預設回摘要，`detail="full"` 才取回完整限制。用 `data.mcp_server.public_tool_count` 查當前公開數量，`catalog_tool_count` 查可選的主要工具數量。這兩個值與 Extension 命令數意義不同。

## 方塊的寫入計畫

先確認使用者授權、目前場景、時間軸、後端能力和建立路徑。已有方塊時先讀取原本剛體和綁定，省略建立步驟。以下假設目標為新物件、時間軸已停止，且使用者已同意示範的反彈係數 0.8。反彈 2.0 必須拒絕，不能自動改值。

```json
{
  "name": "preflight_plan",
  "arguments": {
    "steps": [
      {"name":"create_object","arguments":{"object_type":"Cube","prim_path":"/World/Cube","size":0.5,"physics_enabled":false}},
      {"name":"physics_body_config","arguments":{"action":"configure","prim_path":"/World/Cube","body_type":"dynamic","collider_enabled":true,"mass_kg":5.0}},
      {"name":"material_definition","arguments":{"action":"create","material_type":"physics","prim_path":"/World/CubeBounce","static_friction":0.6,"dynamic_friction":0.4,"restitution":0.8}},
      {"name":"material_binding","arguments":{"action":"apply","target_prim_path":"/World/Cube","material_path":"/World/CubeBounce","material_purpose":"physics"}},
      {"name":"physics_body_config","arguments":{"action":"get","prim_path":"/World/Cube"}},
      {"name":"material_definition","arguments":{"action":"get","material_path":"/World/CubeBounce"}},
      {"name":"material_binding","arguments":{"action":"get","target_prim_path":"/World/Cube","material_purpose":"physics"}}
    ]
  }
}
```

1. `preflight_plan` 只做靜態檢查。若第 3 步的反彈值改為 2.0，整份計畫回 `PLAN_INVALID`、`isError=true`、`data.dispatched=false`，錯誤位置從 1 開始計數。沒有任何步驟會執行。
2. 通過時，結果含 `valid=true`、`scope=static`、`runtime_checked=false`、`atomic=false` 及下一個工具名稱。下一個具名工具會自動出現在清單中，不必再呼叫 `load_tools`。可在前檢前用空的 `load_tools` 讓清單保持最小。
3. 逐次以每個 step 的原始 `name` 和 `arguments` 呼叫具名工具。每次都要確認狀態、回讀與授權。讀取步驟也需遵循順序。成功後系統只額外揭露下一步，最後回到先前選項。
4. 首次呼叫不能省略計畫內的明確預設值，數字表示、命令 ID 和防重播鍵需保持一致。JSON 物件鍵順序可以不同。實作保留步驟摘要及選擇欄位，沒有替代原工具的通用執行入口。
5. 需要動態結果作為下一個參數時，先完成該段並回讀，例如取得工作 ID，然後用具體值建立下一份計畫。沒有字串插值或任意程式碼替換。

## 範圍與失敗處理

- 每份計畫限同一連線的 1 至 100 步。本機管理請求上限 1 MiB，前檢有效期為 15 分鐘。新計畫會取代舊計畫，前檢未通過時舊計畫亦失效。待執行步驟需完全匹配。重連、錯序、參數改動、失敗、部分完成或逾時後，先查現況再重做剩餘計畫。
- 本機檢查覆蓋已知 schema、操作分支、材料與剛體限制、部分跨步驟相依關係、批次子項與支援的工作命令。僅有列為唯讀的操作可以省略計畫。相機擷取、可能清理過期資料的 artifact 查詢、腳本和含 preview 的寫入分支都要前檢。
- 靜態驗證不能保證既有物件、檔案、工作、外部服務和權限在執行時可用，也不會執行腳本來推斷副作用。跨工具沒有共同快照。後端若拒絕某一步，後續步驟失效，已成功的變更仍可能留在場景。對照 `readback` 和錯誤後再決定如何處理。不要自動重送寫入。
- 分組只控制工具可見範圍。使用者授權、宿主權限及 Extension 規則仍須獨立執行。已知無法正確套用的 `create_object.color`、`search_usd.position` 和 `search_usd.scale` 在本模式不公開。
- `TOOL_NOT_LOADED` 表示需要載入或前檢，`PLAN_REQUIRED` 表示需提交整份計畫，`PLAN_MISMATCH` 與 `PLAN_EXPIRED` 需重新確認狀態。不能將沒有 preview 的操作當成可預覽，也不能把前檢通過解讀為預覽結果。

## 操作規格與整體前檢

先以 discover_tools 取得指定 selectors 的輸入規格，再用 load_tools 載入所需工具。規格會依所選操作列出互斥欄位、必要變更、成對限制及背景工作參數。透過 discover_tools 查詢輸出時可保留現有計畫。重新 load_tools 會清除計畫。

- 建立幾何時選 size 公尺或 scale 倍率。質量與密度擇一，切換時明傳 body_type 及 collider_enabled。持續使用 effort 須每次更新重新給命令。
- start_job 選定 command_type 後才顯示對應的 params。資產工作須提供來源。命令識別欄位留在外層，背景工作不接受原生圖片。
- 完整前檢會比較步驟、數值及陣列長度。檢查 data.valid 後，依序送出相同參數。前檢通過無法保證場景資源、感測器或外部服務就緒。

逐項差異與驗收結果見[修復前後對照](TDQS_REPAIR_COMPARISON.md)。

## 驗證

```powershell
.\.venv\Scripts\python.exe scripts\generate_disclosure_inventory.py --check
.\.venv\Scripts\python.exe scripts\verify_disclosure_mcp.py --port 8766 --out test_outputs\disclosure-live.json
```

第二個指令會啟動獨立 stdio MCP Server，讀取真實能力、場景及時間軸，逐組查詢欄位和驗證錯誤計畫。驗證程序不派送場景寫入。
