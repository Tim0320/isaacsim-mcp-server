# Windows / Isaac Sim 6.0.1 安裝與啟動

這份流程適用於全新 checkout，預設不需要任何 API key。`search_usd` 與 `generate_3d` 是選用外部服務；其餘本機場景、Robot、Sensor、Physics、Action Graph、Replicator 與 Human 功能不依賴外部金鑰。

## 需求

- Windows 10/11、Git、PowerShell 5.1 或 7。
- NVIDIA Isaac Sim `6.0.1`，預設安裝於 `C:\isaacsim`。
- Python `3.10+`。建議使用 `uv`，也可用 Python 內建 `venv`。
- NVIDIA driver 與 GPU 必須符合 Isaac Sim 6.0.1 需求。

先確認 runtime：

```powershell
Get-Content C:\isaacsim\VERSION
Test-Path C:\isaacsim\python.bat
```

`VERSION` 必須以 `6.0.1` 開頭。其他 Isaac Sim 版本不能拿來替代 6.0.1 live 驗收。

## 1. 全新 checkout

```powershell
git clone https://github.com/Tim0320/isaacsim-mcp-server.git F:\IsaacSim-MCP
Set-Location F:\IsaacSim-MCP
git remote get-url origin
git status --short
```

預期 remote 為 `https://github.com/Tim0320/isaacsim-mcp-server.git`，新 checkout 的 status 為空。

## 2. 建立 secret-free Python 環境

使用 `uv`：

```powershell
uv sync --frozen --dev
```

或使用標準 Python：

```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e . pytest ruff==0.16.1
```

本機 `.env` 僅供選用外部服務使用，請勿提交。基本安裝不需要 `NVIDIA_API_KEY`、`NGC_API_KEY`、`ARK_API_KEY` 或其他 credential。

## 3. 開啟 Isaac Sim 與 Extension

**只需要選一種啟動方式。** 請先確認沒有其他 Isaac Sim 程序占用相同的 Extension 連接埠。

| 方式 | 適用情況 | 如何啟動 |
|---|---|---|
| Isaac Sim 自動載入 | 日常使用，已設定 Extension | 直接開啟 Isaac Sim |
| 專案啟動器 | 希望明確指定 checkout、Kit 參數或 Physics GPU | `.\scripts\run_isaac_sim.ps1` |
| 受監控啟動器 | 需要失敗診斷與有限次重啟 | `.\scripts\run_isaac_sim_supervised.ps1` |

### 設定一次，之後直接開啟 Isaac Sim

