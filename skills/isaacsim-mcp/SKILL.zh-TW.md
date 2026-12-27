# isaacsim-mcp skills 中文審閱版

這是 [英文主技能](SKILL.md) 與四份操作指南的繁體中文版。只用 `$isaacsim-mcp` 作為技能識別，這份文件供人閱讀，無須另外註冊。

適用於透過 IsaacSim-MCP 查詢或操作 Isaac Sim 的場景、USD、物理、機器人、感測器與影像，以及處理工具探索、操作前檢和回覆診斷。Isaac Lab 訓練和單純查閱 API 文件另走各自的流程。NVIDIA 文件服務無法觀察目前場景。

## 一、決定下一個操作

1. 先看這條連線的 `tools/list`，再用 `get_capabilities(detail="summary")` 確認 `data.mcp_server.tool_profile`、執行環境、Extension 與物理後端。需要確認摘要未列出的能力或限制時才用 `detail="full"`。若連線檢查失敗，查 `get_runtime_status` 與 `data.runtime.availability_code`。本機狀態查詢成功，不保證 Isaac Sim 可用。
2. 使用 `progressive` 時，先利用已載入且符合操作的工具。若不確定參數，先做具名探索。用 `load_tools` 載入要讀取的操作。寫入、預覽和擷取等受管制操作先把已知步驟一次交給 `preflight_plan`，前檢本身不會執行步驟。執行計畫期間不要重新載入工具，清單變更時重新列舉。
3. 確認 Stage、目標 Prim、時間軸和授權範圍。只執行已核准的下一步，參數必須與前檢時完全相同。每次檢查 `isError`、`structuredContent.status`、`code`、`data`、`readback`，保留 `command_id`。部分完成或結果不明時，先停下來核對現況。純檢查任務維持場景與時間軸原狀。

使用者要求重啟應用程式時，先停止時間軸並處理受管工作。用 `diagnostics` 的 `runtime_control`，以 `action="restart"` 作為計畫最後一步。明確指定 `save`。`true` 搭配省略或 `null` 的 `save_path` 會儲存原檔，未命名場景則自動產生檔案。僅在確認放棄變更時使用 `false`。記錄回傳路徑，使用 `get_capabilities` 確認 PID 已改變且場景可用。不要自動重送。重啟不會自動開啟儲存的場景。

受編排的工作須遵守任務封包指定的版本與操作權限，回報實際觀察和待查事項。設定回讀、重開後是否保留、行為是否符合要求，應分別驗證。

## 二、連線與呼叫契約

對應 [Session and contracts](references/session.md)。以下每個 JSON 範例是一次 `tools/call` 的 `params`。若介面已選好工具，只填 `arguments` 裡的欄位。範例路徑須換成實際確認的目標。整段計畫沿用同一條 MCP 連線。

### 判斷模式

```json
{"name":"get_capabilities","arguments":{"detail":"summary"}}
```

- `progressive` 顯示核心查詢、管理工具、選定操作與計畫的下一步。工具尚未顯示時，先查探索結果，不能據此認定 Extension 缺少能力。
- `consolidated` 使用固定的主要名稱，`legacy` 使用舊版入口，`full` 同時提供兩者以便遷移。固定清單依實際公開的參數操作，仍需確認範圍、輸入與安全條件，省略不存在的管理工具。
- 找不到探索功能時，先確認目前模式、工具清單和用戶端是否支援更新。伺服器升級後如有需要，重新連線 MCP。重連會清除原本選取的工具與尚未執行的計畫。既有 Extension 可以接受新連線，無須單為刷新工具規格重啟 Kit 或啟動另一個服務。

### 只查本次需要的參數

不知道工具名時，用 `discover_tools` 搭配 `{"query":"重啟"}` 或其他中英文關鍵字搜尋。可用 `group` 限定群組，`limit` 預設 3 筆。每筆 `data.matches` 包含群組、正式名稱、選擇器與 `example` 呼叫範例。先確認授權與實際目標，替換範例值。若有 `prepare`，依其內容載入或前檢，核對回覆並刷新清單後再呼叫。多步操作須將改好的範例組成同一份計畫。搜尋本身不會載入或執行工具。

需要瀏覽時可用 `discover_tools({})` 列出群組。查詢群組可取得成員及可用選擇器。已知名稱時可直接查詢操作。

```json
{"name":"discover_tools","arguments":{"group":"physics"}}
```

```json
{"name":"discover_tools","arguments":{"name":"physics_body_config","selectors":{"action":"get"}}}
```

檢查必填欄位、列舉值、單位與說明。`selectors` 只用來縮小檢視範圍。正式呼叫時仍要將選定的 `action`、`mode` 或子類型放在 `arguments` 同一層。布林值使用 JSON 的 `true` 或 `false`。只傳該操作已宣告的欄位，不自行加上 `preview` 或多包一層 `params`。

