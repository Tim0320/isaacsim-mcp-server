# Isaac Sim runtime supervision 與 crash recovery

**日常啟動**　已設定自動載入 Extension 時可直接開啟 Isaac Sim。只在需要程序監控與有限次重啟時使用本頁的 supervisor，請勿對同一個連接埠啟動第二份 Isaac Sim。`get_runtime_status` 在核心清單內，沒有 supervisor 狀態檔也能用於連線診斷。[安裝與啟動選項](../getting-started/INSTALLATION_WINDOWS.md)

這份文件定義 Isaac Sim 程序、MCP Server 與 Extension socket 的 ownership。目標是在保留既有 stdio／Streamable HTTP transport 的前提下，讓異常退出可以 bounded restart，並讓 Agent 在 TCP `8766` 不可用時取得可判斷的錯誤資訊。

## 主動重啟 Isaac Sim

`diagnostics` 群組的 `runtime_control` 使用 Kit 原生重啟功能，沿用啟動參數。一般啟動也可使用。操作會結束現有工作階段，並且不會自動開啟儲存的場景。要重新播放模擬請使用 `control_timeline`。

先確認目前檔案、時間軸已停止、沒有進行中的受管工作，以及使用者選擇儲存或放棄變更。使用新版 MCP Server 和 Extension。若剛更新，重新連線並用 `get_capabilities(detail="full")` 確認 Extension 命令清單有 `simulation.restart`。

| `save` 必填 | `save_path` | 結果與 `data.save_mode` |
|---|---|---|
| `true` | 省略或 `null`，目前為 `D:/test.usd` | 儲存目前的 USD 根圖層到 `D:/test.usd`，回傳 `in_place` |
| `true` | 省略或 `null`，目前沒有檔名 | 在 `~/Documents/IsaacSim-MCP/Restarts/` 產生唯一的 `.usda` 檔，回傳 `generated` |
| `true` | 指定新的本機絕對路徑 | 另存根圖層，回傳 `save_as`。接受 `.usd`、`.usda` 和 `.usdc`。明確指定目前檔案時會寫回原檔，其他已存在的目標則回傳 `TARGET_EXISTS` |
| `false` | 省略或 `null` | 放棄未儲存變更，回傳 `discard`。指定非空路徑會被拒絕 |

儲存時，若 Session Layer 有尚未儲存的內容，會另存到同一目錄，位置見 `data.session_path`。根圖層保留原有組合結構和資產路徑，移到其他目錄時須確認相對引用。其他圖層有未儲存的編輯時須先處理。存檔或重新讀取檔案失敗會中止重啟。

### 按需呼叫範例

先用 `discover_tools` 確認操作，再提交整份計畫。重啟須在最後一步。若希望掛載輸出規格，可先用 `load_tools` 選取工具和 `output_schemas`，避免在前檢後重新載入而清除計畫。

```json
{"name":"runtime_control","selectors":{"action":"restart"},"schema":"both"}
```

`preflight_plan` 的參數如下。

```json
{"steps":[{"name":"runtime_control","arguments":{"action":"restart","save":true,"save_path":null}}]}
```

確認 `data.valid=true`，刷新工具清單後對 `runtime_control` 送出完全相同的參數。

```json
{"action":"restart","save":true,"save_path":null}
```

`RESTART_REQUESTED` 表示 Kit 已接受請求。記錄 `data.previous_pid`、`data.saved` 與 `data.save_path`。重啟期間可能短暫離線。用 `get_capabilities(detail="summary")` 等待 `data.runtime.pid` 改變且 `data.runtime.stage_available=true`，再查詢場景並提交新計畫。若回覆中斷，先查程序與檔案，避免重送會再次重啟的指令。

### 2026-12-22 隔離驗收

