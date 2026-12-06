# 棒球数据接入

候选复用 `baseball-ai-coach/src/baseball_ai/swing/` 的动作区间、阶段与 JSON 思路，以及 `SwingLabMVP/Shared/SwingDetector.swift` 的迟滞检测和动作归一化。通过 SportTag 的解析器和标定层接入，保持原项目可独立运行。

每次验证记录运动员匿名 ID、棒型、左右打、适配器 ID、坐标变换、会话 ID、录像真实帧时间、标注的开始和结束、击球/空挥/负例及同步标记。模型验证见 [技术决策](../docs/DECISIONS.md)。
