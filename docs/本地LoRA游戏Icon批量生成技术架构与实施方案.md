# 本地 LoRA 游戏 Icon 批量生成技术架构与实施方案

> 文档状态：项目立项 / 技术实施方案  
> 版本：v1.1  
> 更新日期：2026-08-18  
> 适用对象：游戏项目制作人、美术负责人、技术美术、AI 工程、平台工程、法务与信息安全  
> 建设范围：2D 游戏 Icon 的本地训练、批量生成、质量检查、人工审核、版本治理与资产入库  
> 目标路线：本地开放权重模型 + 项目 LoRA + ComfyUI + 本地批处理服务  
> 明确排除：GPT Image 2、AthenAI、Recraft 及其他云端图像生成 API 不进入本项目目标生产架构  
> v1.1 变更：补充训练前本地自动初标、词表编译、分层抽检与数据集冻结门禁，明确标注不在 LoRA 训练循环中进行

---

## 1. 执行摘要

项目组的核心需求不是“偶尔生成一张好看的图”，而是建立一条可以长期生产的 Icon 流水线：风格必须能够固定，风格升级时能够重新训练和灰度发布，一次可以提交约 50 个内容各不相同的 Icon 需求，普通资产由系统稳定保底，高价值或高难度资产再转人工精修。

本方案推荐以 **SDXL 1.0 架构的开放权重基础模型或经法务批准的 SDXL 衍生 Checkpoint** 为底座，训练项目专属的 **ProjectStyle LoRA**。只有当宝箱、武器、药水、技能等类别存在稳定且显著的结构问题时，才增加 Category LoRA，不在首期无差别拆分大量小模型。

生产系统由七部分构成：

1. **需求与规范中心**：以 Excel/CSV/JSON 接收一批不同 Icon 的要求，并转换为标准任务。
2. **任务编排与队列**：负责校验、排队、重试、断点恢复、优先级和 GPU 调度。
3. **本地生成工作流**：通过 ComfyUI API 调用基础模型、LoRA、参考图控制和确定性后处理。
4. **自动质量门禁**：检查透明背景、裁切、构图、重复、风格相似度、小尺寸可读性和禁用内容。
5. **批量审核台**：按批次查看候选、比较参考图、批准、驳回、要求重生成或转人工。
6. **资产与模型注册中心**：记录资产版本、模型哈希、Prompt、Seed、LoRA 版本、审核人与授权信息。
7. **训练与评测流水线**：清洗授权数据、本地自动初标与抽检、训练 LoRA、运行固定 Benchmark，并以受控方式发布到生成机。

建议采用训练机与生成机分离的双机模式：训练机负责数据处理、训练、Benchmark 和发布；生成机长期运行稳定版 ComfyUI，为批量生产提供可预测的吞吐。两台机器通过共享模型注册目录交换“已批准”模型，但模型实际推理时复制到本地 NVMe，不直接从 HDD 或网络盘加载。

本方案按**从零建设**估算和设计，不假设已经部署 ComfyUI、Python、模型、工作流、训练环境、批量服务或资产库。基础环境、通用图像节点、本地 SDXL 工作流、LoRA 训练、质量评测、批量任务、审核入库和模型治理均属于项目交付范围。

从零建设工作量预计为 **49～75 人天**。建议对外按 **50～75 人天**进行项目规划，并为数据授权、风格确认、硬件到货和多轮美术反馈预留额外日历缓冲。自动初标降低逐张手写 Caption 的成本，但仍需建设本地打标链路和抽检门禁，不能从数据治理中省略。

本方案的成功标准不是“Demo 能出图”，而是用 50 个代表性真实需求进行盲测后，在锁定模型版本和生成参数的条件下，实现可复现批量生产、可统计的通过率、可追溯的资产记录和可回滚的模型发布。

---

## 2. 需求理解与边界

### 2.1 项目组需求

| 需求 | 技术含义 | 方案响应 |
|---|---|---|
| 有自己的品质和风格要求 | 不能只依赖 Prompt；需用项目数据固定颜色、材质、描边、光照与构图 | ProjectStyle LoRA + 固定基础模型 + 风格 Benchmark |
| 风格和品质会迭代 | 模型、数据、参数和评测集必须有版本，不能覆盖式更新 | Model Registry + 数据集版本 + 灰度发布 + 一键回滚 |
| 需求量大 | 不能逐张在 ComfyUI 画布操作 | CSV/Excel/JSON 批量任务、队列、断点恢复、并发 Worker |
| 例如一次生成 50 个不同箱子 | 每个资产拥有独立描述、参考图、禁用项和候选数 | 一批多任务协议；每项独立 Seed、状态与输出目录 |
| AI 至少保底，高要求的人工处理 | 系统必须分级，而不是只有通过/失败 | A/B/C 质量分层，自动建议放行、返修或转人工 |
| 倾向本地工作流 | 素材、模型、结果和日志不出本地网络 | 本地推理、本地训练、本地存储；不依赖云端生成 API |

### 2.2 建设目标

- 把一份包含 50～200 条 Icon 需求的表格一次性提交到生产队列。
- 每条需求自动产生 4～8 个候选，并允许按规则自动补采样。
- 同一项目的配色、材质、描边、视角、光影和背景规范保持稳定。
- 支持文本生成、参考图引导、轮廓/线稿控制和局部重绘。
- 自动生成 512/256/128/64/32 像素交付版本和完整元数据。
- 对失败任务单独重试，不重复计算已完成资产。
- 新 LoRA 只能在固定 Benchmark 通过并经美术负责人批准后进入生产。
- 任意批准资产可以追溯到输入需求、数据规范、基础模型、LoRA、工作流、Prompt、Seed 与审核记录。

### 2.3 首期非目标

- 不承诺 AI 完全替代资深原画或 UI 美术。
- 不允许机器评分直接把资产合入正式游戏分支；机器只负责门禁和推荐。
- 不在首期同时建设所有 2D 资产类型；先聚焦方形或近方形物品、技能和道具 Icon。
- 不训练完整基础模型，不做大规模从零预训练。
- 不把未经授权的商业游戏 Icon、Civitai 图片或来源不明素材用于正式训练。
- 不接入 Image 2、AthenAI、Recraft 或其他云端生成服务。
- 不把 ComfyUI 直接暴露到互联网或开放任意脚本执行能力。

### 2.4 关键约束

- “SDXL 1.5”不是 Stability AI 发布的官方基础模型名称。社区模型版本号中的 1.5 不能与 SD 1.5 混淆。本项目统一以模型文件 SHA-256 和 Model Manifest 识别模型。
- 首期默认采用 SDXL 1.0 架构。可评测法务批准的 SDXL 衍生 Checkpoint，但 LoRA 训练和生产推理必须绑定同一底模家族与明确版本。
- D 盘 500GB 适合启动和生成机热数据，不适合长期承载训练数据、训练缓存和全部历史模型。正式训练机需额外配置 2～4TB NVMe。
- E 盘约 2TB HDD 用于冷数据、历史模型和批准资产归档；不作为在线模型加载盘和训练缓存盘。

---

## 3. 总体技术架构

```mermaid
flowchart LR
    U["项目组 / 美术负责人"] --> P["批量提交与审核门户"]
    A["Agent / 自动化脚本"] --> API["Icon Orchestrator API"]
    P --> API
    API --> V["任务校验与 Prompt 模板"]
    V --> DB[("任务与元数据数据库")]
    V --> Q["本地任务队列"]
    Q --> W1["生成 Worker 1"]
    Q --> W2["生成 Worker N"]
    W1 --> C["ComfyUI API"]
    W2 --> C
    C --> M["SDXL Checkpoint + ProjectStyle LoRA"]
    C --> R["IP-Adapter / ControlNet / Inpaint 可选控制"]
    C --> O["候选图与生成元数据"]
    O --> PP["确定性后处理"]
    PP --> QA["自动 QA 与质量分级"]
    QA --> P
    P -->|批准| AR["资产注册与多尺寸入库"]
    P -->|重生成| Q
    P -->|高要求| H["人工精修队列"]
    AR --> UE["UE5 / 项目资产库"]

    T["训练机：数据治理与 LoRA 训练"] --> B["固定 Benchmark"]
    B --> MR["Model Registry"]
    MR -->|批准后发布| M
```

### 3.1 架构分层

| 层级 | 主要职责 | 推荐实现 |
|---|---|---|
| 交互层 | 批量提交、状态查询、候选对比、批准/驳回、模型报告 | PoC 可用轻量 Web UI；生产建议独立审核门户 |
| 编排层 | 任务拆分、参数校验、队列、优先级、重试、断点恢复 | Python + FastAPI；Worker 通过 ComfyUI HTTP/WebSocket API 调度 |
| 生成层 | 文生图、图生图、结构控制、局部重绘、候选采样 | ComfyUI + SDXL + 项目 LoRA + 可选 IP-Adapter/ControlNet |
| 加工层 | 抠图、居中、留白、尺寸变体、色彩空间和 PNG 校验 | 项目自研 ComfyUI 节点 + 独立 Python 图像处理模块 |
| 质检层 | 硬规则、风格评分、语义评分、重复检测、小尺寸可读性 | Pillow/OpenCV + OCR + 感知哈希 + 本地视觉编码器 |
| 资产层 | 版本、哈希、元数据、批准记录、入库状态 | 文件资产库 + PostgreSQL；PoC 可从 SQLite 起步 |
| 训练层 | 数据版本、自动初标、Caption 抽检、LoRA 训练、对照实验、发布 | `sd-scripts` 为推荐训练基线；本地 VLM/Tagger 做初标；OneTrainer 可作实验界面 |
| 运维层 | GPU 监控、日志、吞吐、失败率、磁盘配额、备份 | 结构化日志 + 本地监控；关键报告随批次归档 |

