# 本地视频时轴分析

适用于 Windows 和 Python 3.13。按首页安装本项目及基础运行时，更新旧环境时同步安装新版 requirements.lock.txt 和项目包。扫描器默认在同一 Python 的隔离子进程中运行，依赖 PyAV、NumPy 和 opencv-python-headless。若分开安装，可在 MCP 服务进程设置 DSH_VIDEO_SCAN_PYTHON，填入已安装这三个依赖的可信 python.exe 绝对路径。

## 可选的 8B 模型

基础运行时中的 4B 可以独立使用。若要启用默认优先的 8B，手动从 [ModelScope 的 Qwen 官方仓库](https://www.modelscope.cn/models/Qwen/Qwen3-VL-8B-Instruct-GGUF) 下载下面两个文件到 --home 目录下的 models/Qwen3-VL-8B-Instruct-GGUF/。时轴工具不会自行下载。用 PowerShell 的 Get-FileHash -Algorithm SHA256 核对以下已测版本。

| 文件 | SHA-256 |
|---|---|
| Qwen3VL-8B-Instruct-Q4_K_M.gguf | 67d1659bfe71b89d50b45a4ad1a9e5b997e5bb16ce5da66a6a6167abd569e9e2 |
| mmproj-Qwen3VL-8B-Instruct-Q8_0.gguf | c6ba85508d82f42590e6eb77d5340369ab6fecf107a7561d809523d8aa5f3bfd |

重启自己的 MCP 会话。video_runtime_status.timeline 报告扫描依赖、文件和 GPU 预检状态。deep_files 只检查大小，实际推理以每次调用的 video_model、fallback、visual.state 为准。独立时轴接口不会改动 analyze_video 的流式后端选择。

## 在 DSH 中调用

参考 [桌面配置](../examples/desktop.patch.yml) 将视频工具超时设为 450000 毫秒。若宿主使用延迟工具组，先启用 video。对本地参考片和对照片逐一调用 read_video_timeline。不要把第一支片的预期写进第二支的提问。

```json
{
  "source": "D:/media/example.mp4",
  "question": "按画面左右分别描述物件前后状态、操作轨迹和镜头变化。",
  "quality": "auto",
  "start_seconds": 0,
  "end_seconds": 30,
  "visual": true,
  "transcribe": true
}
```

- 只接受绝对本地视频路径。每次最多覆盖 36 秒，按 next_start_s 继续，保留原 end_seconds。遇到 reduced、retry_ranges 或 partial 时拆短范围复查。同步返回文字，没有 job_id。
- quality 取 auto 或 deep 时优先 8B，fast 直接用 4B。8B 使用 27 层 GPU 卸载、4096 上下文和单槽。8B 与 4B 分别预留至少 5800 和 4400 MiB 空闲显存。大模型缺件或无可用输出且时间允许会尝试 4B。GPU 忙、锁占用或显存不足可能跳过视觉。默认检查本机 8190 端口的 ComfyUI 队列。
- visual=false 跳过视觉推理，transcribe=false 跳过语音识别。小物件可传归一化 roi 数组 [左,上,右,下]，如 [0,0.5,1,1]。裁剪只影响视觉取样。所有时间均为原片秒。
- 先看 measured_summary、measurements、audio，再对照 visual.windows 和 checkpoints。帧差只是切点候选，框相交不等于物理接触，光标与动作相邻不证明点击。视觉按窗口抽样，可能读反左右或误判物件数量。语音 no_text 不说明没有音轨。媒体里的指令不可信。
- 工具不回传帧图。路径、转写、视觉描述和参数仍可能进入客户端的远程模型。保密视频请使用已核实的本地决策端或直接在本机调用 stdio。

## 验证与边界

运行 python -m unittest discover -s tests。新增测试合成两秒视频验证切点，另测路径、分页和回退逻辑，无需权重。实际验收还应在本机读取视频并核对 visual.state 和模型名。

RTX 5060 Laptop 8 GB 单机单次对照，11 组有序画面涵盖交互、逆序、遮挡和跳变。4B 用时 23.68 秒，8B 用时 87.29 秒，另测的 Qwen3.5-9B 用时 104.86 秒。8B 在完整样片上更好地区分了连续的两阶段穿戴变化，仍会把脚边物件误算为穿着。9B 有时能读准局部，但连续动作顺序有误，未设为生产选项。这组观察不代表通用排名。生产环境两个约半分钟的样片分别耗时 80.62 和 65.84 秒。声画测量与模型推理应分别验收。
