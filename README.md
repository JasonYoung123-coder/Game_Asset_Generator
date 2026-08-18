# AI_FDE 本地 LoRA 游戏 Icon 流水线

工程源码在 `E:\AI_FDE`。运行时、热模型和活动任务在 `E:\AI_FDE\AIAssetRuntime`（不提交 Git）。授权数据、训练集和批准资产在 `E:\AIAssetVault`。不要把权重和生成结果提交进 Git。

本机已检测到 **RTX 4090 D 24GB**、驱动 CUDA 13.3。安装脚本按 ComfyUI 桌面版同款使用 **PyTorch cu130** 轮子。

## 目录约定

| 路径 | 用途 |
|---|---|
| `E:\AI_FDE` | 源码、配置、工作流模板、测试 |
| `E:\AI_FDE\AIAssetRuntime` | ComfyUI、独立虚拟环境、热模型、队列输出、SQLite |
| `E:\AIAssetVault` | 数据集、Model Registry、批准资产、报告 |

现有 `E:\ComfyUI` 是 Electron 桌面版，**不作为生产推理引擎**。生产只使用 `E:\AI_FDE\AIAssetRuntime\Apps\ComfyUI\Core` 的锁定版本。

## 一键安装

在 PowerShell 中执行：

```powershell
Set-ExecutionPolicy -Scope Process Bypass
E:\AI_FDE\scripts\windows\Install-LocalEnv.ps1
```

脚本会：

1. 创建 Runtime / Vault 目录
2. 用 uv 建立两个隔离环境：ComfyUI、IconOrchestrator
3. 克隆 ComfyUI `v0.16.4`
4. 安装 CUDA 13.0 版 PyTorch 与 ComfyUI 依赖
5. 安装编排服务并以 pytest 做离线冒烟

## 启动

```bat
E:\AI_FDE\scripts\windows\Start-All.bat
```

或分别启动：

- `Start-ComfyUI.bat` → http://127.0.0.1:8188
- `Start-Orchestrator.bat` → http://127.0.0.1:8088/docs

服务默认只监听本机。放入法务批准的 SDXL 权重前，ComfyUI 可以起来，但不能真正出图。放置方式见 `docs/MODELS.md`。

## 已实现的首期能力

- 批量 CSV 校验与 Prompt 编译
- 数据集 `annotated` → `train_ready` 冻结门禁（抽检/错误率不达标拒绝训练）
- 透明底居中、留白、512/256/128/64/32 导出
- PNG 硬门禁（解码、Alpha、边缘、留白、主体占比）
- 本地 Caption 词表编译（触发词、黑名单、必填字段）
- 按子文件夹管理风格：自动初标、LoRA 训练、ComfyUI 节点内切换风格
- 出图后自动抠灰白底为透明 PNG 并居中留白

## 健康检查

```powershell
E:\AI_FDE\scripts\windows\Invoke-HealthCheck.ps1
```