### 3.2 控制面与数据面

- **控制面**保存批次、任务、状态、模型版本、工作流版本、审核记录和统计指标。它不直接保存大图片。
- **数据面**保存参考图、候选图、批准图、多尺寸交付文件、训练数据、模型权重和 Benchmark 结果。
- 数据库记录文件相对 URI 和 SHA-256，不把本地绝对路径硬编码进业务协议，以便未来迁移到 NAS 或对象存储。
- 单机 PoC 可以使用 SQLite；进入多人协作和双机后切换 PostgreSQL。图片仍保存在本地文件系统或 SMB 文件共享中。

### 3.3 训练与生成分离

```mermaid
flowchart TB
    subgraph Train["训练机"]
        D1["授权训练数据"] --> C1["清洗 / 去重"]
        C1 --> C2["本地自动初标 / 词表编译 / 抽检"]
        C2 --> L1["LoRA 训练实验"]
        L1 --> E1["固定 Benchmark"]
        E1 --> G1{"美术与技术门禁"}
    end
    G1 -->|通过| REG["共享 Model Registry：Approved"]
    G1 -->|不通过| C1
    REG --> CP["校验哈希并复制"]
    subgraph Gen["生成机"]
        CP --> HOT["本地 NVMe 热模型目录"]
        HOT --> CF["稳定版 ComfyUI Worker"]
        CF --> PROD["批量生产"]
    end
```

训练机可频繁试验，但不能直接修改生成机当前加载的模型。每次发布生成不可变的版本目录与 Manifest，生成机在没有活动任务时完成校验、切换和预热；出现质量回退时，切回上一批准版本。

---

## 4. 核心技术选型

### 4.1 基础模型

首期推荐使用 **SDXL 1.0 架构**，原因如下：

- 1024 像素原生训练和生成，适合复杂材质、体积光和细节较多的 Icon。
- ComfyUI、LoRA、ControlNet、IP-Adapter、训练脚本与社区工具链成熟。
- 24GB 显存可以完成合理配置下的 LoRA 训练与高吞吐推理。
- 开放权重便于本地部署、固定哈希、离线复现和项目数据隔离。

底模不能仅凭公开样图决定。正式选择流程为：

1. 法务先筛选可用于目标商业场景的 SDXL 基础或衍生 Checkpoint。
2. 每个候选模型用同一组 50 条需求、同一候选数和相近推理预算盲测。
3. 比较未训练基线、同一训练集 LoRA 后的通过率、风格贴合度、结构稳定性和吞吐。
4. 固定胜出模型的来源、许可证、SHA-256、VAE、CLIP 与推理参数。
5. 后续 LoRA 只能声明其兼容底模；不得用“文件名相同”替代哈希验证。

建议保留一个官方 SDXL 1.0 Base 作为可比较基线，并最多选择 2 个经法务批准的衍生 Checkpoint 进入首轮评测。首期不把 SD3.5、FLUX、Qwen-Image 等架构混入同一生产链；它们可以在后续以独立 Benchmark 支线评估，不能悄然替换生产底模。

### 4.2 LoRA 策略

推荐模型结构：

```text
SDXL 基础或批准的衍生 Checkpoint
├─ ProjectStyle LoRA（首期必选）
│  └─ 固定配色、材质、描边、光照、视角、构图和整体完成度
└─ Category LoRA（按 Benchmark 证据选用）
   ├─ Chest
   ├─ Weapon
   ├─ Potion
   └─ Skill
```

原则：

- 先训练一个跨类别 ProjectStyle LoRA，避免模型数量失控。
- 只有某一类别在相同风格 LoRA 下持续出现结构性失败，且有足够授权数据时，才训练 Category LoRA。
- 风格 LoRA 和类别 LoRA 同时加载时，总权重必须通过网格搜索确定，不能默认都设为 1.0。
- 每个 LoRA 都必须绑定训练数据版本、底模哈希、训练配置、推荐权重区间和 Benchmark 报告。
- Civitai 等公开 LoRA 仅用于技术可行性和视觉参考，不作为正式生产权重，也不默认具有可商用训练数据来源。

### 4.3 训练工具

