# 工作流说明

| 文件 | 怎么用 | 说明 |
|---|---|---|
| `00_SDXL_Icon_T2I_入门.json` | 拖到 ComfyUI 画布，点 Queue | 用「AIFDE 风格切换」下拉框换风格；正向提示词由该节点自动填入 |
| `01_Local_SDXL_Icon_Text2Image.json` | API 格式骨架 | 与入门工作流同一套 LoRA / 触发词 / 抠透明底 |

把 `00_SDXL_Icon_T2I_入门.json` 拖进 http://127.0.0.1:8188/ 后，点右上角 **Queue** / **运行**。换封面纹样时，只改正向框里 emblem / 颜色那一段，前面的 `prja_icon_style, game inventory icon` 不要删。透明 PNG 会保存到 ComfyUI 的 `output/aifde/icons/`。需要重启 ComfyUI 一次，才会加载「抠透明底 + 居中」节点。

