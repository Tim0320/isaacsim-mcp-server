"""Local keyword discovery over the progressive catalog. Never executes or exposes aliases."""

from __future__ import annotations

import re
import unicodedata

from mcp.types import Tool

from .catalog import ALIASES, PRIMARY, READS
from .examples import example_for
from .schemas import variants

# The first word is the shared search term, not a new public tool name. Match
# longer Chinese phrases first so e.g. 重新啟動 is not interpreted as 啟動.
_TERMS = """
restart reboot relaunch 重啟 重启 重新啟動 重新启动 重新開機 重開 重開機 重啓
runtime 執行階段 執行環境 運行環境 運行時 运行时
status health 狀態 状态 健康
capabilities capability support 功能 能力 支援
connection 連線 连接
simulation simulating 模擬 仿真 模拟
scene 場景 场景
stage 舞台
prim prims 圖元
info information 資訊 信息
create new make build 建立 創建 创建 新增 新建
add 添加 加入 加上
delete remove 刪除 删除 移除
get query read inspect show check 查詢 查询 查看 讀取 读取 取得 獲取 获取 檢查
set configure modify edit change 設定 设置 配置 調整 修改 編輯 编辑 設置 施加
list enumerate 列出 清單 列表
clear 清空 清除
load 載入 加載 加载
unload 卸載 卸载
save saving 儲存 保存 存檔 另存 另存新檔
open 開啟 打開 打开 張開
close 關閉 关闭 閉合 夾緊
environment environments 環境 环境
composition 組合 组合
sublayer sublayers 子圖層 子层
reference 參照 引用 參考
payload 酬載 負載
variant 變體 变体
batch 批次 批量
semantic 語意 語義 语义
labels label 標籤 标签
attribute attributes 屬性 属性
geometry 幾何 几何
object objects 物件 物體 物体 對象 对象
cube box 方塊 方块 立方體 立方体 方盒
sphere 球體 球体
plane 平面
cylinder 圓柱 圆柱
transform move 移動 移动 變換 变换
position positions 位置 座標 坐标
rotation rotate 旋轉 旋转
scale resize 縮放 缩放
clone copy duplicate 複製 复制
physics 物理
body rigidbody rigid bodies 剛體 刚体
collider 碰撞體 碰撞器 碰撞体
collision 碰撞
group groups 群組 群组 群體 分組
mass weight 質量 质量 重量
density 密度
gravity 重力
params parameters 參數 参数
joint joints 關節 关节
fixed 固定
prismatic 滑動 移動副 稜柱
revolute 轉動
material materials 材質 材料 材质
apply bind 套用 綁定 绑定 應用
friction 摩擦 摩擦力
restitution bounce 彈性 弹性 回彈 恢復係數 恢复系数
color colour 顏色 颜色
roughness 粗糙度
light lights lighting 燈光 照明 灯光 光源
timeline 時間軸 时间轴
play resume 播放 繼續
stop 停止
pause 暫停 暂停
step stepping 步進 步进 單步
asset assets 資產 资产
import 匯入 导入 導入
search find 搜尋 搜索
generate generation 生成
spawn 產生 產出 放置
robot robots 機器人 机器人 機械手臂 機械臂 机械臂
library 目錄 資料庫
refresh 重新整理 刷新
velocity 速度
effort torque 力矩 扭矩
drive 驅動 驱动
controller controllers 控制器
gripper grippers 夾爪 夹爪 夾具
width 寬度 宽度 開度
base 底盤 底盘 底座
motion 運動 运动
ik 逆運動學 逆运动学 逆解
trajectory 軌跡 轨迹
plan planning 規劃 规划
execute run 執行 执行 運行 运行
cancel 取消
sensor sensors 感測器 传感器 傳感器
camera cameras cam 相機 相机 攝影機 鏡頭 摄像头
capture snapshot screenshot 拍照 截圖 截图 擷取 捕捉
image photo 影像 圖片 图像
depth 深度 深度圖 深度图
segmentation 分割
normals normal 法線 法线
calibration calibrate 標定 校正 校準 标定 內參 外參
lidar 雷射雷達 雷达 雷達 激光雷达
cloud 點雲 点云
artifact artifacts 產物 輸出檔 輸出檔案
cleanup 清理
graph graphs omnigraph actiongraph 動作圖 动作图 節點圖
node nodes 節點 节点
connect 連接 接線 连接節點
disconnect 斷開 中斷連接 解除連接
enabled enable disable 啟用 停用 启用 禁用
evaluate 評估 求值
publisher publish 發布 發佈 发布
clock 時鐘 时钟
workflow workflows 工作流程 工作流
sdg synthetic 合成資料 合成數據 合成数据
manifest 清冊
human humans person people pedestrian 人物 人員 行人 人類 人物角色
behavior behaviour 行為 行为
look 注視 看向
target 目標 目标
idle 待機 閒置
navmesh 導航網格 导航网格
bake 烘焙
job jobs task tasks 任務 工作 任务
start launch 啟動 啓動 启动 開始
background 背景 後台 后台
diagnostics 診斷 诊断
logs log 日誌 日志 紀錄 記錄
policy 政策 策略 權限
audit 稽核 審計 审计
script scripts python 腳本 脚本 程式碼
reload 重新載入 重載 重载
"""
_SYNONYMS = {}
for _line in _TERMS.strip().splitlines():
    _key, *_aliases = _line.split()
    _SYNONYMS.update(dict.fromkeys(_aliases, _key))