`readOnlyHint`、`destructiveHint`、`idempotentHint`、`openWorldHint` 分別提示唯讀、破壞性、重複執行的副作用，以及可能接觸外部環境。混合入口的標註可能比單一操作保守。這些提示不能擴張權限，也不能取代伺服器要求的前檢。

### 需要驗證回覆才取得輸出規格

即使清單省略 `outputSchema`，工具仍會傳回結構化結果。可用 `resources/read` 讀取 `isaacsim://tools/physics_body_config/output-schema`，解析 `contents[0].text`。也可將名稱替換為該模式支援的其他工具。只支援工具呼叫的用戶端，可在 `progressive` 確認有 `schema` 欄位後使用以下方式。

```json
{"name":"discover_tools","arguments":{"name":"physics_body_config","schema":"output"}}
```

具名探索的 `schema` 可以選 `input`、`output` 或 `both`。同一工具共用輸出規格，不同操作則有各自的輸入欄位與標註。有效的具名探索與資源讀取不消耗計畫步驟。

下例選取剛體查詢並要求在清單附加輸出規格。一般呼叫可省略 `output_schemas`，其中指定的名稱必須在這次選取後可見。`load_tools` 會取代既有選取並清除待執行計畫，空物件會恢復核心與管理工具。即使只有規格改變，也要刷新清單。

```json
{"name":"load_tools","arguments":{"tools":[{"name":"physics_body_config","selectors":{"action":"get"}}],"output_schemas":["physics_body_config"]}}
```

```json
{"name":"physics_body_config","arguments":{"action":"get","prim_path":"/World/Cube"}}
```

需要所有工具附帶輸出規格的用戶端可設定 `ISAAC_MCP_OUTPUT_SCHEMA=inline`。預設為 `on_demand`。單次探索無須更改使用者設定。

### 操作計畫與錯誤恢復

- 提交前先完成不相關查詢。寫入、時間軸操作、預覽、感測器擷取、產物操作、啟動背景工作與腳本都先做前檢。有疑問時用實際參數前檢。預覽也要在授權範圍內，預覽成功不代表可以寫入。
- 用具體的 `{name, arguments}` 依序列出已知操作，包含中途需要的讀取。檢查成功狀態、`data.valid=true`、`data.dispatched=false` 和 `data.next`，再刷新清單。靜態前檢無法保證執行時支援或發生錯誤後會回復。
- 依序呼叫原工具，每一步只送一次，保持明確填入的預設值、數字表示、命令 ID 和防重播鍵。清單改變時重新列舉。若下一步須等待真實工作 ID 等回傳值，先完成目前這段，取得值後再規劃其餘步驟。
- `PLAN_INVALID` 的 `data.errors[].step` 從 1 起算。修正完整的被拒計畫。遇到 `PLAN_REQUIRED` 要先前檢。若錯序、過期、中斷或只完成一部分，記錄已成功步驟，核對現況後只重做未完成部分的計畫。不要假定出錯後仍保有舊許可。
- 檢查 `warnings`、`artifacts` 和 `recovery`。逾時前可能已寫入，即使有防重播鍵也不能直接重送。若用戶端沒有提供結構化欄位，再解析 `result` 或第一段文字內的 JSON。上下文只保留一份內容。

## 三、場景與物理

對應 [Scene and physics](references/scene-physics.md)。

### 區分資產搜尋和場景修改

只找候選資產時，從 `assets` 探索 `list_nvidia_assets`，視需要限制關鍵字、分類和筆數。記錄來源、版本、搜尋範圍與適用性疑問。`search_usd` 可能把最佳結果直接載入場景，純搜尋不要使用。發現候選資產不代表已獲准匯入、替換或移動。

操作前用 `get_scene_info` 辨識場景，必要時加上 `get_simulation_state`。從階層確認真實路徑。以下是核心工具未限定操作時的兩個獨立查詢。

```json
{"name":"query_prim","arguments":{"action":"list","root_path":"/World"}}
```

```json
{"name":"query_prim","arguments":{"action":"get","prim_path":"/World/Cube"}}
```

先載入 `stage` 群組內的 `get_stage_composition`，再限制搜尋根路徑。根據回覆檢查圖層身分、參照、Payload、向上軸與每單位公尺數。

```json
{"name":"get_stage_composition","arguments":{"root_path":"/World"}}
```

圖層堆疊本身無法證明目前編輯目標。若工作必須保護原檔或確認可寫圖層，而現有介面無法證明目標身分，暫停該項寫入。保留未存檔變更與受保護的來源圖層。純檢查不可擅自新建、開啟、覆存或清空場景。

