# MCP response schema

[按需載入](PROGRESSIVE_DISCLOSURE.md) 的管理工具也使用共用回應格式。`discover_tools`、`load_tools`、`preflight_plan` 的 `data.dispatched=false` 表示本次未派送到 Kit。計畫通過時仍要檢查 `data.valid`，並逐步執行具名工具。拒絕案例與復原行為見[錯誤碼](ERROR_CODES.md)。下文出現的舊工具名可由[模式對照](TOOL_PROFILES.md)換成主要名稱。

MCP 傳輸層以 `isError=true` 標示 error、timeout、unsupported 以及非預期的取消。已確認要求取消的 JOB_CANCELLED 和 MOTION_CANCELLED 保留 cancelled 狀態，外層為 false。partial 需要檢查 readback。伺服器收到未知狀態會回 INVALID_RESPONSE_STATUS。參閱[呼叫契約](CALL_CONTRACT.md)。

成功和工具層錯誤都可直接讀 `structuredContent`。下方範例列出共用的 schema 1.0 欄位，第一個文字區塊也包含這些欄位。結構化物件另外保留 `result` 給舊用戶端。

每個具名工具及本機控制工具都有一份輸出規格。預設的 `tools/list` 省略 `outputSchema`。用戶端可[按需取得規格](PROGRESSIVE_DISCLOSURE.md#按需取得輸出規格)，用它驗證完整的 `structuredContent`。若 SDK 依賴清單中的規格做自動驗證，請指定 `load_tools.output_schemas` 或在啟動 MCP 時設定 `ISAAC_MCP_OUTPUT_SCHEMA=inline`。

```json
{
  "schema_version": "1.0",
  "status": "success",
  "code": "OK",
  "message": "Command completed",
  "data": {},
  "warnings": [],
  "command_id": "7d8f4c32-1ea8-48b0-854d-8c9ed62ffed1",
  "timing": {
    "extension_ms": 1.234,
    "mcp_tool_ms": 2.345
  },
  "artifacts": [],
  "readback": null
}
```

連線中斷或逾時後，若 `data.runtime.command_delivery="unknown"`，先查目標或工作狀態。重新探測到 runtime 已恢復時，原命令仍可能回 `ISAAC_CONNECTION_LOST`。不得以新連線的健康狀態推斷先前的寫入結果。

## 讀取與相容性

用戶端只需選一個來源。下例也適用於連到舊伺服器時的回覆。若 MCP 連線本身失敗或缺少有效回覆，先查詢目標狀態再決定是否重送。

```python
import json


def read_envelope(reply):
    fields = reply.structuredContent or {}
    if "status" in fields:
        return fields
    if isinstance(fields.get("result"), str):
        return json.loads(fields["result"])
    return json.loads(reply.content[0].text)
```

相容欄位 `result` 等於第一段文字，字串內不再嵌入 `result`。此欄位已在 Schema 標為 deprecated。若舊 parser 只允許單一 `result` 欄位，請改為容許新增欄位。大量資料優先用 `metadata`、`artifact` 或 RGB 原生影像模式，避免把整份 `inline` JSON 重複送進模型。

輸出 Schema 固定驗證外層欄位，並為部分工具列出已知的結果欄位。例如剛體設定成功後可在 `readback.mass_kg` 看寫入回讀，查詢則讀 `data.mass_kg`。各動作、錯誤與舊版 Extension 的 payload 可以不同。使用前先檢查 `status` 和欄位是否存在。

## 欄位契約

| 欄位 | 型別 | 說明 |
|---|---|---|
| `schema_version` | string | 目前固定為 `1.0`。 |
| `status` | enum | `success`、`error`、`partial`、`unsupported`、`timeout`、`cancelled`。 |
| `code` | string | 穩定、可供程式判斷的結果碼，例如 `OK`、`STAGE_NOT_READY`。 |
| `message` | string | 給人閱讀的摘要，不應作為唯一的程式判斷依據。 |
| `data` | object/any | command 的主要結果。舊 handler 的非控制欄位會搬入此處。 |
| `warnings` | array | 不影響主要結果的警告。 |
| `command_id` | string | MCP Server 到 Isaac Sim extension 的 correlation ID。 |
| `timing` | object | extension 與 MCP tool 層量測到的毫秒時間。 |
| `artifacts` | array | 後續大型影像、點雲與檔案傳輸使用的 artifact metadata。 |
| `readback` | any/null | 寫入命令的驗證結果；尚未提供時為 `null`。 |
| `recovery` | object，可省略 | 需要處理異常時才回傳。檢查 `category`、`reason`、`action`、`retryable`、`requires_scene_change` 與可選的 `suggested_tool`。見[恢復指引](ERROR_CODES.md)。 |

全部 named tools 接受 optional keyword-only `command_id` 與 `idempotency_key`。extension 會在 `data.command` 回傳 command type、read/write、apply state、readback state 與 replay state。`readback_state=not_reported` 不能當成已驗證 postcondition。完整 replay 與 transaction 契約見 [`COMMAND_GOVERNANCE.md`](../concepts/COMMAND_GOVERNANCE.md)。

## Native content

`capture_image(return_mode="image")` 與 RGB `capture_camera_output(return_mode="image")` 回傳一個 `CallToolResult`：

- 第一個 content block 是上述 schema 1.0 JSON `TextContent`。
- 第二個 content block 是 `mimeType=image/png` 的 `ImageContent`。
- `structuredContent.data` 可直接讀取影像資訊。相容欄位 `structuredContent.result` 保留相同 JSON 文字。兩者都不含 PNG 的 base64 資料。
- PNG base64 只出現在 `ImageContent`，不會在文字 envelope 重複占用 context。

Server 會先驗證 base64、declared size 與 SHA-256。驗證失敗回 `MCP_IMAGE_CONTENT_INVALID`，不傳送可疑 image block。Client 是否渲染或交給 vision model屬於 client capability，必須分開驗證。

## 狀態語意

| `status` | 預設 `code` | 語意 |
|---|---|---|
| `success` | `OK` | 完整完成。 |
| `error` | `COMMAND_FAILED` | 命令未完成。router 會使用更精確的 code。 |
| `partial` | `PARTIAL_SUCCESS` | 部分套用，`data` 必須指出已套用與未支援項目。 |
| `unsupported` | `UNSUPPORTED` | runtime 或 adapter 不支援該操作或參數。 |
| `timeout` | `TIMEOUT` | 等候 runtime 或 transport 超時。 |
| `cancelled` | `CANCELLED` | 工作已取消。 |

`partial`、`unsupported`、`timeout`、`cancelled` 都是獨立狀態，禁止改寫成 `success`。

## Router codes

- `STAGE_NOT_READY`：Isaac Sim 已啟動 extension，但 USD stage 尚未可用，可用相同參數重試。
- `UNKNOWN_COMMAND`：extension registry 沒有該 command。
- `INTERNAL_ERROR`：handler 拋出未處理例外。
- `SOCKET_DISPATCH_ERROR`：socket dispatch 層無法完成 response。
- `INVALID_COMMAND_METADATA`：command ID 或 idempotency key 格式無效。
- `INVALID_COMMAND_PARAMS`：socket command 的 `params` 不是 object。
- `IDEMPOTENCY_KEY_CONFLICT`：相同 key 已用於不同 command type 或 canonical params。
- `ISAAC_RUNTIME_RECOVERING`：Supervisor 已偵測異常退出，正在 bounded backoff 或重啟。
- `ISAAC_RUNTIME_CRASHED`：Isaac Sim 異常退出且 bounded restart budget 已用盡。
- `ISAAC_RUNTIME_UNAVAILABLE`：Extension protocol health 不可用，且沒有進行中的 recovery。

Runtime transport errors 會在 `data.runtime` 附上 bounded supervisor evidence。`get_runtime_status` 不依賴 Extension socket，可在 `8766` 關閉時回傳 state、exit code、restart count、health、recovery actions，以及 `diagnostics`／`last_crash.diagnostics` 中已去重與 credential redaction 的 Kit log crash signature。Kit log 最多掃描尾端 1 MiB、最多回傳 24 筆診斷行，不會把完整 log 放進 response。若 connection loss 發生於送出 write 之後，`command_delivery=unknown` 表示不得自動 replay；runtime 恢復後必須先 read-back。

rolling upgrade 期間，MCP Server 仍可接收舊 extension 的 `{status, result}` response，並在回給 client 前轉成 schema 1.0。

package、extension、response、capability 與 backend matrix 的版本關係，以及從舊 42-tool client 升級到目前 source inventory 的 migration 步驟，見 [`PROTOCOL_VERSIONING_AND_MIGRATION.md`](../concepts/PROTOCOL_VERSIONING_AND_MIGRATION.md)。

Camera 與 LiDAR artifact 已使用此欄位。共用 TTL、容量、分塊下載、hash、刪除與 cleanup 契約見 [`ARTIFACT_TRANSPORT.md`](../concepts/ARTIFACT_TRANSPORT.md)；Camera 契約見 [`CAMERA_RGB.md`](CAMERA_RGB.md) 與 [`CAMERA_OUTPUTS.md`](CAMERA_OUTPUTS.md)；LiDAR `.npz`、typed fields 與 per-field hash 契約見 [`LIDAR_POINT_CLOUD.md`](LIDAR_POINT_CLOUD.md)。

## OmniGraph lifecycle response

Action Graph 的合併與相容入口使用相同 envelope。下列舊名稱的對應操作見 [OmniGraph](OMNIGRAPH_LIFECYCLE.md)，詳細資料依操作放在 `data` 或 `readback`。

- query：`list_action_graphs`、`get_action_graph` 與 `get_action_graph_status` 將 graph/node/edge、enabled、compute count、messages 或 evaluation state 放在 `data`。
- preview：新增 write tools 預設 `preview=true`，並在 `data.preview=true` 回傳已驗證的 exact target；未修改 graph。
- apply：connect/disconnect、enabled state、ScriptNode 與 delete 成功後，在 `readback` 回傳實際 connection/state/source hash/prim absence。
- rollback：apply 失敗且還原成功時使用 `status=error`、`code=GRAPH_TRANSACTION_ROLLED_BACK` 及 `readback.rolled_back=true`；還原本身失敗使用 `GRAPH_ROLLBACK_FAILED`。
- evaluation：`evaluate_action_graph` 回傳每個 node 的 `compute_count_before`／`compute_count_after` 和 messages；node error 使用 `GRAPH_EVALUATION_FAILED`，不得改寫成成功。

enabled state 是 runtime-only。相關 response 會明確回傳 `runtime_state_persistent=false`，client 不可據此推論 Stage save/reopen 後仍保持相同狀態。Script source 預設不回傳；只有 `get_action_graph(include_script_source=true)` 才回 inline source，file mode 仍以 path、存在狀態、mtime、bytes 與 SHA-256 描述。

OmniGraph stable errors 包含 `TIMELINE_NOT_STOPPED`、`TIMELINE_STATE_UNAVAILABLE`、`INVALID_GRAPH_PATH`、`GRAPH_NOT_FOUND`、`ATTRIBUTE_NOT_FOUND`、`NODE_NOT_FOUND`、`CONNECTION_ALREADY_EXISTS`、`CONNECTION_NOT_FOUND`、`INVALID_ENABLED_STATE`、`GRAPH_DISABLED`、`GRAPH_NOT_EXPLICITLY_EVALUABLE`、`GRAPH_EVALUATION_FAILED`、`SCRIPT_MODE_CONFLICT`、`SCRIPT_FILE_NOT_FOUND`、`SCRIPT_NODE_REQUIRED`、`GRAPH_TRANSACTION_ROLLED_BACK` 與 `GRAPH_ROLLBACK_FAILED`。完整操作契約見 [`OMNIGRAPH_LIFECYCLE.md`](OMNIGRAPH_LIFECYCLE.md)。

## 按需輸出欄位

按工具查到的 data 欄位依操作、預覽與成功狀態選填。錯誤時先讀 status、code、message 及可用的 recovery。readback 與 artifacts 位於回覆頂層。以下情形可用來判讀實際結果。

- get_simulation_state 提供 current_time 與可用的 physics_dt，單位均為秒。
- get_robot_info 的 joint_limits 保留有限數字和 null。非有限值在 MCP 邊界編碼為字串 "Infinity"、"-Infinity" 或 "NaN"，讀取每個關節的 units 後再進行數值比較。
- set_variant_selection 成功預覽時，可從 readback.available 查有效名稱。get_stage_composition 回傳目前的選擇。
- `capture_camera_output` 的 `image` 或 `camera_output` 包含幀資訊。原生 PNG 另以 ImageContent 區塊交付。
- 相機與 LiDAR 使用 `return_mode="artifact"` 時，省略 `output_path` 可取得受管檔案。確認 `artifacts[].managed` 後，將 `data.artifact_handle` 字串交給 `read_artifact`。自訂檔案的 `managed` 為 `false`，`data.artifact_handle` 為 `null`，請讀取 `data.output_path`。SDK 驗證失敗時先查檔案是否已寫入，避免重複擷取。
- `step_simulation` 的 `data.stepped` 只計入初始化後請求的物理步數。初始化可能已移動物體。以首筆觀測為基準，比較後續 `data.prim_states` 或 `data.joint_states`，並逐筆檢查 `error`。停止或切換場景後要重新取基準。
- 物理參數查詢或寫入回讀若含非有限數值，對應欄位會回傳 `null` 並附上 `warnings`。請保留未知狀態，勿將它解讀為零重力。
- `apply_stage_batch` 依序列出 `data.operations`。套用失敗時檢查 `readback.rolled_back`。`set_physics_params` 的還原結果在 `data.rollback_succeeded`，若失敗請重新讀取參數。
- transform_object、clone_object、create_physics_scene 和 control_timeline 成功時只以訊息確認。依需要再查 query_prim、get_physics_params 或 get_simulation_state。
