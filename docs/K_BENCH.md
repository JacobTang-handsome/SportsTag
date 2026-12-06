# K · 外置 IMU 台架操作

预计 25–40 分钟，需要手上的 XIAO nRF52840 Sense、带引脚转接板、USB 数据线和短跳线。静态测试用 USB，卸下电池和棒／拍安装件。既有电路如已经焊接，先拍线束及焊盘照片核对，再决定如何切换台架。

## 1. 模块身份和接线

A01 图纸与旧 `ACC_Gyro` 使用 **LSM6DSV320X**。手上的转接板用商品页/模块原理图与芯片丝印共同确认。ST 官方 STEVAL-MKI251A 图纸可用于该评估板。第三方板以自己的引脚定义为准，VIN、VCC、3V3、VDDIO 的作用因模块而异。

| XIAO | 已确认支持 3.3 V I²C 的模块 | 核对 |
|---|---|---|
| GND | GND | 共地 |
| 3V3 | 3.3 V 电源输入 | 分开的 VDD/VDDIO 按模块图纸供电，确认上拉参考电压与跳线设置 |
| D4 | SDA / SDI | 主接口 SDA |
| D5 | SCL / SPC | 主接口 SCL |
| 模块自身配置 | CS 拉至 VDDIO、SDO/SA0 选地址 | 模块若已有跳线/绑定位，沿用。SDO 低 `0x6A`、高 `0x6B` |

D2 和 D7 在现有原型分别供录制开关和 SD CS 使用。本阶段轮询 data-ready，无需接 INT1，也无需启用 SD。若同时保留 SD，确认它走 D8/D9/D10 SPI、D7 独立片选，且供电和地共用的前提成立。I²C 识别用 100 kHz，采集用 400 kHz。核查模块是否已有外部上拉；总电阻和 400 kHz 上升时间以实际接线为准。见 [Seeed XIAO nRF52840](https://wiki.seeedstudio.com/XIAO_BLE/) 和 [ST 转接板参考原理图](https://www.st.com/resource/en/schematic_pack/steval-mki251a-schematic.pdf)。

| 型号 | 0x0F 预期读回 | 本固件配置 |
|---|---|---|
| LSM6DSV320X | `0x73` | A ±16 g，G ±4000 °/s，H ±32 g 或 ±320 g |
| LSM6DSV32X | `0x70`，原版 LSM6DSV 也会回 `0x70` | 实物确认后将 `kExpectedId` 改为 `kId32X` 并重新编译。A ±32 g，G ±4000 °/s，H 无 |

参考 [LSM6DSV320X Datasheet](https://www.st.com/resource/en/datasheet/lsm6dsv320x.pdf)、[LSM6DSV32X Datasheet](https://www.st.com/resource/en/datasheet/lsm6dsv32x.pdf)、[ST 320X 官方 C 驱动](https://github.com/STMicroelectronics/lsm6dsv320x-pid)、[ST 32X 官方 C 驱动](https://github.com/STMicroelectronics/lsm6dsv32x-pid) 和 [ST AN6119](https://www.st.com/resource/en/application_note/DM01076787.pdf)。

## 2. 烧录、识别与采集

1. Arduino IDE 选择 **Seeed nRF52 Boards → Seeed XIAO nRF52840 Sense**，上传 `firmware/SportTag_K_Probe/SportTag_K_Probe.ino`。保留当前能用的旧 sketch，以便恢复。
2. 从串口监视器发送 `p`。若确认是 320X，期待某个地址出现 `# WHO_AM_I,address=0x6A,id=0x73` 或 `0x6B`。使用 `l` 或 `h` 选择该地址。两个地址都无响应时，先检查共地、供电、SDA/SCL、CS、地址及上拉。返回身份与实物不符时停止写配置，保存原始输出。
3. 静置在桌面，发送 `2`。待 `# END,rows=...,status=ok` 出现，复制单次 `# SPORTTAG_K1` 至 `# END` 为 `datasets/bench_480_static_1.txt`。最好关闭串口监视器后用下方工具直接保存，可同时保留 ID 输出。
4. 同一放置方向重复三次。翻面让重力映射到相反轴再测一次。缓慢转动一段确认 gyro 极性与数据响应。`3` 采 960 Hz。`4` 采 480 Hz / ±320 g，检查配置和翻面方向。`1` 采 240 Hz，仅记录 A/G，可做较低速率对照。

```bash
python3 tools/k_probe.py assess datasets/bench_480_static_1.txt
# 可选。使用装有 pyserial 的 Python；先关闭 Arduino 串口监视器。
python3 tools/k_probe.py capture --port /dev/cu.usbmodemNNNN --address 0x6a --profile 2 datasets/bench_480_static_1.txt
```

## 3. 验收

| 项目 | K 验收及结果记录 |
|---|---|
| 型号与通信 | 模块料号和接口照片归档。`p` 三次识别一致。400 kHz 无配置读回错误，记录地址和彩线连接。 |
| 480 Hz | 按每路计算。连续 3 个约 2 s 采集全绿。每路实测率相对 ODR ±5%，P95 间隔≤1.5 个名义周期，间隔 >1.8 周期的计数为 0。工具以退出码 2 标记未过时序门槛。 |
| 960 Hz | 用同一套短时标准记录结果。960 掉样或总线负载过高时，480 可继续做后续基线，进一步用 FIFO 和逻辑分析仪测真实高 ODR 链路。 |
| 静态合理性 | 方向固定、平稳桌面上查看 A 和 H（±32 g）均值向量约 1 g，粗筛 0.8–1.2 g。静置陀螺仪近零，粗筛均值向量 <10 °/s。对翻面主轴检查符号反转。保留逐轴标准差作为噪声基线，另做 6 面、多次、温漂实验用于定标。 |
| 量程和饱和 | 工具分别显示接近标称满量程和整数轨满两种计数。静态期两者应为零。320 g / 4000 °/s 动态量程精度需要适合的参考台或已知强度事件。手动轻晃只验证响应。 |
| 硬件共存 | K 台架不访问 SD，纸面引脚无 I²C/SPI 直接重叠。进入 L 后在原电池、SD 或 Flash 真写入条件重复采样压力测试。D2 开关与未来 INT1 必须分别分配。 |

`timestamp_us` 为本次捕获的 MCU 轮询时间，A/G/H 按各自 data-ready 单独取样，共享一次轮询的行可同时间戳。它不表示精确的传感器采样时刻或三路相位误差。K 只能发现明显的时序缺口。L 使用 FIFO、传感器时间戳、溢出标志和序号验证完整性。

首轮回传材料为模块正反面或型号、`p` 的输出、480 Hz 静置日志和翻面日志。静置通过后追加 960 Hz 与 320 g 日志。