_CHINESE = sorted((s for s in _SYNONYMS if not s.isascii()), key=len, reverse=True)
_TOKEN = re.compile(r"[a-z0-9]+|" + "|".join(map(re.escape, _CHINESE)))
_IGNORE = {"the", "a", "an", "of", "for", "how", "to", "in", "on", "with", "and", "isaac", "sim", "isaacsim"}
_VERBS = {"get", "set", "list", "create", "delete", "add", "open", "close", "start", "stop", "cancel", "load", "save"}

# Concepts that do not occur in the actual name, selector or parameter spelling.
_EXTRA = {
    "get_runtime_status": "connection supervisor crash",
    "get_simulation_state": "timeline status",
    "query_prim": "object",
    "open_stage": "usd scene",
    "new_stage": "usd scene",
    "save_stage_as": "usd scene",
    "get_stage_composition": "sublayer reference payload",
    "get_physics_params": "gravity",
    "create_object": "cube sphere cylinder plane capsule cone xform",
    "physics_body_config": "collision",
    "material_definition": "friction",
    "control_timeline": "simulation start",
    "robot_library": "available",
    "get_joint_state": "robot position velocity effort",
    "compute_ik": "inverse kinematics",
    "capture_camera_output": "image depth rgb",
    "get_camera_calibration": "intrinsics extrinsics",
    "delete_sensor": "camera lidar",
    "read_artifact": "file",
    "get_replicator_status": "sdg",
    "spawn_human": "create",
    "start_job": "background",
    "job_control": "background status",
    "list_jobs": "background",
    "set_human_action": "walk",
}


def _words(text: str) -> frozenset[str]:
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", text).casefold()
    return frozenset(_SYNONYMS.get(w, w) for w in _TOKEN.findall(text) if w not in _IGNORE)


def _selectors(options: list[dict], words: frozenset[str]) -> dict:
    """Return only selectors shared by all best compatible projections."""
    if len(options) == 1:
        return dict(options[0])

    def relevance(key: str, value: str) -> int:
        tokens = _words(value)
        if value == "distance_to_image_plane" and "distance" not in words:
            return 0
        if key == "action" and "list" in words and value == "list":
            return 3
        return len(tokens & words) * (2 if key in {"action", "output_type"} else 1)

    best = 0
    shared = set()
    for option in options:
        score = sum(relevance(key, value) for key, value in option.items())
        if score > best:
            best, shared = score, set(option.items())
        elif score == best:
            shared.intersection_update(option.items())
    return dict(sorted(shared))


