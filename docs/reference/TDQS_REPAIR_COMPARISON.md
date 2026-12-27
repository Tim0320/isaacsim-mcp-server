# Progressive 工具修復前後對照

2026-12-21 本機 MCP 驗收。基準是本次修訂前擷取的同一工作樹，採 progressive 與按需輸出模式。原列 66 個項目均已更新。完整實作還共用了 get_joint_state 的關節選擇條件，並改善 typed_attribute 的讀取提示。

| 比較範圍 | 修復前 | 修復後 |
|---|---:|---:|
| 常駐 8 個工具的 TDQS Server Score | 3.8 A | 3.9 A |
| 102 個工具的平均 TDQS | 4.117 | 4.316 |
| 102 個工具的分級 | 92 A、10 B | 102 A |
| 191 個操作的平均 TDQS | 3.616 | 4.173 |
| 191 個操作的分級 | 116 A、42 B、33 C | 191 A |
| 相機 37 個操作的平均 TDQS | 2.827 | 3.992 |
| 選定操作的 Schema 能先拒絕的無效案例 | 19 / 41 | 37 / 41 |
| 常駐清單大小 | 5,991 bytes | 6,278 bytes |
| 常駐清單的 o200k_base tokens | 1,327 | 1,386 |
| 只列出 data.command 的按需規格 | 88 | 4 |
| lint 的不同重疊候選配對 | 42 | 53 |

評分以本機 mcp-tdqs 0.2.0、TDQS 1.3、gpt-5.4-mini-2026-03-17 複評。初始 8 個工具取自 scoreServer。其餘工具在各自的功能群組清單中逐一評分，每個操作則使用選定後的同列工具名稱。相同提示沿用相同模型快取。此處不推定 Glama 網頁分數或任何實際執行成功率。Token 只統計 tools 陣列的緊湊 JSON。

## 逐項修復

表中分數為各工具在初始或所屬群組的分數。各操作分支另行評估。66 項中，49 項上升、4 項持平、13 項下降。降分項保留分差供複查。評分會受模型判讀影響，輸入限制仍以契約及前檢為準。

### P0 共 5 項

| 工具 | 修復前 | 修復後 | TDQS 前 → 後 | 分差 |
|---|---|---|---:|---:|
| `set_joint_command` | 選中 effort 後遺失每次 update 須重送的關鍵限制，且出現 a effort。 | 保留 effort 只生效一次、持續施力需每步重送。名稱與索引互斥且不得重複，數值依關節順序排列。 | 4.6 → 4.9 | +0.3 |
| `physics_body_config` | configure 的 Set both 未指名 body_type 與 collider_enabled，容易誤以為要同傳質量和密度。 | 明寫質量與密度互斥。切換時明傳 body_type 和 collider_enabled。拒絕靜態物體附加質量及停用碰撞時指定近似方式。 | 4.9 → 4.8 | -0.1 |
| `start_job` | 三個資產工作缺少 params 也符合 schema，且 Query either job here 容易誤導查詢。 | 依 6 種 command_type 展開真正的 params。3 種資產任務須有來源，禁止巢狀控制欄位和原生圖片，改用 job_control 追蹤。 | 4.5 → 4.6 | +0.1 |
| `clear_scene` | 說明使用不存在的 create_physics_scene(floor=True)，且清空範圍漏列 keep 選項。 | 移除不存在的 floor 參數，交代預設保留燈光、兩個 keep 開關及單一物件的刪除入口。 | 4.6 → 4.6 | +0.0 |
| `create_object` | 說明和 size、scale 欄位都說可同傳，實際 schema 已禁止。 | 群組與欄位統一為 size 公尺或 scale 原生倍率二選一。保留 Xform 選項，錯誤直接列出衝突欄位。 | 4.6 → 4.0 | -0.6 |

### P1 共 34 項

