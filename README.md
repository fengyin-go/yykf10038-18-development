# 生态巡护协同台

保护站、巡护员和管理局协同记录巡护路线、上报动植物观测、跟踪违法线索、评估栖息地变化并进行年度统计归档。

这是一个前后端分离的管理平台：前端 Vue 3 + Vite + TypeScript，后端 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/data/modules.ts              18个业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/base.py     共享服务骨架
│   └── app/store.py          内存数据仓库与示例数据
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 巡护路线 | `patrol_route` | 路线 | 路线名称、覆盖区域、路线长度 |
| 物种观测 | `observation` | 观测记录 | 观测物种、观测数量、发现位置 |
| 违法线索 | `illegal_clue` | 线索 | 线索编号、违法类型、发现地点 |
| 栖息地评估 | `habitat` | 评估记录 | 评估区域、植被覆盖率、水源情况 |
| 红外相机 | `camera_trap` | 相机 | 相机编号、安装位置、安装日期 |
| 样本采集 | `sample` | 样本 | 样本编号、样本类型、采集地点 |
| 突发事件 | `incident` | 事件 | 事件类型、发生地点、发生时间 |
| 社区共管 | `community` | 共管记录 | 社区名称、共管区域、共管事项 |
| 装备管理 | `equipment` | 装备 | 装备名称、型号规格、配备人员 |
| 培训管理 | `training` | 培训记录 | 培训主题、培训对象、培训日期 |
| 气象记录 | `meteorology` | 气象数据 | 记录站点、气温、降水量 |
| 防火监测 | `fire_prevention` | 监测记录 | 监测区域、监测方式、火险等级 |
| 访客管理 | `tourism` | 访客 | 访客姓名、到访日期、到访区域 |
| 科研合作 | `research` | 合作项目 | 项目名称、合作单位、研究方向 |
| 种质保存 | `seed_bank` | 保存记录 | 物种名称、采集地点、采集数量 |
| 资金使用 | `funding` | 资金单 | 资金编号、资金来源、拨付金额 |
| 年度报告 | `report` | 报告 | 报告年份、报告类型、报告内容 |
| 志愿者管理 | `volunteer` | 志愿者 | 姓名、专业背景、服务领域 |
| 疫病监测 | `disease` | 监测记录 | 监测物种、疑似症状、样本送检 |
| 植被恢复 | `restoration` | 恢复记录 | 恢复区域、恢复面积、种植物种 |

## 证据办理包（违法线索离线移交）

违法线索的常规导出只是清单，不能作为断网现场的交接凭证。新增的证据办理包把
线索、关联线路、取证材料和接收方冻结成一份离线文件，接收单位在纸面逐份签名，
回站后由接收窗口按纸联登记签回，再办理审核移交。

| 能力 | 端点 |
| --- | --- |
| 出具办理包（冻结线路/证据/接收方快照） | `POST /api/evidence/packages` |
| 按线索、线路、交接号查询办理包 | `GET /api/evidence/packages` |
| 按出包当时回查快照 | `GET /api/evidence/packages/{交接号}` |
| 下载离线交接文件（内容稳定可重试） | `GET /api/evidence/packages/{交接号}/download` |
| 下载记录（可用纸联编号找回原出包文件） | `GET /api/evidence/downloads?slip_no=...` |
| 登记纸面签回（核验接收单位、同一纸联只记一次） | `POST /api/evidence/signoffs` |
| 查看签回记录（明确签的是哪一版文件） | `GET /api/evidence/signoffs` |
| 更正取证材料说明（版本递增，旧快照不变） | `POST /api/evidence/materials/{材料编号}/revise` |
| 移交条件核对（逐份说明沿用/待补正） | `GET /api/evidence/clues/{id}/readiness` |
| 审核移交（走线索动作，绑定最新包签回） | `POST /api/illegal_clue/{id}/actions` + `{"action":"审核移交"}` |

规则要点：

- 出包后线路、证据材料、接收方都记录在 `snapshot` 里，后续更正不影响历史包；
  同一线索再次出包版本递增，旧包 `superseded_by` 指向新包，可按原交接号回查。
- 签回记录绑定 `交接号 + 包版本 + 内容指纹`，同一交接号 + 同一纸联的重复提交只记一次；
  补签未签材料合并到同一纸联，不新增记录。
- 签收登记和审核移交都会核验接收单位，其他单位不能使用同一文件办理。
- 新包只要求“被更正过的材料”重新签回；未修改材料按
  `材料编号 + 版本 + 内容指纹` 从同一接收单位的旧包签回沿用。
  任一材料未生效时整单维持待补正，不能办理正式移交。

前端入口：违法线索列表的“证据与移交”进入线索详情，可出包、更正材料、核对并审核移交；
侧栏“证据办理包”按线路查看/下载出包文件；“签回接收窗口”登记纸联并可按纸联编号找回原件。

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 每个业务模块的领域逻辑位于 `backend/app/services/`。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。
