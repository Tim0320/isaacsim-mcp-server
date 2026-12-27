# Authority and Generated Metadata

本專案分開管理 source authority、runtime authority、compatibility contract 與 historical evidence。較低層的資料不能覆蓋同一 claim 的較高層權威。

| Claim | 權威來源 | 衍生或驗證 artifacts |
|---|---|---|
| Public tool names 與 count | `isaac_mcp/tools/*.py` 內的 `@mcp.tool(<name>)` decorators，加上 `isaac_mcp/tool_profiles.py` 的 profile selection | `isaac_mcp/tool_inventory.py`、兩份固定清單與一份按需操作表、registration tests |
| Package release version | `isaac_mcp.__version__` | dynamic `pyproject.toml` version、extension version 與 manifest parity tests |
| 目前 runtime version、backend、extensions、command registry、feature flags | Active extension 的 `get_capabilities` | capability schema 與 backend matrix contracts |
| Response 與 migration semantics | versioned contract documents 與 tests | `RESPONSE_SCHEMA.md`、protocol migration、contract tests |
| Live success | 具有 read-back 與 cleanup evidence 的 guarded verifier | `docs/research/` 內有日期的 reports |

## Tool inventory

按需模式的功能分類以 `isaac_mcp/disclosure/catalog.py` 為準，相容名稱沿用 replacement map。三個本機控制入口由 `isaac_mcp/disclosure/controls.py` 宣告。靜態 `inventory("progressive")` 只表示初始化時的清單，運作時請依同一個 session 的 `tools/list`。使用 `scripts/generate_disclosure_inventory.py --check` 驗證[逐項清單](DISCLOSURE_INVENTORY.md)與實際註冊及欄位一致。

從 source 產生 `legacy` 與 `consolidated` 兩份 tracked reference：

```powershell
.\.venv\Scripts\python.exe .\scripts\generate_tool_inventory.py
```

只檢查、不寫檔：

```powershell
.\.venv\Scripts\python.exe .\scripts\generate_tool_inventory.py --check
```

`legacy` 是預設相容 surface；`consolidated` 由同一份 decorators 與 replacement map 衍生。禁止在 package metadata 內新增固定 tool count。All-tools evidence generator 預設仍驗證 `legacy` 與 active extension command registry；合併 wrapper 不會新增 Extension command。固定清單以 `MCP_LOCAL_TOOL_NAMES` 標記 `get_runtime_status`。按需模式另有 `discover_tools`、`load_tools`、`preflight_plan` 三個本機管理工具，都不計入 Extension 命令數。

## 工具品質檢查

在已安裝專案與測試依賴的環境中，於儲存庫根目錄執行。

```powershell
python -m scripts.check_mcp_quality --out test_outputs/quality.json
python -m pytest tests/test_mcp_quality.py -q
python -m scripts.check_mcp_quality --live --port 8766 --out test_outputs/quality-live-run.json
```

第一行檢查四種模式的實際註冊、四個行為標註、輸入輸出 Schema、已列管的單位和同義欄位、操作名稱、每個按需檢視與前檢邊界。第二行用相同案例比對 Extension 的工作筆數、ROS 2 domain 和 QoS 驗證函式，可離線執行。CI 會執行前兩部分。兩者都不連到 Kit。

第三行另啟一個工作階段進行唯讀實測。檢查完整探索流程、錯誤恢復、拒絕無效輸入、修正後的工作查詢、查無目標的執行期錯誤與場景前後狀態。執行前請確認是預期的實例，並避免其他程序同時編輯場景。寫入和影像驗收另在專用測試場景進行。詳見[實測規範](../development/LIVE_TEST_HARNESS.md)。

品質檢查固定使用 `on_demand`，比對每個工具的資源與輸出契約，並確認初始清單沒有預載輸出規格。唯讀實測另檢查 102 份資源、191 種操作的具名探索，以及只變更輸出規格時的清單通知。

報告以緊湊 UTF-8 JSON 工具陣列計算大小。啟動時實測 5,991 bytes，最大群組為 13,738 bytes，最大操作檢視為 3,638 bytes。專案回歸上限分別為 6,500、15,000 和 4,000 bytes。群組與操作數字不含其他常駐工具。Token 另以指定編碼器計算。新增功能需提高門檻時，請在變更中交代測量結果及原因。

`repeated_fraction` 統計 consolidated 模式中完全相同的參數說明，扣除各自首次出現的長度後除以說明總長度。`review_candidates` 採主要工具首行英文詞集的交集除以聯集，達 0.60 列為人工複查項。相似度只供篩選，完整工具說明相同、缺少必要欄位或超出大小門檻才會讓相應檢查失敗。這些資料不代表外部評分。

## Versions

`pyproject.toml` 從 `isaac_mcp/__init__.py` 動態讀取 package version。Isaac Sim extension 的 Python package 與 `config/extension.toml` 必須使用相同 release version；tests 與 release gate 會拒絕 mismatch。

Response、capability 與 backend-matrix schema versions 與 package version 分開演進。相容規則見 [Protocol versions 與 migration](../concepts/PROTOCOL_VERSIONING_AND_MIGRATION.md)。

## Capabilities

Static documentation 定義欄位與語意。只有 active extension 能回報目前 backend、extension availability、tool registration 與 support state。`null`、`false`、`blocked`、`unsupported` 與 `fail` 必須分開處理。

## Evidence

`docs/research/` 內的檔案是 timestamped snapshots，保存指定 checkout 與 runtime 的 evidence；它們不能證明較新的 checkout 或目前 running Isaac Sim 仍具有相同狀態。
