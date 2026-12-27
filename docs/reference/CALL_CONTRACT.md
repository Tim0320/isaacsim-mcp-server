# Isaac Sim MCP 呼叫契約

收到工具錯誤時先保留 `command_id`、原始 `code` 和 `readback`，再檢查可選的 [`recovery`](ERROR_CODES.md)。已派送的步驟要先查結果。若計畫已清空，只為尚未完成的步驟重新前檢。

## 選擇入口

輸出規格按需取得。一般呼叫直接讀取 [結構化回覆](RESPONSE_SCHEMA.md)。`schema` 只供具名探索使用，`output_schemas` 只供 `load_tools` 使用。兩者都不能傳給業務工具或放進計畫步驟的 `arguments`。

支援重新列舉的用戶端先用 [progressive](PROGRESSIVE_DISCLOSURE.md)。以 `discover_tools` 查詢 `name` 與 `selectors` 後，載入唯讀操作或把待執行的步驟放入 `preflight_plan.steps`。原始具名呼叫的 `arguments` 保留 `action`，不加入 `selectors`。固定清單用戶端選 `consolidated`。舊版名稱請查[工具對照](TOOL_PROFILES.md)。

呼叫時使用 MCP 的 `name` 和扁平的 `arguments`。下例是 `tools/call` 的 `params`。已選工具的介面只填 `arguments` 內的欄位。

```json
{"name":"physics_body_config","arguments":{"action":"get","prim_path":"/World/Probe"}}
```

| 需求 | 選擇方式 | 範例 |
|---|---|---|
| 同一資源的多種操作 | 用 `action` 區分意圖 | `physics_body_config` 的 `get` 和 `configure` |
| 單一操作 | 直接選工具，省去多餘的動作欄位 | `get_scene_info`、`set_variant_selection` |
| 既有的專用選擇欄位 | 只傳該工具宣告的欄位 | `set_joint_command.mode`、`capture_camera_output.output_type`、`create_ros2_publisher.publisher_type` |

只傳選定操作用得到的欄位。例如讀取剛體不帶 `mass_kg`，讀取單一 Prim 用 `prim_path`，列舉時才用 `root_path`。不要用空值或預設值補滿其他分支。共用的追蹤欄位是 `command_id`，需要防止重複套用時按工具支援情形使用 `idempotency_key`。同一鍵不可換參數重用。

## 安全修改

1. 先讀場景、時間軸與目標狀態。停止時間軸可能重設場景，應先確認允許停止。
2. `progressive` 下文的每個寫入或預覽範例都是一個計畫步驟。把它與後續已知的讀回步驟一起送給 `preflight_plan`，檢查 `data.valid`，再依序送出完全相同的具名呼叫。
3. 只有宣告支援預覽的操作才傳 `preview`，且必須是 JSON 布林。預覽遭拒就停止，不可自行刪除欄位再執行。套用必須符合授權範圍。
4. 套用後檢查 `status`、`code`、`readback`，必要時用對應讀取工具再次查證，同時比對應維持不變的設定。

### 只更改質量

假設已讀取到現有的運動學剛體，碰撞關閉，質量 1 kg，時間軸已停止。使用者已授權把它改為 2 kg 且完成必要前檢後才可執行下列步驟。

```json
{"name":"physics_body_config","arguments":{"action":"configure","prim_path":"/World/Probe","mass_kg":2.0}}
```

再呼叫上方的 `get`，確認 `mass_kg=2.0`、`body_type=kinematic`、`collider_enabled=false`。此工具沒有預覽。若只要試算，停在讀取並列出預期差異。新增 `preview=true` 會得到 `isError=true`、`INVALID_ARGUMENT` 及 `data.dispatched=false`。靜態物件需要明確指定剛體型別。切換既有質量和密度時必須明確指定剛體及碰撞設定。見 [Physics authoring](PHYSICS_AUTHORING.md)。

### 支援預覽的操作

下例假設目標的 variant set 和 selection 都存在。先確認預覽的變更範圍，獲准套用後以相同參數將 `preview` 改為 `false`。若使用按需模式，另為套用步驟提交新計畫。

```json
{"name":"set_variant_selection","arguments":{"prim_path":"/World/Probe","variant_set":"size","selection":"large","preview":true}}
```

`apply_stage_batch` 只允許最外層設定預覽。`edit_composition_arc` 的 `clear` 會清理整組項目，不能用資產路徑縮小範圍。取消 SDG 工作使用 `sdg_job_control(action="cancel")` 的預覽流程。詳見 [Stage composition](STAGE_COMPOSITION.md) 及 [Job diagnostics](../concepts/JOB_DIAGNOSTICS.md)。

## 精簡上下文

| 需要的資訊 | 取用時機 |
|---|---|
| 是否連線、目前 profile、版本與後端 | `get_capabilities(detail="summary")`。切換伺服器或重新連線後再確認 |
| 特性、限制與完整命令表 | 需要判斷支援程度時使用 `get_capabilities(detail="full")`。摘要省略的欄位不能解讀為不支援 |
| 參數、單位與條件 | 依當前工具 schema 和所選操作查詢。通用操作規則只保留在 server instructions |
| 影像與點雲 | 在支援的工具先選 `return_mode="metadata"` 或 `"artifact"`，需要查看 RGB 時才用 `"image"` |
| 回應 | 直接讀 `structuredContent.status`、`code`、`data` 和 `readback`。相容舊版時才解析 `structuredContent.result` 或第一段文字。原生影像另取 `ImageContent` |

`error`、`timeout`、`unsupported` 和未預期的取消會標示 `isError=true`。取消請求獲接受及 `partial` 必須另讀結果，不可據此宣告整項任務已完成。若已送出後逾時或斷線，交付狀態未知，先回讀目標或工作狀態，避免盲目重送。見 [Response schema](RESPONSE_SCHEMA.md)。

## 後續設計與驗收

- 新操作先檢查是否已有相同語意的入口。只有資源、參數與操作條件相近時才合併。舊名留在相容性設定，對話用設定只列主要名稱。避免新增接收任意 `command` 與 `params` 的萬用入口。
- 新的多動作工具應以同一份分支定義產生欄位說明、允許欄位和負例測試。若 client 支援延後載入工具，依任務只取相關工具的 schema。固定模式會列出該模式的完整清單。
- 目前輸出保留 `result: string`。若要改成可直接驗證的結構化物件，另以版本化契約、對照測試和 client 遷移處理，避免同一次升級破壞舊解析器。
- 用同批中文任務比較首次選對工具和動作的比例、錯誤派送數、任務完成率、重試數與相同 tokenizer 的上下文用量。分開量測工具清單、初始化及每次回應。位元組可重現傳輸資料量，無法單獨證明模型選擇品質。