| 工具 | 修復前 | 修復後 | TDQS 前 → 後 | 分差 |
|---|---|---|---:|---:|
| `capture_camera_output` | 縮到非 RGB 後部分參數仍描述 image，image 需要明傳 output_type=rgb。 | 依 37 種視圖分開解釋用途與傳輸方式。非 RGB 不推薦 image，原生圖需明傳 RGB。補上幀資料和 artifact_handle 所在位置。 | 3.8 → 4.5 | +0.7 |
| `semantic_labels` | 群組可判讀，縮到 set 後沒有說明如何核對 taxonomy。 | 讀取時交代空清單含義。寫入前確認 taxonomy、覆寫設定及預覽，寫後用 get 查同一分類。 | 3.5 → 3.9 | +0.4 |
| `get_lidar_point_cloud` | 選定回傳格式後丟失 LIDAR_FRAME_NOT_READY 與有限重試提示。 | 各回傳模式均保留幀未就緒處理。先檢查感測器與模擬狀態，再有限次重試。 | 4.1 → 3.6 | -0.5 |
| `control_gripper` | 選擇 open 或 close 後幾乎只剩動作名稱，沒有目標回讀的意義。 | 指明預設開合來自控制器設定，特定開度以公尺指定。另查實測關節確認動作。 | 3.5 → 3.9 | +0.4 |
| `script_node_source` | configure 必須提供對應來源，reload 不指定 mode 時不能夾帶替換來源。 | configure 檢查模式與來源匹配。reload 可沿用原始碼，替換時須明確選擇模式。 | 4.1 → 4.2 | +0.1 |
| `material_definition` | 建立通用與 PBR 投影未交代建立後如何套用，物理版才顯示摩擦限制。 | 區分預設 PBR 與接觸材質。建立後另行綁定，物理分支提示停止時間軸和摩擦係數順序。 | 3.1 → 3.6 | +0.5 |
| `edit_composition_arc` | 群組已說明 clear 範圍，選到 load 時容易將載入 payload 當成新增引用。 | 區分新增引用、增設 payload、載入既有 payload、卸載及清除全部同類弧線。 | 4.2 → 4.5 | +0.3 |
| `get_simulation_state` | 額外提到步進但未交代時間單位與查詢時機。 | 說明何時檢查時間軸、目前秒數與步長。明列 physics_dt，程序健康另查 get_runtime_status。 | 3.3 → 3.8 | +0.5 |
| `control_mobile_base_velocity` | 縮到 stop 後只提零輪速目標，容易誤認已靜止。 | 分開速度命令與停止命令，提醒零輪速目標仍須核對實際移動。 | 4.4 → 4.1 | -0.3 |
| `material_binding` | apply 預設 auto，get 預設 physics。以預設值回讀視覺材料可能查錯。 | apply 預設 auto，get 預設 physics。PBR 回讀指定 visual，物理綁定先停止時間軸。 | 4.1 → 4.4 | +0.3 |
| `light_config` | modify 可見欄位全選填，空修改前檢失敗。 | modify 至少提供 intensity 或 color。區分建立與修改，並給出明確缺欄提示。 | 4.2 → 4.2 | +0.0 |
| `action_graph_connection` | 與新增或編輯圖的連線操作重疊。 | 限定既有圖的單條連線，說明預覽與端點，區分批次編輯。 | 3.4 → 4.4 | +1.0 |
| `sdg_job_control` | 取消預設預覽，但專用取消與一般 job_control 的界線仍需加強。 | 明列 SDG 查詢及取消入口、取消預覽與清理狀態。 | 3.5 → 3.8 | +0.3 |
| `physics_joint` | 建立分支未聲明上下限成對、排序與四元數不可全零。 | 限制成對上下限及非零四元數，固定關節移除軸與上下限。數值順序由前檢判斷。 | 3.4 → 4.4 | +1.0 |
| `set_human_behavior` | 只給 human_path 會在前檢失敗。 | 持續行為至少變更一個設定，與單次行動分開。 | 3.4 → 4.6 | +1.2 |
| `collision_group` | 描述未說明反轉或合併及與 collider 的分工。 | 分開碰撞體成員與過濾群組，加入反轉、合併和關係查回提示。 | 3.9 → 3.8 | -0.1 |
| `create_lidar` | 同傳最小最大距離時，schema 未說明前檢要求嚴格遞增。 | 欄位明寫最小量程必須小於最大量程，建立後分別核對設定和實際幀。 | 3.7 → 3.8 | +0.1 |
| `import_urdf` | 僅說從 URDF 匯入，未引導與載入 USD 的選擇。 | 說明 URDF 連桿與關節的用途，提示 USD 載入入口與機器人查回方式。 | 3.7 → 4.2 | +0.5 |
| `motion_job` | 與 job_control 都能查詢與取消運動工作。 | 指定 execute_trajectory 傳回的運動工作 ID，交代取消對既有目標的影響。 | 3.7 → 4.1 | +0.4 |
| `job_control` | 可查三類但只可取消兩類，與 motion_job 及 sdg_job_control 的選擇需一致。 | 可查一般、運動及 SDG 工作，取消時拒絕 sdg- 前綴並導向專用工具。 | 3.6 → 4.0 | +0.4 |
| `generate_3d` | 外部生成並載入，空輸入能通過 schema。 | 至少提供文字或圖片來源，交代外部服務與場景載入副作用。 | 3.7 → 4.0 | +0.3 |
| `clone_object` | 未交代既有目標、複製範圍與查回方式。 | 先查新路徑是否可用，建立後檢查目標 Prim。 | 3.7 → 4.6 | +0.9 |
| `load_usd` | 未區分加入目前 Stage、替換 Stage 和匯入機器人。 | 區分加入現有 Stage、另開 Stage 與匯入 URDF，指引查回載入路徑。 | 3.7 → 4.4 | +0.7 |
| `transform_object` | 只給 prim_path 能過 schema，前檢要求至少一個變換。 | 至少提供位置、旋轉或縮放之一。成功訊息只確認操作，實際變換另查。 | 3.7 → 4.6 | +0.9 |
| `create_ros2_publisher` | 五個分支都只有通用驗證提示。 | 5 類發布者分列來源。停止時間軸後預覽，preview=false 才建圖，播放時由訂閱端驗證。 | 4.3 → 4.5 | +0.2 |
| `load_tools` | 有說清空計畫，仍可能在前檢後為了補 schema 再呼叫。 | 強調規劃前載入，替換可見工具會清除舊計畫。空呼叫重設，完成後刷新清單。 | 3.8 → 3.9 | +0.1 |
| `search_usd` | 名稱像純搜尋，說明實際會直接載入首選資產。 | 明列搜尋會直接載入最佳匹配及其場景影響，輸出揭露 URL 和 Prim 路徑。 | 3.9 → 4.3 | +0.4 |
| `preflight_plan` | 已寫不派送及不回滾，缺少哪些操作需要和如何看失敗。 | 列出寫入、預覽、擷取的整體前檢順序，先看 data.valid 再逐步送出。前檢不派送或回滾。 | 4.2 → 4.4 | +0.2 |
| `delete_object` | 說明提到感測器清理，但未指示與 delete_sensor 的分工。 | 提示先查看目標與子樹，感測器優先使用專用清理流程。 | 4.1 → 4.6 | +0.5 |
| `get_robot_info` | 說明宣稱可能輸出非標準 Infinity，需要核對目前序列化器。 | 關節上下限的無窮值以保留正負號的字串傳送，有限值仍是數字。兩種 MCP 回覆通過嚴格 JSON 驗證。 | 4.3 → 4.5 | +0.2 |
| `edit_action_graph` | 空參數能通過 schema，連線和 ScriptNode 的分工重疊。 | 至少提交 values 或 connections，單條連線及指令碼改用各自入口。 | 4.6 → 4.5 | -0.1 |
| `set_joint_drive_config` | 缺少至少一個驅動設定的 schema 條件。 | 至少提供一項驅動參數。關節名稱與索引互斥，補上單位與失敗處理。 | 4.9 → 5.0 | +0.1 |
| `apply_stage_batch` | 頂層 preview 有說明，operations 內的動詞與欄位仍難以推知。 | 逐一列出 5 個 operation 的必要欄位及 add 的來源要求，禁止巢狀預覽和命令識別欄位。 | 4.9 → 4.0 | -0.9 |
| `set_physics_params` | 範圍與回滾清楚，但空參數清單仍能通過 schema。 | 至少提供重力、步長或 GPU 動力學之一，保留原有套用與回復規則。 | 4.9 → 4.8 | -0.1 |