Windows Isaac Sim 6.0.1 的獨立無視窗實例透過 MCP stdio 及 TCP 8789 驗收。寫回原檔、放棄變更、指定新路徑、未命名自動儲存四種模式都收到 `RESTART_REQUESTED`，隨後確認 PID 已改變且新場景可用。原檔儲存後可讀到新增物件，放棄變更後原檔雜湊相同。另存遇到已有檔案時確認原程序仍在且目標檔未變。回歸測試見 [test_runtime_control.py](../../tests/test_runtime_control.py)。

## 程序架構

```text
Codex / Claude / ChatGPT
        ↓ stdio 或 Streamable HTTP
Python MCP Server
        ↓ JSON over TCP 127.0.0.1:8766
Isaac Sim Extension
        ↓
Isaac Sim

run_isaac_sim_supervised.ps1
        ↓ owns / monitors
Isaac Sim process
        ↓ atomic state
runtime-state.json
        ↑ read-only
Python MCP Server / get_runtime_status

latest bounded Kit log tail
        ↑ redacted errors only
Python MCP Server / get_runtime_status
```

MCP Server 不擁有 Isaac Sim 程序。MCP client 可以同時存在多個 stdio／HTTP server process；只有一個 supervisor 可以擁有指定 port 的 Isaac Sim。Supervisor 啟動前會送出 `system.get_capabilities` health probe。健康 runtime 或已開啟但無回應的 port 都會阻止第二次 launch。

## 啟動

```powershell
# Terminal 1：啟動並監控 Isaac Sim 6.0.1
$env:ISAACSIM_ROOT = "C:\isaacsim"
.\scripts\run_isaac_sim_supervised.ps1

# Terminal 2：原本 stdio MCP 使用方式保持不變
.\.venv\Scripts\python.exe -m isaac_mcp.server
```

One-shot launcher 仍可使用：

```powershell
.\scripts\run_isaac_sim.ps1
```

One-shot 模式不建立 process ownership，也不保證 crash 後自動重啟。MCP Server 會在外部重新啟動 Isaac Sim 且 Extension 恢復後重新連線。

## Restart policy

| 條件 | 預設行為 |
|---|---|
| exit code `0` | 正常關閉，supervisor 結束，不重啟。 |
| 非零 exit code | 視為異常退出，進入 exponential backoff。 |
| restart budget | 300 秒內最多 3 次 restart。 |
| backoff | 從 2 秒開始倍增，單次最多 60 秒。 |
| 程序仍存活但 protocol health 失敗 | 回報 `unresponsive`，不 kill、不啟動第二份 runtime。 |
| 啟動前 port 已被占用 | 回報 external runtime 狀態並拒絕 launch。 |
| Ctrl+C 中斷 supervisor | 回報 `supervisor_interrupted`；不宣稱仍持有 runtime。 |

可調整 launcher 參數：

```powershell
.\scripts\run_isaac_sim_supervised.ps1 `
    -MaxRestarts 5 `
    -RestartWindowSeconds 600 `
    -BackoffSeconds 3 `
    -PhysicsGpu 0
```

`run_isaac_sim.ps1` 的 Isaac Sim 6.0.1 version gate、Extension arguments 與 explicit Physics GPU crash guard 全部保留。

## Shared runtime state

預設狀態檔：

```text
%LOCALAPPDATA%\IsaacSim-MCP\runtime-state.json
```

寫入採用 temporary file 加 atomic replace。檔案最大讀取限制為 64 KiB，只保存 bounded lifecycle evidence：

- `state`、`supervised`、`supervisor_pid`、`runtime_pid`
- `attempt`、`restart_count`、`max_restarts`、`next_restart_at`
- `last_crash.occurred_at`、`exit_code`、`launch_error`、`was_ready`
- protocol health 的 `responding`、`port_open`、`checked_at`、bounded `error`
- `availability_code` 與 `recommended_actions`

狀態檔不保存 environment、MCP request params、script source、API key 或任意 Kit log body。需要自訂位置時，supervisor 與 MCP Server 必須使用相同設定：

```powershell
$env:ISAAC_MCP_RUNTIME_STATE_FILE = "D:\runtime\isaacsim-mcp-state.json"
```