class SearchIndex:
    """Built once per server from the same tools and valid views used for loading."""

    def __init__(self, catalog: dict[str, Tool]):
        self.catalog = catalog
        self.options = {}
        self.weights = {}
        for name, tool in catalog.items():
            options = list(variants(tool))
            self.options[name] = options
            fields = tool.inputSchema["properties"].keys() - {"command_id", "idempotency_key", "preview"}
            values = {v for option in options for key, v in option.items() if key != "command_type"}
            scores = {}
            for weight, text in (
                (2, PRIMARY[name]),
                (3, " ".join(fields)),
                (5, " ".join(values)),
                (6, _EXTRA.get(name, "")),
                (8, name),
            ):
                scores.update(dict.fromkeys(_words(text), weight))
            self.weights[name] = scores
        self.vocabulary = set().union(*self.weights.values())

    def find(self, query: str, group: str | None, limit: int) -> tuple[dict, str]:
        text = unicodedata.normalize("NFKC", query).strip()
        if not text:
            raise ValueError("query must contain non-whitespace text")
        exact = ALIASES.get(text.casefold(), text.casefold())
        words = _words(text.replace("旋轉關節", " revolute joint ").replace("旋转关节", " revolute joint "))
        if "start" in words and words & {"timeline", "simulation"}:
            words |= {"play"}
        if "restart" in words:
            words -= {"simulation"}
        if words & {"cube", "sphere", "cylinder", "cone", "capsule", "plane"} and words & {
            "delete",
            "clone",
            "transform",
            "get",
            "list",
        }:
            words = (words - {"cube", "sphere", "cylinder", "cone", "capsule", "plane"}) | {"object"}
        if "body" in words and words & {"add", "create", "apply"}:
            words |= {"set"}
        if words & {"friction", "restitution"}:
            words |= {"physics", "material"}
        if words & {"pbr", "physics"} and "material" in words and "set" in words:
            words |= {"create"}
        # Expand incomplete English words only when no exact keyword exists.
        terms = words & self.vocabulary
        if not terms:
            terms = {v for w in words if len(w) >= 3 for v in self.vocabulary if v.startswith(w)}
        subject = terms - _VERBS or terms
        ranked = []
        for name, scores in self.weights.items():
            if group and PRIMARY[name] != group:
                continue
            if exact in self.weights:
                if name != exact:
                    continue
            elif not subject.intersection(scores):
                continue
            hits = terms.intersection(scores)
            # Prefer a general status query to a lookup requiring a job or object ID
            # when the user requests a topic without a particular operation.
            overview = name in READS and not self.catalog[name].inputSchema.get("required")
            ranked.append(
                (
                    -len(subject & hits),
                    -len(hits),
                    len(terms) == 1 and not overview,
                    -sum(scores[w] for w in subject & hits),
                    -sum(scores[w] for w in hits),
                    name not in READS,
                    name,
                )
            )
        # Suppress partial overlaps when all the requested terms match a tool.
        # A query for "save scene" should not also offer to clear the scene.
        complete = [row for row in ranked if -row[1] == len(terms)]
        ranked = complete or ranked
        matches = []
        for *_, name in sorted(ranked)[:limit]:
            selectors = _selectors(self.options[name], words)
            matches.append(example_for(self.catalog, name, selectors, words))
        zh = any("\u3400" <= c <= "\u9fff" for c in text)
        return {"matches": matches, "total": len(ranked)}, _instructions(matches, zh)


def _instructions(matches: list[dict], zh: bool) -> str:
    if not matches:
        return "查無符合的工具。試試其他關鍵字或省略群組。" if zh else "No matches. Try other keywords or omit group."
    note = (
        "選一筆，確認授權並替換範例值。有 prepare 時先送出，前檢須 valid=true。刷新清單後依 example 呼叫。"
        if zh
        else "Choose one example. Confirm authorization and replace sample values. Send prepare if present, require valid=true for preflight, refresh tools/list, then send example."
    )
    if any(m["name"] == "runtime_control" for m in matches):
        note += (
            " 重啟前先停止時間軸並確認 save。true 搭配 save_path=null 寫回原檔，未命名則產生新檔。指定新路徑可另存。false 放棄變更。"
            if zh
            else " Stop playback and confirm save before restarting. True + null saves in place or generates a path for an unnamed stage. A new path saves a copy. False discards edits."
        )
    return note
