# -*- coding: utf-8 -*-
"""把「带时间戳的 OPNA 寄存器写流」渲染成 WAV（fmgen / 双 YM2608）。

事件格式：`(time_seconds, port, reg, value)`，port 0 = 0x188/0x18A 那颗、
port 1 = 0x18C/0x18E 那颗；reg 0x100+ 表示扩展寄存器组（通道 4-6 / ADPCM-B）。

两个外部资源都可以配置（命令行参数优先，其次环境变量，最后是默认值）：

| 资源 | 环境变量 | 默认 |
|---|---|---|
| `necopna_fmgen.dll` 所在目录 | `IBGM_OPNA_CORE` | `<仓库>/drivers/ibgm/core`（其次 NECOPN 工程、build/_render） |
| fmgen 的 RHY 采样目录（`2608_*.wav`） | `IBGM_RHYTHM_DIR` | `<仓库>/build/_render` |
| 主时钟 / 输出采样率 | `IBGM_OPNA_CLOCK` / `IBGM_OPNA_RATE` | 8000000 / 44100 |

**核心 DLL 的端口模型**（这是"FM MIDI 驱动怎么跑"的关键，来自 NECOPN 逆向）：
一个 handle 里装着**两颗 YM2608**，`port` 的 **bit0 选芯片**、**bit1 选扩展寄存器组**：

```
port 0 → chip0 的 0x188/0x18A（基础寄存器 0x00-0xFF）
port 1 → chip1 的 0x18C/0x18E（同上）
port 2 → chip0 的扩展组（0x100+：FM CH4-6 / ADPCM-B）
port 3 → chip1 的扩展组
```

IBGM 只用 port 0/1，而且**只用每颗芯片的 CH0-CH2**（CH3 是 CSM/3-slot 特殊通道，算子偏移
也不一样，驱动没实现）—— 所以"6 个 FM"实际是 **3 + 3**，音色加载器的 `sub ah,3` 就是在
chip0/chip1 之间切换。SSG（`0x00-0x0A`）和 RHY（`0x10-0x18`）**只有 chip0 有**，不跟着分。

RHY 采样缺失**不会报错**，只是鼓没声（其余照常），`OpnaRenderer.rhythm_loaded` 会是 False。
"""
import ctypes
import os
import wave
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

DEFAULT_CLOCK = int(os.environ.get('IBGM_OPNA_CLOCK', 8_000_000))
DEFAULT_RATE = int(os.environ.get('IBGM_OPNA_RATE', 44_100))
RHYTHM_DIR = Path(os.environ.get('IBGM_RHYTHM_DIR') or (REPO / 'build' / '_render'))
# 仓库自带一份专用的双 OPNA 核心（drivers/ibgm/core），其次才是 NECOPN 工程里的原件
CORE_DIR = Path(os.environ.get('IBGM_OPNA_CORE') or (REPO / 'drivers' / 'ibgm' / 'core'))
NECOPN_CORE = Path(r'D:\gf\necopn-drv-reverse-main\core')

# fmgen 会拼 "2608_<name>.wav"，一共 6 面鼓 + 1 个 RYM
RHYTHM_FILES = ('2608_bd.wav', '2608_sd.wav', '2608_top.wav',
                '2608_hh.wav', '2608_tom.wav', '2608_rim.wav', '2608_rym.wav')


def _load_dll(core=None):
    """找 necopna_fmgen.dll。

    顺序：显式指定（参数/环境变量）> 仓库自带 drivers/ibgm/core > NECOPN 工程 > build/_render。
    """
    explicit = (core is not None) or bool(os.environ.get('IBGM_OPNA_CORE'))
    cands = [Path(core or CORE_DIR)]
    if not explicit:
        cands += [NECOPN_CORE, RHYTHM_DIR]
    for c in cands:
        dll_path = c / 'necopna_fmgen.dll'
        if not dll_path.is_file():
            continue
        if hasattr(os, 'add_dll_directory'):
            try:
                os.add_dll_directory(str(c))
            except Exception:                      # noqa: BLE001
                pass
        dll = ctypes.CDLL(str(dll_path))
        dll.nopna_create.restype = ctypes.c_void_p
        dll.nopna_create.argtypes = [ctypes.c_uint32]
        dll.nopna_destroy.argtypes = [ctypes.c_void_p]
        dll.nopna_reset.argtypes = [ctypes.c_void_p]
        dll.nopna_write.argtypes = [ctypes.c_void_p, ctypes.c_uint32,
                                    ctypes.c_uint32, ctypes.c_uint32]
        dll.nopna_generate.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_int16),
                                       ctypes.c_uint32]
        dll.nopna_sample_rate.restype = ctypes.c_uint32
        dll.nopna_sample_rate.argtypes = [ctypes.c_void_p]
        dll.nopna_set_rhythm_rom.restype = ctypes.c_int
        dll.nopna_set_rhythm_rom.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint32]
        return dll
    raise FileNotFoundError(
        '找不到 YM2608 核心 necopna_fmgen.dll，试过：\n  %s\n'
        '  用 --opna-core 指定目录，或设环境变量 IBGM_OPNA_CORE'
        % '\n  '.join(str(c) for c in cands))