核准 `load_usd` 後，先確認 `usd_url` 和 `prim_path`。匯入後確認實際路徑、子物件和參照解析。遇到名稱自動加尾碼或 Payload 未載入，先查明原因再決定是否重試。定位時檢查局部與世界座標、樞紐、父層變換與預期邊界。比例或朝向不明時，可比對支撐高度與兩個已知基準點。

### 每個物件定位後分別檢查

用 `physics_body_config` 搭配 `action="get"` 查指定幾何和沿途祖先。逐面核對必要接觸區。在目前 V6 介面，`collider_enabled=false` 可能代表該 Prim 沒有 CollisionAPI，也可能代表碰撞已關閉。子層仍可能有碰撞體。當前 Prim 顯示 `body_type="static"`，也不能排除祖先擁有剛體。分別確認 API、啟用與運動學狀態、剛體歸屬及過濾規則，無法確定的項目保留未知。

靜態支撐面可能需要碰撞但不需要動態剛體。保留關節系統、關節與驅動設定，避免在整個機構根節點套用單一預設。幾何、參照或變換改變後，重新驗證定位及必要接觸面。

### 範例 — 既有方塊設定 5 kg 剛體

僅在目標已核准改為動態方塊、開啟碰撞並設定 5 kg 時使用。先確認時間軸停止、物理後端支援、編輯目標正確、Prim 存在、原始剛體狀態及祖先沒有衝突剛體。兩個步驟的路徑要一致。以下 JSON 只提交靜態前檢。

```json
{
  "name": "preflight_plan",
  "arguments": {
    "steps": [
      {"name":"physics_body_config","arguments":{"action":"configure","prim_path":"/World/Cube","body_type":"dynamic","collider_enabled":true,"mass_kg":5.0}},
      {"name":"physics_body_config","arguments":{"action":"get","prim_path":"/World/Cube"}}
    ]
  }
}
```

確認前檢通過且有寫入權限後，依序呼叫兩個原工具。比對寫入回覆的 `readback.mass_kg` 與查詢回覆的 `data.mass_kg`，同時確認剛體類型與碰撞。`mass_kg` 與 `density_kg_m3` 擇一。未寫入的值若為 null，不能當作 0。這個 configure 操作不接受 `preview`。

恢復係數屬於物理材質，合法範圍是 [0, 1]。若需求是 2.0，先請使用者決定有效值，不能自行截為 1.0 或先做受影響的寫入。確認後用 `material_definition` 搭配 `action="create"`、`material_type="physics"`，再用 `material_binding` 搭配 `action="apply"`、`target_prim_path`、`material_path` 和 `material_purpose="physics"`。整段已知步驟一起前檢，分別回讀材質定義和綁定。綁定成功不證明反彈行為。

## 四、其他操作與驗證證據

對應 [Operations and evidence](references/operations.md)。

### 尋找工具群組

不知道工具名稱時再查下表。版本不同時以探索結果為準，優先載入個別工具。

| 需求 | 群組 ID |
|---|---|
| 場景、組合、幾何、匯入 | `core`、`stage`、`geometry`、`assets` |
| 物理、材質、燈光、時間軸 | `physics`、`materials`、`lighting`、`timeline` |
| 關節、運動規劃、人物 | `robot`、`motion`、`humans` |
| 相機、LiDAR、產物、合成資料 | `sensors`、`artifacts`、`sdg` |
| OmniGraph、系統整合、工作追蹤 | `graphs`、`ros2`、`jobs` |
| 日誌、受管制程式碼 | `diagnostics`、`scripts` |

### 機器人與運動

就緒檢查不啟動時間軸或機器人。使用 `get_robot_info`、`get_joint_state` 確認指定的關節系統。核對關節順序、軸向、限制、單位、控制器和時間軸是否符合核准軌跡。使用 `set_joint_command` 時選擇 `mode`，對已確認的關節提供實際值。關節名稱與索引不要混用。用觀測結果比對運動與限制，指令已接收或規劃完成無法證明機器人已移動或任務已完成。

### 相機與 LiDAR

確認感測器 Prim、視角、時間軸。即使只想觀察，progressive 的擷取操作仍須前檢，因為可能配置資源或預熱感測器。取不到畫面時不能自行播放模擬。使用核准的相機或獲准建立的測試相機。

```json
{
  "name": "preflight_plan",
  "arguments": {
    "steps": [
      {"name":"capture_camera_output","arguments":{"prim_path":"/World/Camera","output_type":"rgb","return_mode":"image"}}
    ]
  }
}
```

核准並完成擷取後，查看原生 `ImageContent` 與中繼資料。確認目標可見、視角足夠、影像來自指定感測器。動態驗收須比對不同模擬時間的影像與對應狀態或變換，重複的靜態影像不足以證明運動。LiDAR 要確認回傳模式和點資料有效性。讀取產物時依要求加入前檢。

