# Architecture

## 按需載入的資料流

```mermaid
sequenceDiagram
    participant C as MCP Client
    participant S as Python MCP Server
    participant K as Isaac Sim Extension
    C->>S: tools/list
    S-->>C: Core + discover_tools / load_tools / preflight_plan
    C->>S: discover_tools (group or name + selectors)
    S-->>C: Matching names or input schema
    C->>S: load_tools or preflight_plan
    S-->>C: notifications/tools/list_changed (when changed)
    C->>S: tools/list
    S-->>C: Selected tools + next planned operation
    C->>S: Named call with matching arguments
    S->>K: Validated command, when routed to Kit
    K-->>S: Status and readback
    S-->>C: Result and updated list notification if needed
```

`isaac_mcp/disclosure/` 中的 `catalog.py` 定義功能群組，`schemas.py` 依選擇欄位縮小參數，`plan.py` 檢查整份計畫，`server.py` 依連線保存選擇和步驟摘要。三個管理工具只在 Python Server 執行。傳輸層的 session 決定工具可見性，Kit 的 command registry 決定可派送的指令。兩者由不同層維護。

每個連線同時保留一份計畫，依序比對工具名稱和參數。重連時重新讀取狀態並前檢剩餘工作。不同連線可能共用同一個 Stage，工具隔離不提供場景鎖或跨工具回滾。[操作流程](docs/reference/PROGRESSIVE_DISCLOSURE.md) · [權威來源](docs/reference/AUTHORITY.md)

IsaacSim-MCP 把 agent guidance、protocol transport、runtime integration 與 Isaac Sim API compatibility 分層，讓每一層只有一個主要責任。

```text
LLM → Skill → MCP Server → TCP → Isaac Extension → Handler → Adapter → Isaac Sim
```

```mermaid
flowchart LR
    LLM[LLM / MCP Client] --> Skill[Project Skill]
    Skill --> Server[Python MCP Server]
    Server -->|JSON over 127.0.0.1:8766| Extension[Isaac Sim Extension]
    Extension --> Dispatcher[Command Dispatcher]
    Dispatcher --> Handler[Domain Handler]
    Handler --> Adapter[V5 / V6 Adapter]
    Adapter --> Sim[Isaac Sim / USD / PhysX]
    Sim --> Adapter --> Handler --> Dispatcher --> Extension --> Server --> LLM
```

Isaac Sim 可以直接啟動並自動載入 Extension，也可用專案啟動器。下圖的 supervisor 只在選用受監控啟動時管理 Isaac Sim 程序。MCP Server 由 stdio 用戶端或 HTTP 服務程序啟動。

```mermaid
flowchart TD
    Supervisor[run_isaac_sim_supervised.ps1] -->|launch / monitor / bounded restart| SimProcess[Isaac Sim process]
    SimProcess --> ExtensionSocket[Extension TCP 8766]
    Supervisor -->|atomic lifecycle evidence| State[runtime-state.json]
    State --> RuntimeStatus[get_runtime_status]
    RuntimeStatus --> Server[Python MCP Server]
    Server -->|protocol health / commands| ExtensionSocket
```

多個 stdio／HTTP MCP Server 可以共存，但同一個 runtime port 只能有一個 process owner。Supervisor 在 launch 前檢查 protocol health 與 port occupation，避免再啟動一份 Isaac Sim。

## 各層責任

| Layer | 位置 | 責任 |
|---|---|---|
| Skill | `.agents/skills/omniverse-windows-workspace/` | 判斷任務類型、選擇 documentation/code/live route，只載入需要的 1.x～6.x reference。 |
| MCP Server | `isaac_mcp/` | 提供 named tools、驗證 public inputs、正規化 response，並連線到 runtime socket。 |
| Runtime supervisor | `isaac_mcp/runtime_supervisor.py`、`scripts/run_isaac_sim_supervised.ps1` | 啟動 Isaac Sim、監控 exit、執行 bounded restart，並發布 atomic state。 |
| Runtime diagnostics | `isaac_mcp/runtime_status.py` | 在 Extension 不可用時提供 protocol health、crash/restart evidence 與 stable recovery code。 |
| TCP transport | `isaac_mcp/connection.py` 與 extension server | 透過 loopback TCP `8766` 傳輸 bounded JSON request/response。 |
| Isaac Extension | `isaac.sim.mcp_extension/` | 在 Kit 內執行、註冊 commands、套用 governance 並派送 runtime 工作。 |
| Handler | `isaac_sim_mcp_extension/handlers/` | 實作 domain workflow、prerequisites、rollback、lifecycle 與 read-back。 |
| Adapter | `isaac_sim_mcp_extension/adapters/` | 隔離不同 Isaac Sim version 與 backend API。 |
| Isaac Sim | 外部 runtime | 持有 USD Stage、timeline、sensor、physics、graph、Replicator、robot 與 assets。 |

