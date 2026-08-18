# 模型放置说明

本项目**不会**自动下载底模、LoRA 或云端生成权重。正式文件必须完成许可证审核后再复制到热目录。

## 热加载目录（生成机推理）

`E:\AI_FDE\AIAssetRuntime\ModelsHot\ComfyUI\`

| 子目录 | 内容 |
|---|---|
| `Checkpoints` | 法务批准的 SDXL 1.0 / 衍生 Checkpoint |
| `VAE` | 与底模绑定的 VAE |
| `LoRA` | ProjectStyle / Category LoRA |
| `ControlNet` | SDXL ControlNet |
| `IPAdapter` | IP-Adapter 权重 |
| `clip_vision` | IP-Adapter 所需 CLIP Vision |

放入后更新 `configs/models.manifest.yaml` 和 `configs/style_profiles/project_a_icon_v3.json` 中的文件名与 SHA-256。生成任务只引用明确模型 ID，禁止 `latest.safetensors`。

## 冷归档

历史模型放到 `E:\AIAssetVault\ModelRegistry\`。不要从 E 盘 HDD 直接加载推理。
