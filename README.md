# SportTag

**Make Sports Intelligent**

SportTag 是一个可拆卸的圆形运动传感器。一个 Core 搭配不同底座，第一款用于棒球棒尾，后续扩展到网球、羽毛球和手腕。Core 共用本地记录和手机同步，各运动保留独立的安装标定与分析指标。

## 当前进度

| 模块 | 状态 |
|---|---|
| 外置 IMU 台架 | Stage K。已有 XIAO nRF52840 Sense 固件、USB 采集和日志检查工具。固件已编译，六项 Python 测试及串口模拟接收通过，待实物确认与采样。 |
| 圆形 Core | 已输出 Ø28 × 10 mm 和 Ø26 × 9 mm 的 OpenSCAD / STL 尺寸样块。PCB 堆叠、卡扣和配件承力等待实物验证。 |
| 本地存储和 BLE | 旧原型已有链路验证记录。SportTag 的 FIFO 可靠记录、训练后同步和 iOS 接入列入后续开发。 |
| 棒球分析 | 首版目标是挥棒计数、角速度峰值、加速度峰值、动作分段及一致性。绝对棒速和击球识别需要参考设备或同步视频验证。 |

整机设计目标是最大尺寸 **≤30 mm**、质量 **≤15 g**、连续训练 **≥4 小时**，目标零售价 **¥299–499**。这些指标等待整机实测和用户验证。

## 复现 Stage K

需要 **Seeed XIAO nRF52840 Sense**、已确认支持 3.3 V I²C 的外置 IMU 转接模块、USB 数据线和 Arduino IDE。先按 [台架操作](docs/K_BENCH.md) 核对模块料号、供电脚和 I²C 接法。XIAO D4/D5 分别接模块 SDA/SCL，模块供电和片选以实物文档为准。

1. Arduino IDE 选择 **Seeed nRF52 Boards → Seeed XIAO nRF52840 Sense**，打开并上传 [SportTag_K_Probe.ino](firmware/SportTag_K_Probe/SportTag_K_Probe.ino)。项目已用 Seeed nRF52 core 1.1.13 构建。
2. 串口设为 **115200**，发 `p` 读取 `0x6A` 和 `0x6B` 的 `WHO_AM_I`。固件默认以 `0x73` 识别 **LSM6DSV320X**。只有通过实物料号确认是 **LSM6DSV32X**，才改用固件的 32X 配置，因为 `0x70` 也用于 LSM6DSV。
3. 用 `l` 或 `h` 对应选择 `0x6A` 或 `0x6B`，发 `2` 采一次静置，再采一次翻面。每个文件保存一组从 `# SPORTTAG_K1` 到 `# END` 的完整输出。按台架文档完成 480 Hz 验收后，再跑 960 Hz 对照。

| 串口命令 | 采集配置 |
|---|---|
| `1` | 240 Hz，加速度 + 陀螺仪 |
| `2` | 480 Hz，320X 高量程通道设为 ±32 g |
| `3` | 960 Hz，320X 高量程通道设为 ±32 g |
| `4` | 480 Hz，320X 高量程通道设为 ±320 g |

日志含当前配置、每路原始数据和结束状态。Python 3 工具报告实测频率、采样间隔、逐轴统计及接近满量程的样本数。

```bash
python3 tools/k_probe.py assess datasets/bench_480_static_1.txt
python3 -m unittest discover -s tests -v
```

使用已安装 `pyserial` 的 Python，可在关闭 Arduino 串口监视器后直接采集并评估。把端口和地址替换成实物的值。

```bash
python3 tools/k_probe.py capture --port /dev/cu.usbmodemNNNN \
  --address 0x6a --profile 2 datasets/bench_480_static_1.txt
```

圆形 STL 可打印做静态贴合。高速挥棒或挥拍前，先完成实际配件的留置、旋转和冲击验证。

## 工程目录

| 目录 | 内容 |
|---|---|
| [firmware/](firmware/) | XIAO 外置 IMU 台架固件 |
| [hardware/](hardware/) | 台架与产品候选 BOM |
| [mechanical/](mechanical/) | Core 尺寸样块、STL 生成器和尺寸检查步骤 |
| [algorithms/](algorithms/) | 棒球指标、同步和标注接入 |
| [app/](app/) | iOS 与 BLE 接入方向 |
| [tools/](tools/) | 串口抓取与日志检查 |
| [datasets/](datasets/) | 数据格式和采集登记，实测数据在本地保留 |
| [tests/](tests/) | 日志格式及质量检查测试 |
| [docs/](docs/) | 台架、技术决策、测试记录和问题列表 |

[开发路线](ROADMAP.md) · [资产与进度](PROGRESS.md) · [测试记录](docs/TEST_LOG.md) · [问题列表](docs/BUG_LIST.md)