## IsaacAdapterV6 runtime composition

`IsaacAdapterV6` 明確轉送各領域的操作，包括唯讀的 `get_physics_params`。Handler 只依賴 facade，各領域元件負責 Isaac Sim 6.x 整合及自己的狀態。公開方法清單見 `tests/test_v6_decomposition_contract.py`。

```mermaid
flowchart TD
    F[IsaacAdapterV6 facade] --> C[RuntimeContext]
    F --> Cap[CapabilityRuntime]
    F --> Scene[SceneRuntime]
    F --> Physics[PhysicsRuntime]
    F --> Robot[RobotRuntime]
    F --> Motion[MotionRuntime]
    F --> Sensor[SensorRuntime]
    F --> Material[MaterialRuntime]
    F --> Lighting[LightingRuntime]
    F --> Asset[AssetRuntime]
    F --> Simulation[SimulationRuntime]

    Cap --> C
    Scene --> C
    Physics --> C
    Physics --> Scene
    Robot --> Scene
    Robot --> Physics
    Motion --> Scene
    Motion --> Robot
    Sensor --> Scene
    Material --> Scene
    Lighting --> Scene
    Simulation --> C
```

| Component | State / responsibility |
|---|---|
| `RuntimeContext` | stage access、Isaac version與live backend detection；不持有MCP policy。 |
| `CapabilityRuntime` | V6 backend matrix資料；high-level capability response仍由handler組裝。 |
| `SceneRuntime` | discovery、reference、prim authoring與transform read/write。 |
| `PhysicsRuntime` | SimulationManager bridge、physics scene/body/group/joint、params read-back與rollback。 |
| `RobotRuntime` | articulation cache、joint state/command、drive config與controller integration。 |
| `MotionRuntime` | IK/planning、trajectory store、motion jobs、update subscription與terminal cleanup。 |
| `SensorRuntime` | camera/LiDAR caches、metadata、render request與sensor lifecycle。 |
| `MaterialRuntime` | visual/physics material authoring、binding read-back與rollback。 |
| `LightingRuntime` | light creation與mutation。 |
| `AssetRuntime` | prim clone與Isaac Sim 6 two-step URDF import。 |
| `SimulationRuntime` | timeline、exact physics step、state、bounded script execution/reload與ScriptNode recompile。 |

Facade只保留composition、explicit forwarding與真正跨domain的timeline-stop coordination。Policy bridges使用weak reference回到facade，保留base policy、ABC/introspection與monkeypatch targets，同時避免component反向擁有facade。

Graph、ROS2、Replicator與Human目前仍由handler擁有：raw Isaac API與stable errors、ownership、job/artifact或workflow orchestration尚未形成可獨立搬移的邊界。這四個domain延後到Phase F，沒有建立空runtime。

## Request lifecycle

1. MCP client 從 server registry 選擇 named tool。
2. Server 驗證輸入，加入 correlation／idempotency metadata 後序列化 command。
3. Extension dispatcher 套用 request size、policy、timeout 與 response limits。
4. Domain handler 檢查 timeline、ownership、extension、backend 與 scratch-stage prerequisites。
5. Adapter 呼叫受支援的 Isaac Sim API，回傳 typed runtime data。
6. Handler 執行 read-back 或 rollback，共用 response layer 回傳 stable envelope。

Transport success 不代表 Stage 已改變。Write acceptance 必須有 operation-specific read-back；live verification 也需依功能檢查 cleanup、Kit health、TCP health、logs 與 native dumps。

Process recovery 不代表 command recovery。Supervisor 不 replay command；send 後斷線的 write delivery state 不明，runtime ready 後必須先 read-back。完整契約見 [Runtime supervision 與 crash recovery](docs/concepts/RUNTIME_SUPERVISION.md)。

## Runtime routes

- `isaac-sim-live` 透過本 repository 與 TCP `8766` 控制 running Stage。
- NVIDIA documentation MCP services 只回答 API 與文件問題，不構成 live Stage evidence。
- `execute_script`／`reload_script` 是受 governance 限制的 escape hatch。穩定且可測試的操作優先使用 named tools。

## 權威來源

Tool inventory、version、capability 與 evidence 各有不同權威來源。修改 public tools 或宣稱目前支援狀態前，先讀 [Authority and Generated Metadata](docs/reference/AUTHORITY.md)。

## Safety boundaries

- Live writes 只進入明確的 MCP-owned scratch namespace；若要修改使用者 Stage，必須指定目標並取得授權。
- Timeline、backend、extension、ownership 與 path prerequisites 全部 fail closed。
- PhysX/Newton 支援狀態由 active adapter capability matrix 決定，不能用 import success 或共用 USD schema 推論。
- Release 需要 verified backup、clean strict release gate、exact remote verification 與明確 publish 授權。