class OpnaRenderer:
    """按时间戳喂寄存器 + 生成音频。"""

    def __init__(self, clock=DEFAULT_CLOCK, rate=DEFAULT_RATE, rhythm_dir=RHYTHM_DIR,
                 core_dir=None):
        self.dll = _load_dll(core_dir)
        self.clock = clock
        self.rate = rate
        self.h = ctypes.c_void_p(self.dll.nopna_create(clock))
        if not self.h:
            raise RuntimeError('nopna_create 失败')
        self.dll.nopna_reset(self.h)
        self.native = self.dll.nopna_sample_rate(self.h) or (clock // 144)
        self.rhythm_loaded = False
        self.rhythm_missing = []
        if rhythm_dir and Path(rhythm_dir).is_dir():
            rd = Path(rhythm_dir)
            self.rhythm_missing = [n for n in RHYTHM_FILES
                                   if not (rd / n).is_file() and not (rd / n.upper()).is_file()]
            d = str(rd).encode()
            rc = self.dll.nopna_set_rhythm_rom(self.h, d, len(d))
            self.rhythm_loaded = (rc == 0)
        elif rhythm_dir:
            self.rhythm_missing = ['<整个目录不存在: %s>' % rhythm_dir]
        self.pcm = bytearray()
        self._acc = 0.0
        self._t = 0.0
        self._buf = (ctypes.c_int16 * (2 * 8192))()
        self.writes = 0

    def register_write(self, port, reg, val):
        self.dll.nopna_write(self.h, port & 3, reg & 0x1FF, val & 0xFF)
        self.writes += 1

    def advance(self, seconds):
        """生成到 time += seconds。

        注意：**必须按原生采样率算样本数**。核心是 clock/144（8 MHz → 55555 Hz），
        按 44100 算会让芯片时间跑慢 26%，整体低 4 个半音。
        """
        if seconds <= 0:
            return
        self._acc += seconds * self.native
        n = int(self._acc)
        self._acc -= n
        left = n
        while left > 0:
            chunk = min(left, 8192)
            self.dll.nopna_generate(self.h, self._buf, chunk)
            self.pcm += bytes(self._buf)[:chunk * 4]
            left -= chunk
        self._t += seconds

    def feed(self, events):
        """events: 已按时间排序的 (t, port, reg, val)。"""
        for t, port, reg, val in events:
            dt = t - self._t
            if dt > 0:
                self.advance(dt)
            self.register_write(port, reg, val)

    def finish(self, tail=1.0):
        if tail > 0:
            self.advance(tail)
        self.dll.nopna_destroy(self.h)

    def save(self, path):
        """写 WAV：原生率样本重采样到请求的 rate（线性插值，够用）。"""
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        data = bytes(self.pcm)
        out = data
        rate_out = int(round(self.native))
        if abs(self.rate - rate_out) > 1 and data:
            import numpy as np
            a = np.frombuffer(data, dtype='<i2').astype(np.float64)
            n_in = len(a) // 2
            n_out = int(n_in * self.rate / rate_out)
            idx = np.arange(n_out) * (rate_out / self.rate)
            i0 = np.floor(idx).astype(np.int64)
            i1 = np.minimum(i0 + 1, n_in - 1)
            frac = idx - i0
            ch0 = a[0::2][i0] * (1 - frac) + a[0::2][i1] * frac
            ch1 = a[1::2][i0] * (1 - frac) + a[1::2][i1] * frac
            inter = np.empty(n_out * 2, dtype='<i2')
            inter[0::2] = np.clip(np.round(ch0), -32768, 32767).astype('<i2')
            inter[1::2] = np.clip(np.round(ch1), -32768, 32767).astype('<i2')
            out = inter.tobytes()
            rate_out = self.rate
        with wave.open(str(p), 'wb') as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(rate_out)
            w.writeframes(out)
        return p


def render(events, out_path, clock=DEFAULT_CLOCK, rate=DEFAULT_RATE, tail=1.5,
           rhythm_dir=RHYTHM_DIR, core_dir=None, verbose=True):
    r = OpnaRenderer(clock=clock, rate=rate, rhythm_dir=rhythm_dir, core_dir=core_dir)
    if verbose and not r.rhythm_loaded:
        print('  [警告] RHY 采样没载入 -> 鼓声部会是静音。缺的文件：%s'
              % (', '.join(r.rhythm_missing[:4]) or '（目录为空？）'))
        print('    用 --rhy-dir 指定目录，或设 IBGM_RHYTHM_DIR'
              '（fmgen 要的是 2608_bd.wav / 2608_sd.wav / ... 共 7 个）')
    r.feed(events)
    r.finish(tail)
    p = r.save(out_path)
    return p, r
