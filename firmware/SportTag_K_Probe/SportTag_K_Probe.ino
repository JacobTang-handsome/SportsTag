#include <Arduino.h>
#include <Wire.h>

namespace {
constexpr uint8_t kId320X = 0x73;
constexpr uint8_t kId32X = 0x70;
// Change to kId32X only after checking the physical part. LSM6DSV also reports 0x70.
constexpr uint8_t kExpectedId = kId320X;
static_assert(kExpectedId == kId320X || kExpectedId == kId32X, "Unsupported part");
constexpr bool kHasHighG = kExpectedId == kId320X;
constexpr uint8_t kWhoAmI = 0x0F;
constexpr uint8_t kCtrl1 = 0x10;
constexpr uint8_t kCtrl2 = 0x11;
constexpr uint8_t kCtrl3 = 0x12;
constexpr uint8_t kCtrl6 = 0x15;
constexpr uint8_t kCtrl8 = 0x17;
constexpr uint8_t kStatus = 0x1E;
constexpr uint8_t kGyroOut = 0x22;
constexpr uint8_t kAccelOut = 0x28;
constexpr uint8_t kHighGOut = 0x34;
constexpr uint8_t kHighGCtrl = 0x4E;
constexpr uint8_t kAccelReady = 0x01;
constexpr uint8_t kGyroReady = 0x02;
constexpr uint8_t kHighGReady = 0x08;
constexpr uint32_t kProbeClock = 100000;
constexpr uint32_t kCaptureClock = 400000;
constexpr uint32_t kCaptureUs = 2000000;

struct Profile {
  uint16_t odrHz;
  uint8_t odrCode;
  uint8_t hgOdrCode;
  uint16_t highRangeG;
};
constexpr Profile kProfiles[] = {
    {240, 0x07, 0, 0}, {480, 0x08, 3, 32},
    {960, 0x09, 4, 32}, {480, 0x08, 3, 320},
};

struct Sample {
  uint32_t elapsedUs;
  int16_t axes[3];
  char channel;
};
// 3 x 960 samples/s x 2 s with margin. No printing during the timing window.
Sample samples[6200];
size_t sampleCount = 0;
uint8_t address = 0x6A;

bool readRegs(uint8_t device, uint8_t reg, uint8_t *bytes, uint8_t count) {
  Wire.beginTransmission(device);
  Wire.write(reg);
  if (Wire.endTransmission(false) != 0) return false;
  if (Wire.requestFrom(device, count) != count) {
    while (Wire.available()) Wire.read();
    return false;
  }
  for (uint8_t i = 0; i < count; ++i) bytes[i] = Wire.read();
  return true;
}

bool writeReg(uint8_t reg, uint8_t value) {
  Wire.beginTransmission(address);
  Wire.write(reg);
  Wire.write(value);
  return Wire.endTransmission() == 0;
}

bool writeChecked(uint8_t reg, uint8_t expected) {
  uint8_t actual = 0;
  if (writeReg(reg, expected) && readRegs(address, reg, &actual, 1) && actual == expected) {
    return true;
  }
  Serial.print("# ERROR,register=0x"); Serial.print(reg, HEX);
  Serial.print(",expected=0x"); Serial.print(expected, HEX);
  Serial.print(",readback=0x"); Serial.println(actual, HEX);
  return false;
}

void probe() {
  for (uint8_t device = 0x6A; device <= 0x6B; ++device) {
    Serial.print("# WHO_AM_I,address=0x"); Serial.print(device, HEX);
    uint8_t id = 0;
    if (readRegs(device, kWhoAmI, &id, 1)) {
      Serial.print(",id=0x"); Serial.println(id, HEX);
    } else {
      Serial.println(",no_read");
    }
  }
}

bool configure(const Profile &profile, bool highEnabled) {
  // BDU and address increment. Reset first to leave auxiliary chains off.
  if (!writeReg(kCtrl3, 0x45)) return false;
  delay(20);
  uint8_t ctrl3 = 0;
  if (!readRegs(address, kCtrl3, &ctrl3, 1) || (ctrl3 & 0x01)) return false;
  // FS_G encodings differ for 320X and 32X. Primary acceleration FS=3 is ±16 g / ±32 g.
  if (!writeChecked(kCtrl3, 0x44) || !writeChecked(kCtrl6, kHasHighG ? 0x05 : 0x0C) ||
      !writeChecked(kCtrl8, 0x03) || !writeChecked(kCtrl1, profile.odrCode) ||
      !writeChecked(kCtrl2, profile.odrCode)) return false;
  if (!highEnabled) return true;
  const uint8_t rangeCode = profile.highRangeG == 320 ? 4 : 0;
  return writeChecked(kHighGCtrl, 0x80 | (profile.hgOdrCode << 3) | rangeCode);
}

void saveSample(uint32_t elapsedUs, char channel, const uint8_t *bytes) {
  auto &sample = samples[sampleCount++];
  sample.elapsedUs = elapsedUs;
  sample.channel = channel;
  for (size_t axis = 0; axis < 3; ++axis) {
    const uint16_t word = uint16_t(bytes[2 * axis + 1]) << 8 | bytes[2 * axis];
    sample.axes[axis] = static_cast<int16_t>(word);
  }
}

bool captureReady(uint8_t ready, uint32_t elapsedUs) {
  uint8_t bytes[12];
  const uint8_t primary = ready & (kAccelReady | kGyroReady);
  if (primary == (kAccelReady | kGyroReady)) {
    if (!readRegs(address, kGyroOut, bytes, 12)) return false;
    saveSample(elapsedUs, 'G', bytes);
    saveSample(elapsedUs, 'A', bytes + 6);
  } else if (primary != 0) {
    const bool gyro = primary == kGyroReady;
    if (!readRegs(address, gyro ? kGyroOut : kAccelOut, bytes, 6)) return false;
    saveSample(elapsedUs, gyro ? 'G' : 'A', bytes);
  }
  if (ready & kHighGReady) {
    if (!readRegs(address, kHighGOut, bytes, 6)) return false;
    saveSample(elapsedUs, 'H', bytes);
  }
  return true;
}

void dump(const Profile &profile, bool highEnabled, uint32_t elapsedUs, const char *status) {
  Serial.print("# SPORTTAG_K1,id=0x"); Serial.print(kExpectedId, HEX);
  Serial.print(",addr=0x"); Serial.print(address, HEX);
  Serial.print(",odr_hz="); Serial.print(profile.odrHz);
  Serial.print(",high_g="); Serial.print(highEnabled ? profile.highRangeG : 0);
  Serial.print(",window_us="); Serial.println(elapsedUs);
  Serial.println("timestamp_us,channel,x_raw,y_raw,z_raw");
  for (size_t i = 0; i < sampleCount; ++i) {
    const auto &sample = samples[i];
    Serial.print(sample.elapsedUs); Serial.print(','); Serial.print(sample.channel);
    for (auto axis : sample.axes) { Serial.print(','); Serial.print(axis); }
    Serial.println();
  }
  Serial.print("# END,rows="); Serial.print(sampleCount);
  Serial.print(",status="); Serial.println(status);
}

void runCapture(const Profile &profile) {
  const bool highEnabled = kHasHighG && profile.highRangeG != 0;
  uint8_t id = 0;
  if (!readRegs(address, kWhoAmI, &id, 1) || id != kExpectedId) {
    Serial.println("# ERROR,WHO_AM_I mismatch or unreadable; use p");
    return;
  }
  Wire.setClock(kCaptureClock);
  if (!configure(profile, highEnabled)) {
    Wire.setClock(kProbeClock);
    Serial.println("# ERROR,configuration failed at 400 kHz");
    return;
  }
  delay(120);
  const uint8_t activeMask = kAccelReady | kGyroReady | (highEnabled ? kHighGReady : 0);
  uint8_t statusByte = 0;
  sampleCount = 0;
  // Discard stale readings collected during sensor warmup.
  if (!readRegs(address, kStatus, &statusByte, 1) || !captureReady(statusByte & activeMask, 0)) {
    Wire.setClock(kProbeClock);
    Serial.println("# ERROR,failed to clear warmup samples");
    return;
  }
  sampleCount = 0;
  const uint32_t start = micros();
  const char *finishStatus = "ok";
  uint32_t elapsedUs = 0;
  while ((elapsedUs = micros() - start) < kCaptureUs) {
    if (!readRegs(address, kStatus, &statusByte, 1)) {
      finishStatus = "i2c_error";
      break;
    }
    const uint8_t ready = statusByte & activeMask;
    if (!ready) { delayMicroseconds(80); continue; }
    if (sampleCount + 3 > sizeof(samples) / sizeof(samples[0])) {
      finishStatus = "buffer_full";
      break;
    }
    if (!captureReady(ready, elapsedUs)) {
      finishStatus = "i2c_error";
      break;
    }
  }
  // A capture is a bench transaction. Disable the sensing chains between runs.
  const bool highStopped = !highEnabled || writeReg(kHighGCtrl, 0);
  const bool accelStopped = writeReg(kCtrl1, 0);
  const bool gyroStopped = writeReg(kCtrl2, 0);
  if (finishStatus[0] == 'o' && !(highStopped && accelStopped && gyroStopped)) {
    finishStatus = "powerdown_error";
  }
  Wire.setClock(kProbeClock);
  dump(profile, highEnabled, elapsedUs, finishStatus);
}
}  // namespace

void setup() {
  Serial.begin(115200);
  Wire.begin();  // XIAO D4/D5. Wire1 hosts the onboard accelerometer.
  Wire.setClock(kProbeClock);
}

void loop() {
  if (!Serial.available()) { delay(1); return; }
  const char command = Serial.read();
  switch (command) {
    case 'p': probe(); break;
    case 'l': address = 0x6A; Serial.println("# ADDRESS,0x6A"); break;
    case 'h': address = 0x6B; Serial.println("# ADDRESS,0x6B"); break;
    case '1': case '2': case '3': runCapture(kProfiles[command - '1']); break;
    case '4':
      if (kHasHighG) runCapture(kProfiles[3]);
      else Serial.println("# ERROR,profile 4 needs LSM6DSV320X");
      break;
    case '\r': case '\n': break;
    default: Serial.println("# HELP,p=probe l/h=address 1=240 2=480 3=960 4=480_wide");
  }
}