推荐以 [`kohya-ss/sd-scripts`](https://github.com/kohya-ss/sd-scripts) 的可版本化配置和命令行作为生产训练基线。它便于保存训练配置、复现实验和自动生成报告。可使用 [OneTrainer](https://github.com/Nerogar/OneTrainer) 做交互式实验，但进入正式训练后仍需导出并冻结完整配置。

训练环境不得与生成机的稳定环境共用一个可随意升级的 Python 目录。CUDA、PyTorch、xFormers/SDPA、训练脚本提交号、驱动版本都写入 Training Run Manifest。

### 4.4 推理与工作流

推理采用 [ComfyUI](https://github.com/comfyanonymous/ComfyUI)，但 ComfyUI 只作为图执行引擎，不承担完整生产管理。

首期需要建设四套本地工作流：

1. `01_Local_SDXL_Icon_Text2Image`：文本批量生成。
2. `02_Local_SDXL_Icon_Reference`：参考图通过 IP-Adapter 或图生图真实接入 Conditioning。
3. `03_Local_SDXL_Icon_Structure_Control`：线稿、轮廓、深度或边缘 ControlNet 控制。
4. `04_Local_SDXL_Icon_Inpaint_Refine`：对选中候选进行遮罩局部重绘。

每套工作流都必须包含：

- Checkpoint Loader；
- LoRA Loader，显示项目、版本和权重；
- 正向/负向 Prompt 模板；
- 可选参考控制，且连线必须真正进入采样 Conditioning；
- 固定尺寸、Sampler、Scheduler、Steps、CFG 和 Seed 参数入口；
- 候选批次预览与单候选选择；
- 背景处理、居中、留白和多尺寸输出；
- 自动 QA；
- 批次号、资产号、模型哈希和工作流版本写入元数据；
- 人工批准后才执行正式入库。

### 4.5 参考图与结构控制

参考图不是“上传节点存在”就算支持。系统必须记录参考图实际影响生成的路径：

- 风格参考：使用 SDXL 兼容的 [IP-Adapter](https://github.com/tencent-ailab/IP-Adapter)，并记录权重、开始/结束步和参考图哈希。
- 轮廓或构图：使用 SDXL 兼容 ControlNet Canny/Lineart/Depth，记录预处理器和控制强度。
- 保留原图大结构：使用 img2img，并控制 Denoise。
- 局部修改：使用遮罩 Inpaint；遮罩也要纳入任务和结果哈希。
- 对风格已由 ProjectStyle LoRA 固化的任务，参考图默认只约束主体结构，防止把其他项目的风格带入结果。

### 4.6 批量服务

推荐实现本地 `Icon Orchestrator`，对上提供稳定 API，对下调用 ComfyUI：

- FastAPI：任务接口、参数校验、状态查询和审计。
- PostgreSQL：批次、资产、生成尝试、审核与模型记录；PoC 可先用 SQLite。
- Redis + RQ/Celery 或具备等价能力的本地队列：优先级、Worker、重试和任务锁。
- ComfyUI API/WebSocket：提交工作流、监听进度和接收输出。
- 文件系统：图片、模型和训练数据；数据库只保存索引和哈希。

首期不要求 Kubernetes。两台消费级工作站使用 Windows 服务或受控 BAT 启动器即可。只有 Worker 数量和项目数明显增加后，再评估容器编排。

---

## 5. 端到端生产流程

### 5.1 批量生成主流程

```mermaid
stateDiagram-v2
    [*] --> Draft
    Draft --> Validated: 字段、参考图、词表校验
    Validated --> Queued: 创建生成计划
    Queued --> Generating: GPU Worker 领取
    Generating --> AutoQA: 候选生成与后处理完成
    Generating --> RetryableFailed: 可重试故障
    RetryableFailed --> Queued: 指数退避/人工重试
    AutoQA --> Review: 至少一个候选达到审核门槛
    AutoQA --> Rejected: 全部候选触发硬失败
    Review --> Approved: 人工批准
    Review --> Queued: 调参后重生成
    Review --> HumanRefine: 转人工精修
    Approved --> Published: 多尺寸入库与登记
    HumanRefine --> Published: 人工交付并登记
    Rejected --> [*]
    Published --> [*]
```

操作步骤：

1. 制作人或美术把 50 个 Icon 需求填入模板，每一行是一项资产。
2. 系统校验必填字段、命名、参考图路径、授权状态、禁用词和尺寸规范。
3. Prompt 编译器把结构化字段转换为项目模板；原始需求与最终 Prompt 同时保存。
4. 调度器按复杂度、优先级和显存预算拆分任务，为每项生成 4 个首轮候选。
5. 候选经过透明化、居中、留白、色彩空间和多尺寸预览处理。
6. 自动 QA 删除硬失败候选，并按风格、语义、小尺寸可读性和重复度排序。
7. 如果没有候选达到审核门槛，系统在规则允许范围内最多自动补采样 1～2 轮；不得无限重试。
8. 审核台展示参考图、全部候选、32/64/128 像素预览、QA 说明和生成成本。
9. 美术选择批准、重生成、局部重绘或转人工。
10. 批准结果写入不可变版本目录，并更新资产目录与 UE5 导入状态。

### 5.2 单资产候选策略

推荐默认策略：

- 首轮 4 个 Seed，快速筛除明显结构问题。
- 若最高分低于审核阈值，改变 Seed 再生成 4 个，不自动改变风格 LoRA 版本。
- 若语义正确但局部有缺陷，选中候选进入 Inpaint，不从头重生。
- 若构图多次漂移，升级为参考图或 ControlNet 任务。
- 连续两轮仍失败则进入人工或专项模型改进池，不继续消耗 GPU。

### 5.3 质量分流

| 等级 | 定义 | 处理方式 |
|---|---|---|
| A：生产候选 | 硬门禁通过，风格/语义/小尺寸评分达到阈值 | 进入人工快速批准；仍不自动发布 |
| B：可返修 | 主体和风格基本正确，局部细节、背景或裁切可修 | Inpaint、确定性后处理或人工轻修 |
| C：不合格 | 语义错误、结构崩坏、风格漂移、重复或违规 | 自动拒绝；统计失败原因并进入模型改进池 |

### 5.4 风格迭代流程

1. 收集已批准资产、人工返修结果和明确的驳回原因。
2. 数据管理员创建新数据集版本，必要时重新自动初标并抽检，不直接修改旧版本。
3. 训练机基于同一底模创建新的 LoRA Candidate。
4. 在固定 Benchmark 上比较当前生产版和 Candidate，使用相同 Seed 组与推理预算。
5. 美术负责人进行盲评，技术负责人检查稳定性、速度、显存与失败分布。
6. 达标模型进入 Staging，在少量真实任务中灰度；未达标模型归档，不进入生成机。
7. 批准后发布为 Production；上一版本保留，可随时回滚。

---

## 6. 批量任务与数据协议

### 6.1 Excel/CSV 提交字段

| 字段 | 必填 | 示例 | 说明 |
|---|---:|---|---|
| `batch_id` | 是 | `CHEST_20260818_A` | 批次唯一标识 |
| `asset_id` | 是 | `icon_chest_iron_001` | 项目资产唯一标识，不使用中文与空格 |
| `category` | 是 | `chest` | 用于模板、评测和可选 Category LoRA |
| `subject` | 是 | `重型铁制宝箱` | 主体语义 |
| `variant` | 否 | `冰霜附魔、闭合` | 变体要求 |
| `materials` | 否 | `黑铁、蓝色水晶` | 材质约束 |
| `composition` | 否 | `3/4 俯视、居中` | 构图、角度和朝向 |
| `style_profile` | 是 | `project_a_icon_v3` | 风格模板版本 |
| `reference_uri` | 否 | `refs/chest/iron.png` | 参考图 URI；必须有授权记录 |
| `reference_mode` | 否 | `structure` | `style/structure/img2img/inpaint` |
| `mask_uri` | 否 | `masks/chest/iron.png` | 局部重绘遮罩 |
| `must_have` | 否 | `双锁扣;蓝色符文` | 必须出现的视觉要素 |
| `must_not_have` | 否 | `文字;金币;人物` | 禁用要素 |
| `candidate_count` | 是 | `4` | 首轮候选数，受上限控制 |
| `priority` | 是 | `normal` | `low/normal/high` |
| `due_date` | 否 | `2026-08-21` | 用于排序，不覆盖高优先级规则 |
| `owner` | 是 | `team_a` | 需求归属 |
| `data_clearance` | 是 | `internal` | 数据分级 |

表格导入后转换为 JSON；任何自动补全字段都必须在审核页可见。

### 6.2 AssetSpec 示例

```json
{
  "schema_version": "1.0",
  "batch_id": "CHEST_20260818_A",
  "asset_id": "icon_chest_iron_001",
  "category": "chest",
  "subject": "重型铁制宝箱",
  "variant": "冰霜附魔、闭合",
  "materials": ["black_iron", "blue_crystal"],
  "composition": {
    "view": "three_quarter_top",
    "alignment": "center",
    "safe_margin_pct": 10
  },
  "style_profile": "project_a_icon_v3",
  "references": [
    {
      "uri": "refs/chest/iron.png",
      "mode": "structure",
      "sha256": "<sha256>",
      "license_record_id": "LIC-2026-0012"
    }
  ],
  "must_have": ["double_latch", "blue_rune"],
  "must_not_have": ["text", "coin", "character"],
  "generation": {
    "candidate_count": 4,
    "max_attempts": 2,
    "seed_policy": "recorded_random"
  },
  "data_clearance": "internal"
}
```

### 6.3 Result Manifest

每次生成尝试必须记录：

- `batch_id`、`asset_id`、`attempt_id`、候选索引；
- 基础模型 ID、来源、SHA-256 和许可证记录；
- LoRA ID、版本、SHA-256、加载权重和绑定底模；
- ComfyUI 版本、自定义节点版本和工作流 JSON 的 SHA-256；
- 正向/负向 Prompt、Seed、Sampler、Scheduler、Steps、CFG、Denoise；
- 参考图、遮罩、ControlNet/IP-Adapter 的哈希和强度；
- 原始输出、加工输出、各尺寸图的哈希；
- QA 单项结果、总分、硬失败原因；
- 审核动作、审核人、时间、备注和例外批准原因；
- GPU 型号、生成时间、峰值显存和失败重试信息。

### 6.4 幂等与重试

- `batch_id + asset_id + generation_revision` 构成业务幂等键。
- 相同请求重复提交时返回已有任务，不重复生成，除非明确创建新 Revision。
- 网络或 Worker 异常可以自动重试；显存不足先降低并发，不擅自降低分辨率或换模型。
- Prompt、模型、LoRA、参考图、工作流任一变化都创建新 Revision。
- 批次可以暂停、恢复和取消；取消不删除已生成文件，只标记状态并按保留策略清理。

---

## 7. 数据集与 LoRA 训练方案

### 7.1 数据来源和授权

优先级从高到低：

1. 项目组自有且确认可用于模型训练的已上线或已批准 Icon。
2. 项目组为训练专门制作的风格样本、材质球和结构草图。
3. 获得明确 AI 训练和商业使用授权的外部素材。
4. 公开案例只用于人工观察和 Benchmark 参考，不默认进入训练集。

训练前每张图必须关联 `license_record_id`、来源、作者/供应方、可用范围和到期/撤回规则。授权不明的图片进入隔离区，不进入初标、Caption 和训练流程。

### 7.2 数据规模建议

| 阶段 | 建议数量 | 用途 |
|---|---:|---|
| 可行性试训 | 100～200 张高一致性 Icon | 验证风格是否可学习、训练参数和硬件链路 |
| 首期 ProjectStyle | 300～800 张经过清洗、类别平衡的 Icon | 建立跨类别生产基线 |
| 稳定生产迭代 | 500～1500+ 张持续批准样本 | 扩展长尾类别和提升稳定性 |
| 固定 Benchmark | 50 条核心需求 + 20～50 条挑战需求 | 版本对比，不参与训练 |

数量不是唯一指标。200 张干净、一致、有代表性的图片通常比 1000 张混杂风格、重复和来源不明的图片更有价值。训练集、验证集和 Benchmark 必须按系列或近重复簇切分，避免同一图的缩放/轻微变体跨集合造成虚高。

### 7.3 数据清洗

- 删除完全重复、感知重复和同图微调版本。
- 剔除水印、文字、UI 外框污染、严重压缩、错误透明通道和非目标风格。
- 统计类别分布，避免宝箱数量过多导致模型把其他主体也生成成箱体结构。类别统计可先用文件名/资产目录做粗分，正式类别以 7.4 抽检后的结构化字段为准。
- 保留一定的构图、材质和色彩变化，防止只会复制训练集。
- 对人工返修图，保存 AI 前版本和最终版本，但训练只使用明确批准的版本。
- 清洗完成后进入自动初标；不要求在清洗阶段人工逐张写完 Caption 再训练。

### 7.4 自动初标与人工抽检

自动标注属于训练前的数据准备，不在 LoRA 训练循环中进行。目标是为清洗后的授权图片批量生成结构化属性和 Caption 初稿，经项目词表编译和人工抽检后，才冻结为 `train_ready` 数据集。

原则：

- 机器只产生初稿，不能直接冻结训练集，也不能绕过抽检调用 `start_lora_training`。
- 正式训练数据不得使用云端视觉 API 标注；初标模型、模板、词表和抽检记录必须写入数据集 Manifest。
- 授权不明或隔离区图片不得进入初标队列。
- 初标作业在训练机上运行，不占用生成机生产队列。
- 训练集、验证集使用同一套词表和触发词；Benchmark 需求文本不进入训练集，也不用训练 Caption 去“教”评测集。

```mermaid
flowchart LR
    A["清洗后的授权图片"] --> B["本地初标 Worker"]
    B --> T["可选：WD14 标签召回"]
    B --> V["本地 VLM 结构化描述"]
    T --> C["项目词表编译器"]
    V --> C
    C --> D["attributes.json + caption.txt"]
    D --> E{"分层抽检"}
    E -->|通过| F["冻结 Dataset Version"]
    E -->|不通过| G["错标队列 / 重标"]
    G --> C
    F --> H["LoRA 训练"]
```

推荐实现分四段：

1. **主初标器**：使用经许可证审核并锁定版本的本地视觉语言模型（评测 JoyCaption、Florence-2、InternVL 或同等本地模型后择一）。每张图输出结构化 JSON 和一句自然语言描述，内容必须对应当前画面，而不是文件名或资产表里的主观需求。
2. **辅助召回（可选）**：WD14 / Danbooru 风格标签只用于补全材质、颜色、部件等短标签。必须经过项目黑名单和同义词映射；角色名、画师名、`masterpiece`、`best quality`、水印相关标签不得进入正式 Caption。
3. **词表编译器**：把 JSON 与可选标签编译为 7.5 规定的 Caption。强制写入项目触发词，映射同义词，删除禁用词，校验必填字段，并生成 kohya 约定的同名 `.txt`。
4. **抽检台**：并排显示原图、结构化字段、编译后 Caption 和模型原始输出；支持单字段修正、整句改写、打回重标和标记“不适合训练”。

旁路文件与 kohya 约定：

```text
iron_chest_001.png
iron_chest_001.txt
iron_chest_001.json
```

`.txt` 供训练读取；`.json` 保存结构化属性、初标模型哈希、置信度和是否经过人工修改，供统计、切分和审计使用。

结构化属性最少包含：

| 字段 | 说明 | 示例 |
|---|---|---|
| `category` | 主体类别 | `chest` |
| `subject` | 主体短描述 | `heavy iron chest` |
| `materials` | 材质 | `["black_iron", "blue_crystal"]` |
| `colors` | 主色 | `["iron_gray", "frost_blue"]` |
| `view` | 视角 | `three_quarter_top` |
| `state` | 状态 | `closed` |
| `rarity` | 稀有度或品质 | `rare` |
| `background` | 背景 | `isolated` |
| `effects` | 特效 | `["frost_rune_glow"]` |
| `has_text_or_ui` | 是否含文字或 UI 框 | `false` |
| `confidence` | 模型自评置信度 | `0.86` |
| `caption_source` | `auto` / `auto_edited` / `manual` | `auto_edited` |

抽检规则：

- 按类别分层抽检，每类不少于 20% 或 20 张，取较大者；不足 20 张的类别全检。
- 主体类别、状态、禁用要素（文字、人物、错误主体）为关键字段。关键字段错误率超过 5% 时整批打回重标，不得只改正抽到的样本。
- 置信度低于 0.6 的样本进入必审队列，不占用随机抽检额度。
- `has_text_or_ui = true` 的样本默认不进入训练集，除非人工确认文字可接受或已从画面去除。
- 数据管理员签字后，数据集状态才允许从 `annotated` 变为 `train_ready`。未到 `train_ready` 的版本对训练 API 不可见。

初标配置必须冻结并写入 `dataset_manifest.json`，至少包括：初标模型 ID 与 SHA-256、提示词模板版本、词表版本、黑名单版本、抽检比例、关键字段错误率、抽检人和冻结时间。更换初标模型或词表即创建新的数据版本，不得覆盖旧 Caption。

禁止事项：

- 不把自动初标结果直接送入正式 LoRA 训练。
- 不在生成机上跑初标作业。
- 不对未批准返修稿、AI 失败稿或 Benchmark 原图做训练标注。
- 不使用外部在线打标服务处理内部未公开 Icon。

### 7.5 Caption 规范

最终写入训练的 Caption 采用“稳定触发词 + 内容描述 + 可控风格属性”结构，由 7.4 的词表编译器生成，例如：

```text
prja_icon_style, game inventory icon, closed heavy iron chest,
black iron and blue crystal, double latch, glowing frost rune,
three-quarter top view, centered object, isolated background
```

规则：

- `prja_icon_style` 是项目唯一触发词，避免与自然语言常用词冲突；编译器必须把它放在 Caption 开头。
- 内容字段必须描述图中实际存在的主体，而不是文件名或主观评价。
- 对希望由 LoRA 固化的风格特征，可以减少重复的风格形容词；对希望运行时可控的颜色、材质和状态，必须保留 Caption。
- 不把“masterpiece、best quality”等无明确监督意义的堆叠词作为数据规范。
- 人工抽检可以改结构化字段或最终 Caption，两者冲突时以抽检后的 Caption 为准，并回写 JSON。
- 词表、同义词和黑名单由数据管理员维护；训练脚本不得在运行时临时改写 Caption。

### 7.6 训练参数起点

以下是 24～32GB 显存训练机的实验起点，不是未经 Benchmark 即固定的最终值：

| 参数 | 建议起点 |
|---|---|
| 分辨率 | 1024，启用 Bucketing；避免先把全部图拉伸成正方形 |
| Network Rank/Dim | 16、32、64 做小范围对照；复杂风格可从 32 起 |
| Alpha | 通常与 Rank 相同或按实验配置 |
| UNet 学习率 | 约 `1e-4` 起，结合 Optimizer 和有效 Batch 调整 |
| Text Encoder 学习率 | 关闭或使用显著低于 UNet 的学习率；以触发词学习效果决定 |
| Optimizer | AdamW 8-bit 或经验证的等价配置 |
| 精度 | BF16（硬件支持时）或 FP16 |
| Batch | 由显存决定，并用梯度累积获得目标有效 Batch |
| 保存频率 | 每个 Epoch 或固定 Steps 保存 Candidate，不覆盖旧权重 |
| 评测 | 固定 Prompt、Seed、权重网格和底模，不用训练图做展示结论 |

停止训练不以 Loss 最低为唯一依据。过拟合常表现为构图趋同、训练图复刻、颜色不可控和主体类别串扰，必须结合 Benchmark 观察。

### 7.7 实验矩阵

首轮控制在可解释范围：

- 底模：官方基线 + 最多 2 个批准衍生模型；
- Rank：32 与 64；
- 数据集：清洗并冻结 Caption 后的版本 A/B，不同时混入大量未抽检新样本；
- LoRA 权重：0.6、0.8、1.0；
- 采样：固定一个主 Sampler，再测试一个备选；
- 每个组合使用固定核心 Prompt 和 Seed。

一次只改变少量变量。所有结果自动生成 Contact Sheet 和评分表，避免凭记忆选择。

---

## 8. 本地生成工作流设计

### 8.1 标准节点链

```mermaid
flowchart LR
    CK["Load Checkpoint"] --> LR["Load ProjectStyle LoRA"]
    LR --> CLIP["CLIP Text Encode"]
    REFS["Reference / Mask"] --> CTRL["IP-Adapter / ControlNet / Inpaint"]
    CLIP --> CTRL
    CTRL --> KS["KSampler"]
    LAT["Empty Latent / Encoded Image"] --> KS
    KS --> VD["VAE Decode"]
    VD --> PRE["Candidate Preview"]
    PRE --> SEL["Select Candidate"]
    SEL --> BG["Background / Alpha Processing"]
    BG --> NORM["Center / Margin / Color Normalize"]
    NORM --> SIZES["512/256/128/64/32"]
    SIZES --> QA["Auto QA"]
    QA --> SAVE["Staging Save + Manifest"]
    SAVE --> APP["Human Approval"]
    APP --> LIB["Approved Asset Library"]
```

### 8.2 默认推理参数范围

建议从以下范围做项目 Benchmark：

- 原始生成：1024×1024；若目标框体非正方形，使用项目批准的 Bucket。
- Sampler：DPM++ 2M SDE 或经评测的单一主 Sampler。
- Scheduler：Karras 或经评测固定的 Scheduler。
- Steps：28～40；超过该范围必须证明质量收益大于吞吐损失。
- CFG：4.5～7.0；过高可能导致过饱和、边缘破碎和风格僵硬。
- ProjectStyle LoRA：以 0.6～1.0 网格测得的推荐区间为准。
- 单资产首轮候选：4；高优先级可设 8，但必须受批次配额控制。
- Seed：可随机分配，但必须在任务提交时记录，支持复现。

### 8.3 后处理原则

- 尽量让训练和生成数据本身符合“单主体、背景可分离”的规范，减少依赖不稳定抠图。
- 透明背景算法必须在边缘半透明、发光、烟雾和细小结构上单独评测。
- 任何背景移除模型都需要完成代码、权重和训练数据许可审核后再进入商业生产。
- 生成主图保留原始版本，后处理永不覆盖源文件。
- 缩放使用固定的色彩空间、重采样算法和 Alpha 预乘策略，避免黑边或白边。

### 8.4 可复现性

“同输入可复现”至少要求固定：

- 模型、LoRA、VAE 和控制模型的文件哈希；
- ComfyUI 和自定义节点提交版本；
- 工作流 JSON 哈希；
- Prompt、Seed、尺寸、Sampler、Scheduler、Steps、CFG、Denoise；
- PyTorch/CUDA 关键版本和 GPU 架构。

不同 GPU 或底层算子仍可能产生像素级差异，因此生产验收定义为视觉和质量指标等价，不承诺所有硬件上的逐像素完全一致。

---

## 9. 自动质检与人工审核

### 9.1 硬门禁

任一硬门禁失败，候选不得进入自动推荐：

- PNG 能正常解码，尺寸和色彩模式正确；
- Alpha 通道存在且没有整图全透明/全不透明异常；
- 主体没有触碰画布边缘，安全留白符合 Style Profile；
- 主体面积占比在项目允许范围内；
- 不包含 OCR 检出的文字、水印或签名；
- 不命中禁用词对应的视觉内容与敏感内容规则；
- 文件名、目录、哈希和 Manifest 完整；
- 模型、参考图和训练资产均有有效授权记录。

### 9.2 软评分

| 维度 | 方法 | 作用 |
|---|---|---|
| 语义符合度 | 本地视觉-文本编码器对 `subject/must_have/must_not_have` 评分 | 判断是否画对主体与要求 |
| 风格相似度 | 与已批准风格锚点的 Embedding 分布比较 | 发现配色、材质、光照和构图漂移 |
| 重复度 | pHash + Embedding 近邻 | 避免同批或跨批近重复 |
| 小尺寸可读性 | 32/64px 轮廓、对比度、边缘密度和人工标定模型 | 确保实际 UI 尺寸可辨认 |
| 构图质量 | 主体框、重心、留白和裁切规则 | 保证系列一致性 |
| 技术质量 | 透明边、噪点、压缩、颜色范围 | 减少入库后返工 |

机器分数必须用项目美术标注校准。未校准的 CLIP 相似度不能直接设为“80 分通过”，也不能替代艺术判断。

### 9.3 审核台必备能力

- 按批次、类别、状态、模型版本和失败原因筛选。
- 同屏显示需求、参考图、4～8 个候选和当前生产版风格锚点。
- 一键切换 512/128/64/32 像素实际显示，不只看放大图。
- 显示 LoRA、Seed、Prompt、参考强度和 QA 解释。
- 支持批准、驳回、备注、局部重绘、重生成、转人工和标记训练候选。
- 支持选择多个资产批量批准，但硬门禁失败项不能被普通批量操作绕过。
- 例外批准需要权限、原因和审计记录。
- 显示同类历史资产近邻，辅助发现重复和风格漂移。

### 9.4 质量指标

| 指标 | PoC 门槛 | 生产候选目标 |
|---|---:|---:|
| 50 项批次任务完成率 | ≥ 95% | ≥ 99% |
| 无人工干预的任务执行成功率 | ≥ 90% | ≥ 98% |
| 至少一个候选进入审核的资产占比 | ≥ 70% | ≥ 90% |
| 普通 Icon 首轮人工通过率 | ≥ 50% | ≥ 70% |
| 两轮内通过或可轻修率 | ≥ 70% | ≥ 85% |
| 已批准资产元数据完整率 | 100% | 100% |
| 未授权输入或模型进入生产 | 0 | 0 |
| 32/64px 人工可辨识率 | ≥ 85% | ≥ 95% |
| 严重近重复漏检率 | ≤ 5% | ≤ 2% |

这些数值需要由真实项目 Benchmark 校准，不能把公开样图的质量当作批量通过率。

---

## 10. Agent 与自动化接口

### 10.1 Agent 可调用能力

建议向 Agent 暴露窄接口，而不是开放任意 ComfyUI 节点和本地脚本：

| Skill / API | 作用 | 权限 |
|---|---|---|
| `validate_icon_batch` | 校验表格、参考图、命名和授权字段 | 只读/生成报告 |
| `submit_icon_batch` | 提交批准的批次 | 创建任务 |
| `get_batch_status` | 查询进度、失败原因与预计完成量 | 只读 |
| `retry_icon_tasks` | 重试明确的失败任务 | 受重试上限控制 |
| `regenerate_icon` | 创建新 Revision 并调整允许参数 | 创建任务，不覆盖旧结果 |
| `prepare_review_sheet` | 生成候选联系表和 QA 摘要 | 只读/生成报告 |
| `approve_icon_asset` | 登记人工批准 | 必须带审核人身份与权限 |
| `publish_icon_asset` | 将已批准版本写入资产库 | 仅批准状态可调用 |
| `annotate_dataset` | 对指定数据版本运行本地自动初标和词表编译 | 训练/数据管理员权限 |
| `review_captions` | 提交抽检修正；未达抽检门槛不得冻结 | 数据管理员权限 |
| `freeze_dataset` | 将 `annotated` 数据集提升为 `train_ready` | 数据管理员签字；校验抽检指标 |
| `start_lora_training` | 仅允许 `train_ready` 数据版本和批准配置创建训练 | 训练角色权限 |
| `benchmark_model` | 运行固定评测集 | 训练/技术美术权限 |
| `promote_model` | Candidate → Staging → Production | 双人或负责人审批 |
| `rollback_model` | 切回上一批准版本 | 运维/技术负责人权限 |

### 10.2 Agent 决策边界

Agent 可以：

- 拆分批次、补齐非关键默认值、选择批准的工作流模板；
- 根据硬门禁和失败码执行有限次数重试；
- 对已批准数据版本启动自动初标，汇总错标率、词频和低置信度样本；
- 生成报告、汇总失败原因、建议训练数据补充方向；
- 为人工审核排序候选。

Agent 不可以：

- 自行下载、替换或发布模型；
- 绕过授权、QA、Caption 抽检或人工批准；
- 把自动初标结果直接冻结为 `train_ready` 或送入正式训练；
- 更换未批准的初标模型，或把内部图片发送到云端打标服务；
- 修改正式资产的历史版本；
- 无限重试或擅自提高 GPU/磁盘配额；
- 把内部参考图发送到外部服务；
- 运行未列入白名单的 ComfyUI 自定义节点或任意 Python 代码。

### 10.3 接口示例

```http
POST /api/v1/icon-batches
GET  /api/v1/icon-batches/{batch_id}
POST /api/v1/icon-batches/{batch_id}/pause
POST /api/v1/icon-tasks/{asset_id}/revisions
GET  /api/v1/icon-tasks/{asset_id}/candidates
POST /api/v1/icon-candidates/{candidate_id}/review
POST /api/v1/icon-assets/{asset_id}/publish
POST /api/v1/datasets/{dataset_version}/annotate
POST /api/v1/datasets/{dataset_version}/caption-reviews
POST /api/v1/datasets/{dataset_version}/freeze
POST /api/v1/models/lora/train-runs
POST /api/v1/models/{model_id}/benchmarks
POST /api/v1/models/{model_id}/promotions
```

所有改变状态的请求携带操作人、原因和幂等键。

---

## 11. 模型与资产生命周期治理

### 11.1 模型状态

```text
Experiment → Candidate → Validating → Staging → Production → Deprecated
                                      ↘ Rejected
Production ──质量异常──> RolledBack
```

- `Experiment`：训练机上的探索权重，不允许生成机加载。
- `Candidate`：训练完成、元数据齐全，等待 Benchmark。
- `Validating`：正在跑固定评测和人工盲评。
- `Staging`：允许小流量真实任务。
- `Production`：生成机默认版本，同一 Style Profile 只能有一个默认 Production。
- `Deprecated`：不再用于新任务，但历史任务仍可解析。
- `Rejected`：未通过，保留失败报告用于复盘。

### 11.2 Model Manifest

每个模型目录必须包含：

```text
model.safetensors
model.json
training_config.toml
dataset_manifest.json
benchmark_report.json
sample_contact_sheets/
LICENSE_OR_USAGE_RECORD.md
SHA256SUMS
```

`model.json` 至少记录：模型 ID、版本、类型、绑定底模哈希、触发词、推荐权重区间、训练脚本提交号、训练日期、数据集版本、初标模型与词表版本、负责人和生命周期状态。

### 11.3 资产版本

- 批准资产使用不可变版本目录，如 `v001`、`v002`。
- 新版本不覆盖旧 PNG；目录索引只改变 `current_version` 指针。
- 每次发布同时写入 `asset.json`、生成 Manifest、QA 报告和审核记录。
- 人工精修后的资产也要登记其来源 AI 版本、编辑者和编辑软件，保持完整链路。

---

## 12. 部署、硬件与双机协作

### 12.1 推荐硬件

#### 训练机

- CPU：AMD Ryzen 9 9900X/9950X 或同等级 12～16 核处理器；
- GPU：RTX 4090 24GB 可满足舒适的 SDXL LoRA 训练；RTX 5090 32GB 更适合更大 Batch 和多参数实验；
- 内存：128GB DDR5；
- SSD：2TB 系统/工具 NVMe + 4TB 训练数据与缓存 NVMe；最低也应提供额外 2TB 训练 NVMe；
- 电源：4090 建议 1000W 以上，5090 建议按整机功耗配置 1200W 等级高品质电源；
- 网络：最低 2.5GbE，频繁交换大数据集时推荐 10GbE。

#### 生成机

- CPU：8～16 核现代桌面 CPU；
- GPU：RTX 4090 24GB 为推荐生产规格；RTX 3090 24GB 可作为成本较低的生成节点；
- 内存：64GB 起，推荐 128GB；
- SSD：2TB NVMe 推荐。若首期仅提供 D 盘 500GB，可用于 PoC，但必须严格执行热/冷分层；
- HDD/归档：E 盘约 2TB 用于项目初期冷数据；长期建议迁移到带备份的 NAS/资产存储。

12GB GPU 只适合流程验证、QA、后处理或低速生成，不建议承担 SDXL 批量生产和训练主节点。多张消费级 GPU 不会自动合并显存；首期按“一张 GPU 一个 Worker”设计。

### 12.2 双机操作方式

1. 数据集主副本位于受控资产库；训练机把选定版本同步到本地训练 NVMe。
2. 训练机完成 LoRA 训练和 Benchmark，产生不可变版本目录。
3. 美术负责人和技术负责人批准后，模型发布到共享 Registry 的 `Approved` 区。
4. 生成机部署服务校验 `SHA256SUMS`，复制到本地 NVMe 的热模型目录。
5. ComfyUI 在当前任务结束后刷新模型并运行 3～5 条冒烟测试。
6. 冒烟通过后更新 Style Profile 默认版本；失败则不切换。
7. 生成任务只引用明确模型 ID，不引用 `latest.safetensors` 之类可变文件名。

### 12.3 吞吐估算方法

实际速度受底模、Steps、控制模型、后处理和 GPU 影响，采购前必须实测。统一计算：

```text
批次 GPU 时间 ≈ 资产数 × 每资产候选数 × 单候选平均生成时间
总周转时间 ≈ GPU 时间 / 并行 Worker 数 + QA + 人工审核 + 返修
```

以 50 项、每项首轮 4 个候选为例，需要生成 200 张 1024px 图片。不要只测单张最佳速度；验收应记录整个批次的 P50/P95 用时、失败重试、显存峰值和人工审核时间。

---

## 13. D/E 盘存储规划与目录

### 13.1 存储原则

- D 盘 SSD：方案默认的运行环境、热模型、活动任务、缓存和最近输出。
- **本机落地例外**：Runtime 目录放在 `E:\AI_FDE\AIAssetRuntime`，与工程同盘管理；不再使用 `D:\AIAssetRuntime`。
- E 盘 HDD：授权参考、数据集归档、历史 LoRA、Benchmark、批准资产和旧批次。
- 训练机新增 NVMe：训练数据副本、Latent/文本编码缓存、Checkpoint 和高频实验结果。
- 模型加载和当前训练不直接读 E 盘 HDD。
- 所有跨盘归档先校验哈希，再删除 D 盘缓存；自动清理不得触碰已批准资产。

### 13.2 D 盘 500GB 建议配额

| 用途 | 建议上限 |
|---|---:|
| ComfyUI、Python、训练/生成工具 | 30GB |
| 热 Checkpoint、VAE、ControlNet、LoRA | 80GB |
| 活动批次原图与加工结果 | 120GB |
| 缓存和临时文件 | 100GB |
| 日志、数据库、审核缩略图 | 20GB |
| 安全余量 | 100～150GB |

D 盘使用率达到 75% 告警，达到 85% 停止接收新的低优先级批次，先执行可恢复的归档流程。

### 13.3 E 盘 2TB 建议配额

| 用途 | 建议规划 |
|---|---:|
| 授权参考图和原始数据 | 200GB |
| 训练/验证/Benchmark 数据集版本 | 400GB |
| 历史基础模型、LoRA 与报告 | 300GB |
| 批准资产和历史交付版本 | 500GB |
| 已完成批次原始候选与审核记录 | 300GB |
| 备份缓冲和增长空间 | 300GB |

E 盘不是唯一备份。批准资产、数据集 Manifest、模型 Manifest 和数据库需要至少一份独立备份。

### 13.4 目标目录结构

以下为按需创建的目标结构，不要求在项目初始化时一次性创建全部空目录：

本机部署将 Runtime 放在工程目录 `E:\AI_FDE\AIAssetRuntime`，与源码同盘但通过 `.gitignore` 隔离，不提交权重和生成结果。

```text
E:\AI_FDE\AIAssetRuntime
├─ Apps
│  ├─ ComfyUI\Core
│  └─ IconOrchestrator
├─ Environments
│  ├─ ComfyUI
│  └─ IconOrchestrator
├─ ModelsHot
│  └─ ComfyUI
│     ├─ Checkpoints
│     ├─ LoRA
│     ├─ ControlNet
│     ├─ IPAdapter
│     └─ VAE
├─ JobsActive
│  └─ 2D\Icons\<batch_id>\<asset_id>
├─ Cache
├─ Logs
└─ Scripts\2DIcons

E:\AIAssetVault
├─ References\2D\Icons
├─ Datasets
│  ├─ Training\2D\Icons\<dataset_version>
│  │  ├─ images
│  │  ├─ captions
│  │  ├─ attributes
│  │  ├─ annotation_runs
│  │  └─ dataset_manifest.json
│  ├─ Validation\2D\Icons\<dataset_version>
│  └─ Benchmark\2D\Icons\<benchmark_version>
├─ ModelRegistry
│  └─ SDXL\LoRA\<project>\<model_version>
├─ ApprovedAssets
│  └─ Icons\<collection>\<asset_id>\<version>
├─ CompletedJobs\2D\Icons\<year>\<month>
└─ Reports
   ├─ Training
   ├─ Benchmark
   └─ Production
```

项目源码、配置模板和文档保存在：

```text
E:\AI_FDE
```

运行数据、模型权重和密钥不提交到该源码目录。

---

## 14. 从零建设范围与交付边界

本项目不假设已有生成环境或业务组件。下列模块均需要完成安装、开发、配置、测试和交付。

### 14.1 基础环境

- 安装独立 Python、PyTorch、CUDA 兼容依赖和 ComfyUI；
- 固定 ComfyUI、自定义节点和 Python 依赖版本；
- 建立训练机、生成机和 D/E 盘目录；
- 编写 BAT 启动器、健康检查、日志和本地离线测试；
- 安装并登记经批准的 SDXL Checkpoint、VAE、ControlNet、IP-Adapter 和 LoRA；
- 在训练机安装并登记经批准的本地初标模型（VLM 及可选 Tagger），与生成机环境隔离；
- 配置仅限本机或受控内网的服务端口和主机防火墙。

### 14.2 生成与加工模块

- 建设文本生成、参考图、结构控制和局部重绘四套本地 ComfyUI 工作流；
- 开发参考图/遮罩输入、候选预览、候选选择和前后对比能力；
- 开发透明化、居中、留白、色彩处理和多尺寸输出模块；
- 统一输出 512/256/128/64/32 PNG、`asset.json` 和生成 Manifest；
- 为节点和工作流编写离线单元测试、集成测试和冒烟测试。

### 14.3 批量生产模块

- 建设 CSV/Excel/JSON 导入、字段校验和 Prompt 编译器；
- 建设任务队列、GPU Worker、优先级、暂停恢复、失败重试和幂等控制；
- 建设批量审核门户，支持批准、驳回、重生成、局部重绘和转人工；
- 建设自动 QA，包括风格相似度、重复检测、32/64px 可读性、OCR 和技术门禁；
- 建设生产数据库，并把 `catalog.json` 保留为可导出的资产目录格式；
- 建设资产版本、审核记录、统计报表和 UE5 导入状态管理。

### 14.4 训练与模型治理模块

- 建设授权数据隔离、清洗、去重、本地自动初标、词表编译、分层抽检和数据集版本流程；
- 部署经批准的本地初标模型（VLM 及可选 Tagger），冻结模板、词表和黑名单版本；
- 建设 `annotated` → `train_ready` 冻结门禁；未抽检通过的数据版本对训练 API 不可见；
- 部署 LoRA 训练环境，冻结训练脚本与配置；
- 建设固定 Benchmark、Contact Sheet、盲评和质量报告；
- 建设 Model Registry、模型 Manifest、哈希校验、灰度发布和回滚；
- 建设训练机向生成机的受控模型发布流程。

### 14.5 不纳入建设范围

- 不建设或接入任何云端图像生成 Provider、Gateway 或 API Key 管理；
- 不允许使用云端视觉 API 对正式训练集自动标注；
- 不建设未经人工批准的自动发布链路；
- 不在首期训练完整基础模型；
- 不把通用 ComfyUI 画布直接作为多人批量生产管理系统；
- 不允许 Agent 下载未知模型、安装未知节点或绕过模型与资产审批。

---

## 15. 安全、隐私与授权

### 15.1 网络安全

- ComfyUI 默认只监听 `127.0.0.1`；跨机 Worker 通过受控内网、主机防火墙和明确端口访问。
- 审核门户需要身份认证和角色权限，不用匿名共享链接。
- 不允许 ComfyUI Manager 在生产机上任意安装或更新节点；升级先在 Staging 验证。
- 自定义节点执行白名单化，禁止未经审核的下载器、Shell 和任意代码节点。
- 训练机与生成机不开放公网入站端口。

### 15.2 数据安全

- 内部未公开 Icon、参考图和训练数据不离开批准的本地存储。
- 临时目录、缩略图、日志和崩溃文件同样按项目数据管理。
- 数据集导出和模型导出记录操作者、用途、时间和文件哈希。
- 离职、项目关闭或授权撤回时，有明确的数据和模型处置流程。

### 15.3 模型与素材合规

必须分别审核：

- 基础模型许可证；
- 衍生 Checkpoint 的许可证和来源声明；
- LoRA 训练脚本和依赖许可证；
- ControlNet/IP-Adapter/抠图模型权重许可证；
- 项目自有素材是否获得 AI 训练用途授权；
- 初标用本地 VLM / Tagger 的权重许可证和商业使用范围；
- 外包、采购和联运素材合同是否允许训练与衍生；
- 输出是否可能与训练样本或第三方知名资产过度相似。

模型公开下载不等于可用于商业项目。没有完整记录的权重不得进入 `Production`。

---

## 16. 可观测性、容量与运维

### 16.1 必须记录的指标

- 批次数、资产数、候选数、完成率和 P50/P95 周转时间；
- 每种类别和 Style Profile 的首轮通过率、两轮通过率和转人工率；
- 各失败原因占比：语义、结构、风格、透明边、裁切、重复、敏感内容、系统错误；
- 自动初标覆盖率、关键字段抽检错误率、低置信度必审量和 Caption 人工修正率；
- 单候选平均 GPU 时间、峰值显存和 Worker 利用率；
- 各模型/LoRA 版本的质量趋势和回滚次数；
- 审核人平均用时、驳回理由和例外批准；
- D/E 盘容量、归档量、缓存命中和备份状态。

### 16.2 运维规则

- ComfyUI、节点、驱动和 PyTorch 不做自动在线升级。
- 每次升级先固定版本、跑离线测试、跑 10 条冒烟和 50 条 Benchmark。
- 活动任务开始后冻结其模型和工作流版本；升级只影响新 Revision。
- Worker 心跳超时后任务回队列，但原 Worker 恢复时必须依靠任务锁避免双写。
- 每日备份数据库和 Manifest；批准资产按项目备份策略执行。
- 每周生成一次质量和容量报告，每个 LoRA 版本产生独立 Benchmark 报告。

### 16.3 故障降级

| 故障 | 降级方式 |
|---|---|
| 训练机不可用 | 继续使用当前 Production LoRA 生成，不影响批量生产 |
| 生成机不可用 | 队列暂停，不把 Experiment 模型临时顶上生产 |
| 共享 Registry 不可用 | 使用已复制到本地且哈希验证过的 Production 模型 |
| 数据库不可用 | 停止改变任务状态和发布；不采用仅写文件的非审计降级 |
| 自动 QA 部分不可用 | 标记 QA 不完整并全部转人工，不自动推荐 |
| 自动初标不可用 | 暂停新数据集冻结；允许使用上一 `train_ready` 版本继续训练或生产，不得改用云端打标 |
| D 盘容量高 | 停止低优先级新任务，校验后归档已完成批次到 E 盘 |

---

## 17. 实施计划与工作量

### 17.1 工作量总表

| 阶段 | 主要工作 | 从零建设人天 |
|---|---|---:|
| 0. 基础环境与通用组件 | ComfyUI/Python、目录、启动器、自定义节点框架、后处理、多尺寸输出、元数据和基础测试 | 7～10 |
| A. 风格规范与验收基线 | 风格圣经、质量分级、50+ 条 Benchmark、盲评表 | 3～4 |
| B. 数据治理 | 授权核验、清洗、去重、自动初标、词表编译、分层抽检、训练/验证/评测切分 | 7～11 |
| C. 本地底模与训练环境 | 模型评测、训练环境、初标模型冻结、显存和性能验证、配置冻结 | 3～4 |
| D. LoRA 训练与迭代 | ProjectStyle LoRA、多轮参数实验、Category 可行性判断 | 7～11 |
| E. 本地推理与批量编排 | 4 套工作流、CSV/JSON 队列、重试、断点恢复、API | 8～12 |
| F. QA、审核与入库 | 风格/重复/小图/OCR、审核台、资产版本和目录 | 6～9 |
| G. 模型治理与双机发布 | Registry、Manifest、哈希复制、灰度、回滚和监控 | 3～5 |
| H. 联调、试生产与验收 | 50 项批次、多轮修复、文档、培训、交接 | 5～9 |
| **从零建设合计** |  | **49～75** |

以上是有效工作量，不包含素材授权等待、硬件采购到货、项目组长时间未反馈、额外制作训练原画和大规模人工返修。若由 2～3 人并行，预计 8～12 个自然周完成首轮生产验收，具体取决于数据准备和美术反馈速度。

### 17.2 里程碑

#### M0：立项与标准冻结（第 1 周）

交付：风格规范、质量分级、批量模板、授权规则、50 条核心 Benchmark。

退出条件：美术负责人确认“什么叫合格”；没有该条件不得以主观样图推进训练。

#### M1：本地基线跑通（第 2～3 周）

交付：批准的 SDXL 候选对比、本地 T2I 工作流、模型 Manifest、性能报告。

退出条件：完全离线生成，任务可复现，模型来源和许可证记录完整。

#### M2：ProjectStyle LoRA v0.1（第 3～5 周）

交付：数据集 v1（含自动初标结果、抽检记录和冻结 Caption）、训练配置、LoRA Candidate、Benchmark Contact Sheet 和盲评结果。

退出条件：相对未训练底模有可量化提升，无明显训练图复刻和类别串扰。

#### M3：批量系统 Alpha（第 5～7 周）

交付：CSV/JSON 提交、队列、ComfyUI Worker、失败重试、批次目录和状态查询。

退出条件：50 项批次可无人值守执行完成，可暂停恢复，单项失败不拖垮整批。

#### M4：QA 与审核 Beta（第 7～9 周）

交付：硬门禁、软评分、批量审核、转人工、资产版本和多尺寸入库。

退出条件：所有批准资产 100% 可追溯，QA 阈值经过美术标注校准。

#### M5：双机试生产与验收（第 9～12 周）

交付：Model Registry、训练/生成双机发布、灰度与回滚、运维手册和项目培训。

退出条件：用真实 50～200 项需求达到约定质量、吞吐、稳定性和合规指标。

### 17.3 人员角色

| 角色 | 主要责任 |
|---|---|
| 项目美术负责人 | 风格标准、训练数据放行、盲评、模型和资产最终批准 |
| 技术美术/AI 工程 | ComfyUI、LoRA 训练、控制模型、质量分析和性能优化 |
| 后端/工具工程 | 批量服务、队列、数据库、审核台、Agent API 和审计 |
| 数据管理员 | 授权、清洗、自动初标监督、Caption 抽检、数据集版本和撤回流程 |
| 运维/IT | GPU 工作站、驱动、网络、备份、权限和监控 |
| 项目制作人 | 优先级、产能目标、验收范围和跨团队决策 |

小团队可一人兼任多个角色，但“训练模型的人”和“批准模型进入生产的人”至少在流程上分离。

---

## 18. 测试与验收

### 18.1 Benchmark 构成

- 50 条核心需求：覆盖宝箱、武器、药水、材料、技能等主类别；
- 每类包含常规、相似变体、复杂材质和低频组合；
- 20～50 条挑战需求：多部件、透明/发光材质、细小结构、特殊角度和易混淆主体；
- 风格负样本：其他项目、扁平风、写实照片等，用于检测风格漂移；
- 小尺寸集：专门检查 32/64 像素辨识；
- 重复集：人为放入近重复和同主体变体，验证检测能力。

Benchmark Prompt 和参考图不得进入训练集。

### 18.2 功能测试

- 50/100/200 行表格导入与错误行定位；
- 中文需求、项目词表和 Prompt 编译；
- 自动初标、词表编译、分层抽检、未抽检数据集拒绝训练；
- 文生图、参考图、ControlNet、Inpaint 四条链路；
- 候选选择、局部重绘、多尺寸输出和入库；
- 暂停、恢复、取消、单项重试和批次重试；
- 任务、模型、工作流和资产版本追溯；
- Agent 权限和幂等接口。

### 18.3 故障测试

- 生成中重启 ComfyUI；
- Worker 心跳丢失和任务重复领取；
- GPU OOM、坏参考图、缺失模型和错误 LoRA 兼容性；
- D 盘接近配额、E 盘不可用、Registry 文件哈希不一致；
- 数据库短暂不可用；
- 新模型冒烟失败与一键回滚；
- QA 模块不可用时是否安全转人工；
- 未授权参考图和未批准模型是否被阻止。

### 18.4 最终验收条件

必须同时满足：

1. 使用项目真实数据和真实 50 项以上批次，而不是精选 Demo。
2. 完全断开云端图像生成服务后仍能完成全流程。
3. 批次执行成功率、候选审核率、首轮通过率和两轮可用率达到双方冻结的目标。
4. 每个批准资产可从成品追溯到模型、LoRA、工作流、Seed、Prompt、参考图授权和审核人。
5. 新模型可以灰度发布，旧模型可以在规定时间内回滚。
6. 训练数据、模型和批准资产有独立备份。
7. 项目美术、技术和法务/安全负责人分别完成签字放行。

---

## 19. 主要风险与对策

| 风险 | 表现 | 对策 |
|---|---|---|
| 风格一致但主体结构不稳 | 同类资产漂亮但细节随机 | 增加结构 Caption、参考图/ControlNet；有证据后训练 Category LoRA |
| 训练数据太少或太杂 | 过拟合、串类、颜色不可控 | 先清洗再扩量；按近重复簇切分；建立数据质量报告 |
| 自动初标错标进入训练 | 颜色、开合、类别被写反，模型学到错误对应 | 关键字段分层抽检；错误率超阈值整批打回；低置信度必审；未 `train_ready` 不可训练 |
| 公开样图造成过高预期 | 单张很好，50 项平均通过率低 | 只用真实批量 Benchmark 决策，记录 P50/P95 和失败分布 |
| LoRA 与底模不兼容 | 风格失效或画面崩坏 | Manifest 绑定底模 SHA-256；生成前强校验 |
| 参考图节点未真正生效 | UI 中有上传但生成不受影响 | 自动检查图执行链；结果记录控制权重和参考哈希 |
| 自动评分与美术判断不一致 | 高分图仍不可用 | 用项目标注校准；机器只排序和门禁，不替代批准 |
| 小尺寸不可读 | 1024 图精美，32px 糊成一团 | 把 32/64px 预览和轮廓指标纳入训练与审核 |
| 24GB 显存 OOM | 批量或多 ControlNet 时失败 | 一 GPU 一 Worker、限制并发、分阶段处理、预先压测 |
| 500GB SSD 容量不足 | 缓存和候选挤满 D 盘 | 配额告警、哈希归档到 E；训练另配 2～4TB NVMe |
| 模型或素材许可证不清 | 无法商用或无法审计 | 法务预筛、授权 ID、隔离区、Production 发布硬门禁 |
| 自定义节点供应链风险 | 恶意代码或升级破坏 | 白名单、固定提交、离线审计、Staging 测试 |
| 风格迭代破坏旧资产 | 新旧 Icon 不一致 | Style Profile 与资产绑定模型版本；旧版保留和可复现 |

---

## 20. 公开案例与预期管理

公开社区中存在比扁平 Icon 更复杂的 SDXL LoRA 示例，可用于证明复杂材质、光效、宝箱、武器和技能 Icon 在技术上可行，例如：

- [Diablo Style Game Icon](https://civitai.com/models/209703)
- [GAG RPG Potions](https://civitai.com/models/22591)
- [Casual Game Chest Icon](https://civitai.com/models/721350)
- [GMIC Skill Icon](https://civitai.com/models/373224)
- [SDXL RPG Weapon Icons](https://civitai.com/models/2214821)

这些页面只能作为视觉和技术参考，不能直接证明其权重、训练数据或输出适用于本项目商业生产，也不能代表连续生成 50 项时的平均通过率。项目决策必须基于自有授权数据、固定 Benchmark 和盲评结果。

---

## 21. 推荐决策与下一步

### 21.1 建议立即批准

1. 确认本专项完全采用本地路线，不再为云端 Provider 增加功能。
2. 指定项目美术负责人，冻结第一版风格圣经和合格/不合格样例。
3. 从项目资产中筛选 300～800 张候选 Icon，并启动授权、重复检查和本地自动初标。
4. 建立 50 条核心 Benchmark，覆盖“50 个不同箱子”这一真实批量场景。
5. 法务筛选 1 个官方 SDXL 基线和最多 2 个衍生 Checkpoint。
6. 准备训练机额外 2～4TB NVMe，并在生成机部署独立的 ComfyUI 与 Python 环境。
7. 新建本地 T2I 工作流，在训练前先得到未训练基线数据。

### 21.2 需要项目组确认的四项决策

| 决策 | 推荐默认值 | 不确认的影响 |
|---|---|---|
| 首期 Icon 类别 | 宝箱 + 武器 + 药水 + 技能，或项目最高量的 3～4 类 | 数据集和 Benchmark 无法定界 |
| 风格批准人 | 一位最终负责人，其他人提供意见 | 多人审美冲突导致 LoRA 无限迭代 |
| 底模许可范围 | 商业项目内部训练、推理和发行输出均允许 | 模型无法进入 Production |
| 首期通过率目标 | 普通 Icon 首轮 ≥50%，两轮可用/轻修 ≥70% | 无法判断项目是否完成 |

### 21.3 推荐落地顺序

```text
风格标准和 Benchmark
→ 授权数据清洗
→ 自动初标、词表编译与抽检冻结
→ SDXL 底模盲测
→ 本地 ComfyUI 基线工作流
→ ProjectStyle LoRA 训练
→ 50 项批量队列
→ 自动 QA 和审核台
→ Model Registry 与双机发布
→ 真实试生产
→ 决定是否增加 Category LoRA
```

不建议先投入大量时间制作复杂 Web UI，再验证风格 LoRA 是否能达到项目门槛；也不建议只做出几张精选图就宣布量产方案成立。第一个硬性里程碑应是同一固定流程完成 50 项代表性需求并形成可统计结果。

---

## 22. 参考资料

### 基础模型与推理

- [SDXL 1.0 Base Model Card](https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0)
- [ComfyUI GitHub](https://github.com/comfyanonymous/ComfyUI)
- [ComfyUI 文档](https://docs.comfy.org/)
- [IP-Adapter GitHub](https://github.com/tencent-ailab/IP-Adapter)

### LoRA 训练

- [kohya-ss/sd-scripts](https://github.com/kohya-ss/sd-scripts)
- [OneTrainer](https://github.com/Nerogar/OneTrainer)
- [Hugging Face Diffusers：LoRA Training](https://huggingface.co/docs/diffusers/training/lora)

### 本地自动初标

- [SmilingWolf WD Tagger](https://huggingface.co/SmilingWolf)
- [microsoft/Florence-2-large](https://huggingface.co/microsoft/Florence-2-large)
- [JoyCaption](https://huggingface.co/fancyfeast/llama-joycaption-beta-one-hf-llava)

以上初标模型仅作候选评测对象。进入正式数据链路前必须完成许可证审核、SHA-256 锁定和项目词表适配；不默认具有可商用训练数据来源。

### 工程治理

- [MLflow Model Registry](https://mlflow.org/docs/latest/ml/model-registry/)
- [DVC Data Versioning](https://dvc.org/doc)

> 引用资料用于说明公开工具和工程方法。正式部署仍需锁定具体版本、审查许可证并完成项目内部安全评估。

---

## 附录 A：Style Profile 建议字段

```json
{
  "style_profile_id": "project_a_icon_v3",
  "status": "production",
  "base_model": {
    "model_id": "sdxl-approved-base-v1",
    "sha256": "<sha256>"
  },
  "loras": [
    {
      "model_id": "project_a_style_lora",
      "version": "1.2.0",
      "sha256": "<sha256>",
      "weight": 0.8
    }
  ],
  "workflow_id": "local_sdxl_icon_t2i",
  "workflow_sha256": "<sha256>",
  "prompt_template_version": "3.1",
  "generation_limits": {
    "width": 1024,
    "height": 1024,
    "steps_min": 28,
    "steps_max": 40,
    "cfg_min": 4.5,
    "cfg_max": 7.0,
    "candidate_count_max": 8,
    "auto_retry_max": 2
  },
  "output": {
    "master_size": 512,
    "delivery_sizes": [512, 256, 128, 64, 32],
    "color_space": "sRGB",
    "alpha_required": true,
    "safe_margin_pct": 10
  }
}
```

## 附录 B：首批交付清单

- 项目 Icon 风格圣经与正/负样例；
- 批量需求 Excel 模板和 JSON Schema；
- 数据授权表、数据集 Manifest、清洗报告、自动初标配置、词表和抽检报告；
- 底模选型报告与 SHA-256 清单；
- ProjectStyle LoRA v1、训练配置和 Benchmark 报告；
- 4 套本地 ComfyUI 工作流；
- Icon Orchestrator API、队列和 Worker；
- 批量审核台；
- 自动 QA 模块与阈值校准报告；
- Model Registry 和双机发布/回滚脚本；
- 多尺寸资产入库与 UE5 导入约定；
- 部署、运维、备份、故障恢复和用户操作手册；
- 50～200 项真实试生产验收报告。

## 附录 C：自动初标数据协议

同名旁路文件示例：`iron_chest_001.png`、`iron_chest_001.txt`、`iron_chest_001.json`。

```json
{
  "schema_version": "1.0",
  "asset_id": "icon_chest_iron_001",
  "image_sha256": "<sha256>",
  "dataset_version": "icons_style_v1",
  "status": "auto_edited",
  "annotator": {
    "vlm_model_id": "local-caption-vlm-v1",
    "vlm_sha256": "<sha256>",
    "tagger_model_id": "wd14-optional",
    "tagger_sha256": "<sha256>",
    "prompt_template_version": "icon_caption_v1",
    "vocab_version": "project_a_vocab_v3"
  },
  "attributes": {
    "category": "chest",
    "subject": "heavy iron chest",
    "materials": ["black_iron", "blue_crystal"],
    "colors": ["iron_gray", "frost_blue"],
    "view": "three_quarter_top",
    "state": "closed",
    "rarity": "rare",
    "background": "isolated",
    "effects": ["frost_rune_glow"],
    "has_text_or_ui": false
  },
  "confidence": 0.86,
  "raw_vlm_caption": "A closed heavy iron treasure chest with blue crystals and a glowing frost rune, three-quarter top view, isolated background.",
  "filtered_tags": ["chest", "metal", "blue gem", "glow"],
  "dropped_tags": ["masterpiece", "best quality"],
  "compiled_caption": "prja_icon_style, game inventory icon, closed heavy iron chest, black iron and blue crystal, double latch, glowing frost rune, three-quarter top view, centered object, isolated background",
  "review": {
    "required": false,
    "reviewer": "data_admin_01",
    "result": "accepted_with_edit",
    "notes": "补全 double latch"
  }
}
```

词表编译器最低规则：

1. Caption 必须以项目触发词开头。
2. `category`、`subject`、`view`、`state`、`background` 缺失则该样本不得进入 `train_ready`。
3. `has_text_or_ui = true` 默认隔离，除非人工确认。
4. 黑名单标签直接丢弃，不写入 `.txt`。
5. 同义词映射到项目受控词表后才能进入 Caption。
6. 人工修改后 `status` 记为 `auto_edited` 或 `manual`，并保留原始模型输出。