`get_runtime_status` 會另外尋找 `%USERPROFILE%\.nvidia-omniverse\logs\Kit` 下最新的 `kit_*.log`。只讀最後 1 MiB，最多回傳 24 筆已去重與 credential redaction 的 error/crash 記錄，不會把整份 Kit log 放進 MCP response。若 Kit log 位於自訂位置，可在啟動 MCP Server 前設定：

```powershell
$env:ISAAC_MCP_RUNTIME_LOG_FILE = "D:\logs\kit-current.log"
```

## MCP diagnostic contract

`get_runtime_status` 是 MCP-local read-only tool，不需要 Extension socket。它會合併 atomic supervisor state 與即時 `system.get_capabilities` protocol probe：

| `availability_code` | 意義 | Agent 行動 |
|---|---|---|
| `ISAAC_RUNTIME_READY` | Protocol health 成功。 | 先讀目前 Stage/runtime state，再繼續操作。 |
| `ISAAC_RUNTIME_RECOVERING` | Supervisor 正在 starting、backoff 或 restarting。 | Bounded wait，重查 `get_runtime_status`；只允許 read retry。 |
| `ISAAC_RUNTIME_CRASHED` | 異常退出且 restart budget 已用盡。 | 讀取 `last_crash`，修復原因後重新啟動 supervisor。 |
| `ISAAC_RUNTIME_UNAVAILABLE` | Runtime 未啟動，或程序／port 無法通過 protocol health。 | 依 `state` 決定啟動 supervisor或檢查既有無回應程序。 |

所有 Extension-backed tools 都保留相同 crash envelope。舊 tool 內部的 generic exception handler 不會再把這些資訊降級為 `COMMAND_FAILED`。

`data.runtime.diagnostics` 在 TCP `8766` 已關閉時仍可使用，會提供目前 session 的 `primary_signature`、`signatures`、每種 signature 的 `signature_evidence`、`log_path`、`log_modified_at` 與 bounded `diagnostic_lines`。Supervisor 在異常退出時也會把同一份 bounded evidence 保存到 `last_crash.diagnostics`；既有 state 缺少該欄位時，MCP 會檢查最近六份 Kit log，找回前一個 crash session。Kit crash reporter 有時會讓 launcher process 暫時保持存活，此時 process exit code 尚未產生，MCP 仍會依最新 crash signature 回 `ISAAC_RUNTIME_CRASHED`，避免只顯示「Not connected to Isaac」。

## Command delivery 與 no-replay

Supervisor 只恢復程序，不重送造成 crash 或 connection loss 的 command。

- 在 send 前無法連線：command 尚未送到 Extension。
- 在 send 後 connection loss：`data.runtime.command_delivery=unknown`。
- Read 可以在 runtime ready 後 bounded retry。
- Write 必須先做 operation-specific read-back。
- 只有 contract 明確允許時，才能使用原本相同的 `idempotency_key` 重送。
- 不可改用新的 idempotency key 猜測重送；可能造成重複建立、刪除或控制。

Stage 的未儲存狀態由 Isaac Sim process 持有。程序重啟不會自動還原 anonymous／未儲存 Stage；場景復原需要另外使用已儲存 USD 或明確 checkpoint policy。

## 驗證邊界

- Offline contracts：`tests/test_runtime_status.py`、`tests/test_runtime_supervisor.py`、`tests/test_connection.py`。
- Windows launcher integration：`tests/test_run_isaac_sim_supervised_windows.py`。
- Health readiness 使用 protocol response；port-open 只代表 socket 已被占用。
- 測試不會故意 crash 使用者的 Isaac Sim，也不會 kill alive-but-unresponsive Kit。
- 真實 native crash root cause仍需結合完整 run-scoped Kit log 與 native dump；MCP diagnostics 只提供 bounded、redacted 的修復線索。

錯誤分支與 Agent recovery matrix 見 [Error Codes and Agent Recovery](../reference/ERROR_CODES.md)，response 欄位見 [MCP response schema](../reference/RESPONSE_SCHEMA.md)。
