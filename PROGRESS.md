# 开发记录与接续清单

上游为 allenx555/MaaSVWB 的 3ef3526。保留 246 个上游提交。本分支是可运行的 Windows 测试版，未发布 V3.0 标签。详细的开发次序见 git log。相关代码经过检查，尚未逐行审读全部上游文件。

## 已落地

| 模块 | 入口及状态 |
|---|---|
| 环境与原版基线 | .NET SDK 10.0.405、Python 3.12.10、maafw 5.12.3、PP-OCRv6 small，保留上游执行路径 |
| 导入与索引 | agent/coach/store.py 从本地 2.2 HTML 解析固定数据，不执行脚本。保留 38 个收起或换牌样本、6 个展开样本、HUD 数字特征和卡组描述。只在本地包提供标定库 |
| 识别 | agent/coach/vision.py 用 OpenCV 定位、OCR 与卡名索引匹配。独立记牌器通过 agent/runtime/tracker_runner.py 提供帧，只有开启跟随后才处理 |
| 状态 | agent/coach/service.py 保存连续确认的可见字段、历史事件和建议。GameState 是用于伤害搜索的不可变状态子集。截图不落盘，角色或费用冲突时留空 |
| 战术 | agent/coach/tactics.py 使用上游 BattleState 与 damage_after，支持六个模式，搜索预算 350 毫秒，合并相同状态。计算范围见 COACH.md |
| 数据 | SQLite 保留上游快照标识、别名、卡图 ID、规则状态与公开牌表。版本更新后再执行 sync 可写入新版本。库中共 2,177 条索引记录，其中 2,109 条有名称。6 条部分支持，2,171 条未进入专项模拟。卡图包 1,132 张 |
| 训练 | agent/coach/arena.py、train.py 提供离线双人直伤练习、多进程与 PyTorch 策略和价值头。断点与排序模型分离，未自动替换已有策略 |
| 前端 | gui/MaaSVWB.Desktop/Views 下 CoachView、TrainingView，保留原有页面。ProjectLocator 增加非默认盘符的 MuMu 安装记录查询 |

## 从源码启动

Windows x64 已有 Python 3.12、.NET 10 SDK 时，在仓库根目录执行。首个环境准备完成后可离线运行。安装依赖时如需 CPU 版 PyTorch，先从 CPU wheel 源安装 torch。已交付的便携版无需执行本节。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install torch --index-url https://download.pytorch.org/whl/cpu
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt -r requirements-coach.txt
.\.venv\Scripts\python.exe tools/setup_ocr.py
.\.venv\Scripts\python.exe -X utf8 tools/run_coach.py sync
dotnet build gui/MaaSVWB.Desktop
dotnet run --project gui/MaaSVWB.Desktop
```

导入旧版标定可以执行以下命令。没有旧版文件时仍可用中文 OCR 和手工试算。GitHub 仅提供代码和文档，本地的标定数据、模型、数据库和评估材料随 Win64 包交付。

```powershell
.\.venv\Scripts\python.exe -X utf8 tools/run_coach.py sync "$HOME\Downloads\MuMu-Coach-2.2-beta\Coach.html"
.\.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests -p test_coach.py
dotnet run --project gui/MaaSVWB.Desktop.IntegrationTests -- . .venv/Scripts/python.exe --tracker
```

测试用 MCP 离线设备跟随上游新增的 attack_result 条件进行调整。手动动作测试剔除只适用于解法的结算字段。未放宽正式执行器的前置及结算检查。全套 Python 测试见 VERIFICATION.md。

## 变更记录

1. 从 main 基线配置双远程并验证构建。移植 MuMu 2.2 样本解析、SQLite 及伤害模式。
2. 增加专项训练、历史模型评估、双帧过滤和 Avalonia 前端。修订原版测试设备，防止把基础费用显示为现费。
3. 增加非默认盘符的 MuMu 发现、独立的游戏窗口采集和 --coach 直连入口。agent/coach/window.py 使用原版游戏窗口筛选与 FramePool 获取画面，不改变原版输入坐标或分辨率校验。

## 尚未验收

- V1.1–1.4 仍需展开、换牌、单卡放大、衍生选择、多皮肤、不同客户端实战样本。职业、进化、倒数、护符、攻击权、剩余时间等不完整。暂未迁移浏览器私有经验库或人工纠错持续标定。
- V1.5–2.0 仍需核准各版本规则。当前只覆盖六个投影，不提供全卡牌效果结算或完整牌组对战。未实现七职业策略、全局解场、MCTS 或 ISMCTS。
- V2.1–2.3 仅完成专项自对弈及静态基线与历史策略评估。未验证 CUDA 实机、排名对局、职业胜率、跨牌组泛化或与原版完整策略对抗。
- V2.4–2.5 目前只做记录、查阅及按公开卡筛选牌组。未自动解释整局失误、验证真实标签、训练对手模型、采集网络攻略或自动晋级。
- V3.0 待端到端实战验收、完整安装升级测试和更多设备兼容性检查。悬浮窗仅实现置顶、透明度与移动。未实现鼠标穿透、牌面箭头和全局热键。