### 工作、日誌與恢復

- 區分已送出與已完成。使用回傳的真實識別碼，依工作類型搭配 `job_control`、`motion_job` 或 `sdg_job_control` 的 `action="get"`。限制輪詢次數，核對最終狀態和實際目標。取消工作也須有相應權限。
- 查看 `get_isaac_logs` 時保留 `clear=false`，以命令 ID 串連證據。不揭露憑證、完整影像編碼或無關日誌。
- 優先使用具名工具。缺少功能或權限時，不以 `execute_script` 繞過限制。獲准執行程式碼前先檢查腳本政策和實際內容。

### 完成時回報

回報 Stage 或資產版本、實際 Prim、操作、命令 ID 和含單位的觀測值。分清當下回讀、獲准重開後的持久性，以及核准測試中的實際行為。列出仍缺的證據。只清理權限範圍內自己建立的測試資源，確認已移除。不要為了補強報告擅自重開使用者場景。

## 五、工作區檢查與驗收

對應 [Workspace checks and verification](references/verification.md)。依任務讀取相關段落。限定只用 MCP 的任務，須遵守允許的工具和任務封包。主機檢查、修改專案和模擬測試各自需要對應權限。

### 何時讀取專案原有的兩份技能

如果這份技能位於已確認的 IsaacSim-MCP 專案內，且路徑為 `skills/isaacsim-mcp/SKILL.md`，以下路徑以該專案根目錄為準。若是獨立安裝版，使用已核准的專案或封包路徑，不能直接從安裝位置向上推算專案位置。

| 任務 | 按需讀取的專案來源 |
|---|---|
| 專案開發、執行環境或 Extension 診斷 | `.agents/skills/omniverse-windows-workspace/SKILL.md`，再選擇與任務相關的能力指南。 |
| 需要執行、日誌、畫面或執行期回讀的功能驗收與缺陷修復 | 另讀 `.agents/skills/isaacsim-project-verifier/SKILL.md` 及其 `references/verification-contract.md`。 |

Agent 1 透過已核對的主機資料與任務封包取得 `skills.sim_operations`、`skills.sim_workspace` 和 `skills.sim_verifier`，只讀核准的資源。獨立安裝時，一般操作可直接遵循以下原則。若缺少專案要求的證據，標記缺口並繼續不受影響的工作。

### 確認執行條件

- 文件與離線規劃無須連接主機。修改專案前確認根目錄、遠端、分支、HEAD 與現有變更。保留既有工作，備份受影響的檔案並排除憑證。變更程式碼後執行聚焦測試與靜態檢查。
- 在獲授權的 Windows 主機操作即時場景前，依工作區技能的 `references/mcp-routing.md` 執行 `scripts/check-environment.ps1`。檢查執行環境、虛擬環境、Extension 監聽埠和目標實例。只獲准使用 MCP 的執行者使用封包內的主機證據及具名協定查詢。不另開第二個 Kit 來診斷已載入的 Extension。
- 分開看待 MCP 用戶端傳輸與 Extension 的 TCP 端點。連接埠可用不代表場景正確。核對實際能力與目標身分。PhysX 或 Newton 的支援程度以目前後端矩陣為準，保留已選定的 GPU。支援狀態不明時，只暫停依賴該能力的操作。

### 依結論核對證據

1. 確認預期改變、需保護的狀態、原值與通過條件。破壞性測試只限明確核准的隔離場景及專屬命名空間，空白或匿名場景也可能屬於使用者。
2. 依 `command_id` 和同一時間區間交叉核對 MCP 回覆、操作專用回讀、伺服器與 Kit 日誌。保留相應警告和錯誤，缺少日誌時明列缺口。不要把舊錯誤當作當次失敗。
3. 涉及可見變化時，同時確認原生相機畫面與場景狀態。保留使用者相機姿態、解析度與生命週期。只在核准範圍建立臨時相機。動態驗收至少核對兩個不同模擬時間的畫面和對應變換或感測器狀態。未取得可檢視的影像時，視覺驗收仍待完成。
4. 只移除已核准且屬於本次測試的資源。確認臨時 Prim 和渲染產物均已移除，並核對時間軸、還原設定和服務健康。回報觀測值、測試結果、證據、未決項目及是否驗證持久性和行為。

### 處理失敗

遇到逾時、斷線、崩潰或派送狀態不明，停止寫入，先確認實際狀態。重試上限不能當作重送許可。專案缺陷修復需記錄位置、階段、錯誤特徵、修正、次數與證據。同一位置、同一階段的同一錯誤連續修正三次仍失敗，就停止修改該項，保留三次證據並回報阻礙。進入後續階段的新錯誤另計，其他獨立檢查繼續。