1. 在 Isaac Sim 的 Extensions 管理器開啟設定。將包含 `isaac.sim.mcp_extension` 的**父目錄**加入搜尋路徑，例如 `F:\IsaacSim-MCP`。如有多份 checkout，確認實際載入的路徑。可參考 [NVIDIA Kit Extension 搜尋路徑](https://docs.omniverse.nvidia.com/kit/docs/kit-manual/latest/guide/extensions_advanced.html)。
2. 搜尋 `Isaac Sim MCP Server` 或 `isaac.sim.mcp_extension`，啟用 Extension 並勾選 `Autoload`。若管理器未提供自動載入選項，使用專案啟動器。
3. 依下一節查詢連線。下次從原本捷徑啟動 Isaac Sim 後再確認一次，確保該 Kit 應用保留了設定。

直接開啟 Isaac Sim 不會執行專案啟動器的 GPU 選擇流程。多 GPU 環境請確認 Physics GPU 設定，避免無條件使用 `/physics/cudaDevice=-1`。需要指定裝置時，以實際的顯示 GPU 編號傳入啟動器的 `-PhysicsGpu`。若安裝位置不同，先設定 `$env:ISAACSIM_ROOT`。

需要受監控啟動器時，請在尚未啟動 Isaac Sim 時使用。它會監控程序退出並將狀態記錄在 `%LOCALAPPDATA%\IsaacSim-MCP\runtime-state.json`。預設 300 秒內最多重啟 3 次，正常退出不重啟。詳見[復原與避免重送寫入](../concepts/RUNTIME_SUPERVISION.md)。

## 4. 確認 Extension 正在監聽

```powershell
Get-NetTCPConnection -LocalAddress 127.0.0.1 -LocalPort 8766 -State Listen
```

確認 `127.0.0.1:8766` 後，仍要透過下一節的 MCP 查詢確認版本與場景。`9904` 若有啟用，屬於文件服務（documentation route），與即時場景控制分開。

## 5. 設定 MCP 用戶端

### Codex

參考 [README 的完整 TOML](../../README.md) 與 [Codex MCP 設定](https://developers.openai.com/codex/mcp/)。在 `%USERPROFILE%\.codex\config.toml` 的 `[mcp_servers."isaac-sim-live".env]` 設定 `ISAAC_MCP_TOOL_PROFILE = "progressive"`。本機測試版本另需在 `[features]` 啟用 `mcp_tool_list_changed = true`，這會影響所有 MCP。重啟 Codex 後核對設定。

```powershell
codex features list | Select-String 'mcp_tool_list_changed'
(codex mcp get isaac-sim-live --json | ConvertFrom-Json).transport.env.ISAAC_MCP_TOOL_PROFILE
```

### JSON 設定的 stdio 用戶端

下例適用於可刷新工具清單的用戶端。只在初始化時讀取一次工具的用戶端，請將 profile 換成 `consolidated`。兩種模式都由用戶端啟動 Python MCP Server。

```json
{
  "mcpServers": {
    "isaac-sim-live": {
      "command": "F:\\IsaacSim-MCP\\.venv\\Scripts\\python.exe",
      "args": ["-m", "isaac_mcp.server"],
      "env": {
        "ISAAC_MCP_TRANSPORT": "stdio",
        "ISAAC_MCP_HOST": "127.0.0.1",
        "ISAAC_MCP_PORT": "8766",
        "ISAAC_MCP_TOOL_PROFILE": "progressive"
      }
    }
  }
}
```

### 首次連線與升級檢查

1. 先取得 `tools/list` 並呼叫 `get_capabilities(detail="summary")`。核對 `data.runtime.isaac_sim_version`、`data.extension.version`、`data.active_backend` 和 `data.mcp_server.tool_profile`。
2. `progressive` 初始清單包含核心查詢與三個管理工具。呼叫 `discover_tools` 查詢群組，再依[唯讀驗收步驟](../reference/PROGRESSIVE_DISCLOSURE.md)測試同一工具的參數切換。
3. 用 `get_scene_info` 和 `get_simulation_state` 確認目標場景與時間軸。要檢查完整後端限制時使用 `get_capabilities(detail="full")`。
4. 如果 `available_tool_profiles` 缺少 `progressive`，核對啟動路徑、更新該 checkout 的相依套件並重啟 MCP Server。若 Extension 程式也變更，在保護好未儲存場景後重新開啟 Isaac Sim。

## 6. 有狀態 Streamable HTTP

同一個 MCP session 必須保留選擇與計畫。支援更新工具清單的 HTTP 用戶端，可在專案根目錄用獨立 PowerShell 啟動下列服務。

```powershell
$env:ISAAC_MCP_TRANSPORT = "streamable-http"
$env:ISAAC_MCP_HTTP_HOST = "127.0.0.1"
$env:ISAAC_MCP_HTTP_PORT = "8000"
$env:ISAAC_MCP_TOOL_PROFILE = "progressive"
.\.venv\Scripts\python.exe -m isaac_mcp.server
```

將用戶端連到 `http://127.0.0.1:8000/mcp`。Extension 仍使用 TCP 8766。HTTP 服務沒有內建身分驗證，請維持 loopback。`MCP_ALLOWED_HOSTS` 僅檢查 Host 標頭，遇到 `421 Misdirected Request` 時應檢查實際主機名稱和代理設定。詳見[安全政策](../../SECURITY.md)。

[.env.example](../../.env.example) 是範例。這個 Python 入口不會自動載入 `.env` 或 `.env.example`。請把變數設在真正啟動伺服器的程序。完整模式比較見[工具模式](../reference/TOOL_PROFILES.md)。

## 7. 逐工具驗證與維護檢查

確認 Isaac Sim 已就緒後，可啟動獨立 stdio 連線檢查群組、欄位及計畫拒絕案例。這項測試不執行場景寫入。

```powershell
.\.venv\Scripts\python.exe scripts\verify_disclosure_mcp.py --port 8766 --out test_outputs\disclosure-live.json
```

若需執行開發測試，先安裝 dev 相依套件。

```powershell
.\.venv\Scripts\python.exe -m pytest -q -m "not live and not windows_launcher and not unix_launcher" -k "not test_detect_version_returns_zero_on_failure"
.\.venv\Scripts\python.exe -m pytest -q tests\test_run_isaac_sim_windows.py
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\python.exe .\scripts\generate_all_tools_report.py --live --check
```

`generate_all_tools_report.py --live --check` 只做 read-only inventory/runtime 查詢，不重寫 tracked report，也不清除 Stage。

## 選用外部服務

| 工具 | 必要設定 |
|---|---|
| `search_usd` | `NVIDIA_API_KEY` |
| `generate_3d` | `ARK_API_KEY` 和供應商提供的 `BEAVER3D_MODEL` 模型識別碼 |

直接啟動 Isaac Sim 時，Extension 優先使用該程序已有的非空環境變數。未設定的欄位才從這份 Extension 所在專案根目錄的 `.env` 取得。可在與 [範例](../../.env.example) 相同的目錄建立本機 `.env`，只填需要的欄位。

```dotenv
NVIDIA_API_KEY=
ARK_API_KEY=
BEAVER3D_MODEL=
```

使用 UTF-8、每行一個 `KEY=value`，值內不含空白。可以使用成對的單引號或雙引號。註解請獨立一行。Extension 不執行 Shell 指令、不展開變數，也不會從這個檔案取得其他設定。修改檔案後，下次查詢或調用就會重讀。如改用程序環境變數，請讓啟動 Isaac Sim 的程序繼承新值。

用 `get_capabilities(detail="full")` 檢查 `data.asset_provider_configured`。每個欄位只回傳有無設定，不會驗證金鑰、連線或消耗額度。舊版 Extension 缺少這個區段時，報表無法判斷設定狀態。不要把真實值放入 Git、MCP JSON、報告、Skill 或 log。

## 問題定位

| 現象 | 檢查 |
|---|---|
| 8766 沒有 listener | 查看 Isaac Sim console 是否載入 `isaac.sim.mcp_extension`，確認 checkout 與 launcher path。 |
| MCP client 能列 tools，但操作回連線錯誤 | stdio server 已啟動，但 Isaac Sim extension/8766 尚未 ready。 |
| `ISAAC_RUNTIME_RECOVERING` | Supervisor 已偵測異常退出並在 bounded backoff／restart；呼叫 `get_runtime_status` 查詢。 |
| `ISAAC_RUNTIME_CRASHED` | Restart budget 已用盡；檢查 `last_crash.exit_code` 與 health evidence，修復原因後重新啟動 supervisor。 |
| 9904 可用，Stage 沒變 | 9904 是 documentation route；改用 `isaac-sim-live`/8766。 |
| `STAGE_NOT_READY` | Stage 尚未建立完成；以相同 read-only request bounded retry。 |
| ROS 2 tools blocked | 先讀 `get_ros2_status`；bridge/core/nodes 必須啟用，且 external subscriber 才能證明 publish。 |
| Newton 顯示 untested/unsupported | 依 backend matrix fail closed；V6 import 或共用程式碼不構成 Newton live evidence。 |