### P2 共 27 項

| 工具 | 修復前 | 修復後 | TDQS 前 → 後 | 分差 |
|---|---|---|---:|---:|
| `query_action_graph` | list、get 已分離，查程式碼的可見性仍可說清楚。 | 區分按根列舉與按路徑檢視節點及接線，明列程式碼可見性。 | 3.7 → 4.5 | +0.8 |
| `create_physics_scene` | 缺少何時先查現有物理場景和地板的指引。 | 先查現有物理場景和地板，說明建立後查驗入口。 | 3.3 → 4.1 | +0.8 |
| `get_ros2_status` | 模型提示參數、完整。有橋接資訊且提醒用訂閱端驗證。 | 交代橋接前提、網域與工作流程數量，實際訊息送達需由訂閱者確認。 | 3.4 → 4.1 | +0.7 |
| `query_human` | 較多重述名稱，未區分清單摘要和個別行為資訊。 | 先列舉取得 human_path，再查看單一角色所有權、代理是否就緒及可用的 runtime 資料。 | 3.4 → 4.5 | +1.1 |
| `get_replicator_status` | 模型提示參數、完整。已分開 Replicator 可用性與工作狀態。 | 將 Replicator 可用性、writer 狀態與個別 SDG 工作進度分開。 | 3.5 → 3.6 | +0.1 |
| `get_capabilities` | 模型提示完整。版本與後端範圍清楚，detail 已區分 summary 和 full。 | 常駐摘要保留啟動時可查範圍與需要 full 的時機。 | 3.4 → 4.3 | +0.9 |
| `list_jobs` | 部分清單或操作未達 A 級。明示清單僅涵蓋保留的一般工作。 | 明列清單只含仍保留的一般工作，已知運動或 SDG 識別碼時按 ID 查詢。 | 3.4 → 3.6 | +0.2 |
| `discover_tools` | 能查定義，未明說查詢不會載入工具或清空計畫。 | 明示純查詢不載入，按名稱及 schema=output 可直接閱讀回覆欄位。 | 3.5 → 3.7 | +0.2 |
| `list_ros2_workflows` | 僅列出所屬範圍，容易與一般 Action Graph 列表混用。 | 僅列 MCP 建立的 ROS 2 發布圖，一般圖由 query_action_graph 查詢。 | 3.5 → 4.4 | +0.9 |
| `evaluate_action_graph` | 部分清單或操作未達 A 級。有執行程式碼的風險和回讀入口。 | 提醒求值可能執行節點程式碼，單純查看改走查詢入口。 | 3.6 → 4.3 | +0.7 |
| `get_scene_info` | 模型提示參數。有摘要範圍並導向單一 Prim 查詢。 | 指明回傳的 Stage 路徑、資產根及 Prim 數。依問題導向單一 Prim 或圖層查詢。 | 3.7 → 4.2 | +0.5 |
| `control_timeline` | 模型提示時機。stop 的重設行為已明列。 | 區分播放、暫停、停止重設及固定步進，明示時間與狀態保留差異。 | 4.0 → 4.5 | +0.5 |
| `set_human_action` | 目標及注視已有限制，idle 使用另一套 facing 欄位。 | 目標、注視和閒置分別描述預覽與實際發送。面向位置與面向 Prim 互斥。 | 4.5 → 3.9 | -0.6 |
| `get_lidar_config` | 只列設定，未提示與點雲的分工。 | 描述實際量程、視野與更新率，幀就緒及點雲走專用擷取工具。 | 3.7 → 4.3 | +0.6 |
| `get_script_policy` | 已揭露脫敏範圍，沒指定檢查時機。 | 在執行或重新載入前先查政策，歷史判定另查稽核紀錄。 | 3.7 → 4.4 | +0.7 |
| `create_sdg_job` | 說明偏重 randomizers，建立與開始的分工不明。 | 分離建立設定與開始擷取，說明支援的隨機化和預覽。 | 3.8 → 4.6 | +0.8 |
| `get_stage_composition` | 摘要與組合細節功能相近。 | 定位於編輯前後的圖層、引用、變體與語意查驗，分開摘要查詢。 | 3.9 → 4.2 | +0.3 |
| `robot_library` | 模型提示時機。已區分快取清單和重新掃描。 | 說明列出既有清單、重新掃描更新快取及建立實例的分工。 | 4.4 → 4.1 | -0.3 |
| `list_environments` | 未直接交代下一步如何使用清單。 | 只列可用環境，取得名稱後交給 load_environment。 | 3.8 → 4.4 | +0.6 |
| `delete_artifact` | 缺少單一控制代碼與批次清理的差異。 | 區分單一代碼永久刪除與批次清理，提示刪除後代碼失效。 | 4.1 → 4.9 | +0.8 |
| `delete_sensor` | 清理與驗證明確，與 delete_object 邊界仍可改善。 | 說明釋放相機或光達資源及檢查移除結果的專用流程。 | 4.2 → 4.3 | +0.1 |
| `set_variant_selection` | 未指向查詢有效選項的方法。 | 停止時間軸後預覽已知變體，從 readback.available 查可選名稱，套用後檢查目前選擇。 | 4.4 → 4.7 | +0.3 |
| `create_action_graph` | 範例比前提更突出，指令碼權限及既有 Graph 編輯分工不明。 | 區分建立和修改，指令碼來源與顯式節點圖不得混用。 | 4.7 → 4.7 | +0.0 |
| `reload_script` | 兩種模式清楚，但篇幅較長且缺少與 script_node_source 的區分。 | 分開檔案重新編譯及獨立執行，說明路徑副作用與單一節點操作。 | 4.5 → 4.3 | -0.2 |
| `step_simulation` | 雖有完整流程，固定步進的限制與教學案例反覆出現。 | 保留精確步數、停止或暫停前提與同步觀察，移除長篇步驟。 | 4.9 → 4.5 | -0.4 |
| `execute_script` | 替代方案和安全條件很完整，但常駐大量範例。 | 收斂為專用工具優先、權限、逾時、背景執行與關節控制限制。 | 4.9 → 4.9 | +0.0 |
| `spawn_human` | 有 NavMesh、部分失敗及重試限制，篇幅偏長。 | 精簡為場景、時間軸、NavMesh 及部分失敗後重試前的檢查。 | 4.9 → 4.7 | -0.2 |

