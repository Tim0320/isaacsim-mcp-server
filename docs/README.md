# 文件入口

使用 `progressive` 時，從核心查詢開始。先確認連線與場景，依任務找出群組，再選擇操作。以下連結分別說明安裝、模型可見的工具與 Extension 實際支援的能力。

| 想做什麼 | 從這裡開始 |
|---|---|
| 直接開啟 Isaac Sim，自動載入 Extension | [Windows 安裝](getting-started/INSTALLATION_WINDOWS.md) · [範例環境變數](../.env.example) |
| 設定 Codex，檢查同名工具的參數是否更新 | [按需載入](reference/PROGRESSIVE_DISCLOSURE.md) · [工具樹與 TOML](../README.md) |
| 找出操作的必要欄位與前檢要求 | [逐項分組與參數表](reference/DISCLOSURE_INVENTORY.md) · [呼叫契約](reference/CALL_CONTRACT.md) |
| 從舊工具遷移，或改用固定清單 | [名稱對照與模式選擇](reference/TOOL_PROFILES.md) |
| 查詢目前能力與錯誤原因 | [能力摘要與完整資料](reference/CAPABILITIES.md) · [錯誤復原](reference/ERROR_CODES.md) |

## Concepts

- [Artifact transport](concepts/ARTIFACT_TRANSPORT.md)
- [Command governance](concepts/COMMAND_GOVERNANCE.md)
- [Jobs 與 diagnostics](concepts/JOB_DIAGNOSTICS.md)
- [Runtime supervision 與 crash recovery](concepts/RUNTIME_SUPERVISION.md)
- [Protocol versions 與 migration](concepts/PROTOCOL_VERSIONING_AND_MIGRATION.md)

## Reference

- [Authority and Generated Metadata](reference/AUTHORITY.md)
- [固定清單 · legacy](reference/TOOL_INVENTORY.md)
- [Tool profiles 與合併對照](reference/TOOL_PROFILES.md)
- [固定清單 · consolidated](reference/TOOL_INVENTORY_CONSOLIDATED.md)
- [Capabilities](reference/CAPABILITIES.md)
- [Backend capability matrix](reference/BACKEND_CAPABILITY_MATRIX.md)
- [Response schema](reference/RESPONSE_SCHEMA.md)
- [Error codes and Agent recovery](reference/ERROR_CODES.md)
- Camera 與 LiDAR：[RGB](reference/CAMERA_RGB.md)、[Camera outputs](reference/CAMERA_OUTPUTS.md)、[LiDAR config](reference/LIDAR_CONFIG.md)、[Point cloud](reference/LIDAR_POINT_CLOUD.md)、[Sensor lifecycle](reference/SENSOR_LIFECYCLE.md)
- Robot 與 motion：[Runtime lifecycle](reference/ROBOT_RUNTIME_LIFECYCLE.md)、[Joint control](reference/ROBOT_JOINT_CONTROL.md)、[Drive config](reference/ROBOT_JOINT_DRIVE_CONFIG.md)、[Motion](reference/MOTION_CONTROL.md)、[Controller profiles](reference/CONTROLLER_PROFILES.md)
- Physics 與 USD：[Parameters](reference/PHYSICS_PARAMS.md)、[Authoring](reference/PHYSICS_AUTHORING.md)、[Materials](reference/PHYSICS_MATERIALS.md)、[Stage composition](reference/STAGE_COMPOSITION.md)
- Integrations：[OmniGraph](reference/OMNIGRAPH_LIFECYCLE.md)、[ROS 2](reference/ROS2_WORKFLOWS.md)、[Replicator SDG](reference/REPLICATOR_SDG.md)、[Human lifecycle](reference/HUMAN_LIFECYCLE.md)
- Assets：[NVIDIA asset catalog](reference/NVIDIA_ASSET_CATALOG.md)

## Development

- [Live test 與 scratch-stage harness](development/LIVE_TEST_HARNESS.md)
- [Release gate](development/RELEASE_GATE.md)
- [Contribution policy](../CONTRIBUTING.md)
- [Security policy](../SECURITY.md)

## Research 與 verification history

統一報告依 `legacy` 逐項彙整歷史與唯讀證據。按需清單與舊名稱表的列數不可相加。各項寫入的最後驗證時間以報告列出的紀錄為準。

- [Isaac Sim 6.0.1 implementation task](research/ISAACSIM_MCP_6_0_1_IMPLEMENTATION_TASK.md)
- [Unified tool evidence report](research/ALL_TOOLS_TEST_REPORT.md)
- [Machine-readable evidence snapshot](research/ALL_TOOLS_TEST_RESULTS.json)
- [Historical 42-tool report](research/ALL_TOOLS_TEST_REPORT_2026-08-20_42_TOOLS.md)
- [Capability verification history](research/CAPABILITY_HISTORY.md)
- [Transport and V6 adapter refactor research](research/TRANSPORT_AND_V6_REFACTOR_PLAN.md)
- [Phase D V6 adapter decomposition task](research/ISAACSIM_MCP_V6_ADAPTER_DECOMPOSITION_TASK.md)

Research 檔案保存有日期的 evidence。要宣稱目前 running Isaac Sim 的能力，必須重新讀取 `get_capabilities` 並執行 guarded live verification。

## Upstream archive

The superpowers/ directory preserves historical plans and specifications from upstream. Use the five sections above for current behavior.