## 前檢與輸出驗收

逐一核對 211 份 MCP stdio 清單，包括初始清單、19 個群組及 191 個操作。每個選定操作都比對了 discover_tools 與 tools/list 的說明、輸入規格與語意標註。所有清單都保持按需輸出。102 份輸出規格另以名稱查取。

70 組案例全部保留原判定，29 組通過，41 組拒絕，沒有派送場景操作。新規格能提早攔截其中 18 組。下列 4 組須交由整體前檢處理。

| 案例 | 為何須由前檢判斷 |
|---|---|
| massSwitch | 同一路徑在不同步驟由質量改成密度，切換步驟缺少明確的 body_type 與 collider_enabled。 |
| lidarNear | min_range_m 必須小於 max_range_m。 |
| jointMismatch | 關節選擇筆數與 values 長度必須相同。 |
| badFriction | 動摩擦係數不得高於靜摩擦係數。 |

84 份原先只標示 command 的輸出新增具名欄位。clone_object、transform_object、create_physics_scene、control_timeline 的正常成功回覆以 message 確認，規格指向後續查詢，沒有增加虛構的回讀欄位。所有成功欄位依動作、版本與結果選填。工具清單預設不帶 outputSchema，因此本機 lint 仍顯示 no-output-schema 提示。

## 新增的重疊候選

同一工具會在不同清單出現。按出現次數計，shadow-candidate 從 229 次增加至 244 次。去重後新增以下 12 組，原先以 preflight_plan 指向 apply_stage_batch 的一組解除。這類檢查比較參數所需成本，還須驗證便宜的工具能否完成相同操作。

| 工具 | 較低成本的候選 | 核對結果 |
|---|---|---|
| `apply_stage_batch` | `preflight_plan` | 批次編輯會改寫 Stage。preflight_plan 只檢查計畫，不派送。 |
| `light_config` | `discover_tools` | 建立或修改光源。查工具定義不會改寫場景。 |
| `script_node_source` | `query_prim` | 設定或重新載入節點程式，Prim 查詢只提供狀態。 |
| `set_human_behavior` | `query_prim` | 修改持續行為。單次動作或讀取 Prim 不會變更持續設定。 |
| `set_human_behavior` | `set_human_action` | 修改持續行為。單次動作或讀取 Prim 不會變更持續設定。 |
| `set_joint_drive_config` | `control_gripper` | 調整驅動增益或上限。夾爪命令及 Prim 查詢無法取代。 |
| `set_joint_drive_config` | `query_prim` | 調整驅動增益或上限。夾爪命令及 Prim 查詢無法取代。 |
| `set_physics_params` | `create_physics_scene` | 修改現有物理參數。建立物理場景或查定義皆不能取代。 |
| `set_physics_params` | `discover_tools` | 修改現有物理參數。建立物理場景或查定義皆不能取代。 |
| `start_job` | `query_prim` | 排程非同步工作。查詢 Prim 不會排程。 |
| `transform_object` | `delete_object` | 改變既有 Prim 的變換。刪除或查詢都無法移動物件。 |
| `transform_object` | `query_prim` | 改變既有 Prim 的變換。刪除或查詢都無法移動物件。 |

## 範圍與重現

- 離線回歸 844 項通過，排除會操作模擬器的 test_integration.py。Windows 的 10 項 Linux 啟動器測試經 Git Bash 執行，測試路徑轉為正斜線。
- Isaac Sim 當時為 stopped。此次核對涵蓋真實 MCP 協定、結構化回應、靜態 Schema、前檢與模擬回覆。尚未派送實際的物理、感測器或 ROS 2 任務。
- 可執行 scripts/check_mcp_quality.py 檢查大小預算、欄位與操作分支。測試案例見 [test_progressive_contracts.py](../../tests/test_progressive_contracts.py)，使用流程見[按需載入](PROGRESSIVE_DISCLOSURE.md)。
