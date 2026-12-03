# GBGM：颤音 / SSG 鼓问题的核查报告

> 起因：播放器层提交 `GBGM-SSG-DRUM-ISSUE.md`（2026-12-02），结论是「FM 音不对 = 颤音表按
> unsigned 读；修好后 SSG 鼓缩水、部分颤音丢失」。
> 本报告用真驱动反汇编逐条核对那份报告的判断，并说明模型侧已做的修正。
>
> 反汇编基准：`build/_gbgm/gbgm_play.bin`（HOOT 内存里抓的同一份 build，表与本地导出
> 384/384 相同）。

## 0. 一句话结论

**那份报告的根因判断是对的，而且不止影响 FM**：颤音表按 unsigned 读会让 `pitch_off`
变成 +249..+255 这种值，FM 的 fnum 直接跑飞。我的模型（`drivers/gbgm/gbgm.py`）也有同样的
bug —— 修掉之后，GBGM 的**忠实档寄存器对拍从 339 条一致提升到 6667 条一致**：原来那个
"空闲槽 fnum 轮询差异"其实只是这个 bug 在静音槽上的表象。

其余几条：SSG 相位确实少了 `inc`（真 bug）；`s.prog` 确实该在 SSG note-on 时写（真 bug）；
但**"冻结整个 slot 5" 是错的方向**，真驱动对 SSG 三槽的 phase/level 每 tick 都在推进。

## 1. 逐条回答（对应原报告 §5 的六个问题）

### Q1 鼓占用 SSG A 时，INT14 还推进 SSG A 的 phase/level 吗？

**推进。** 引擎 `0x2A95` 的 SSG 循环（`0x2B14` → `bl=3..5`）**没有任何鼓相关判断**，
每一轮都走完：读相位 → 衰减/颤音 → `inc ch` → 存回 `[bp+di+0xD]` → `call 0x2DDD`。

鼓的"占用"只体现在 **`0x2DDD` 的入口判断**：

```asm
2DDD: cmp al, 3        ; slot 3（SSG C）
2DDF: je  0x2DFB       ;   → 正常下发
2DE1: cmp al, 4        ; slot 4（SSG B）
2DE3: jne 0x2DF0
2DE5:   cmp byte [0x225C], 2
2DEB:   jne 0x2DFB     ;   鼓 id != 2 → 正常下发
2DED:   jmp 0x2F3C     ;   鼓 id == 2 → **直接 ret**
2DF0: cmp byte [0x225C], 1
2DF6: jb  0x2DFB       ;   鼓 id == 0（空闲）→ 正常下发
2DF8: jmp 0x2F3C       ;   鼓 id >= 1 → **直接 ret**
```

`0x2F3C` 就是上一段例程末尾的 `ret` —— 所以是"这一 tick 不写"，**不是**"冻结整个槽"。

`[0x225C]` 是**鼓表里的 id 字节**（`0x3012: mov [0x225C], al`，`al` 来自鼓表 `[bx+2]`）。
这份 build 的 16 面鼓**全是 id = 1**（见 `tables/gbgm_code_tables.json` 的 `drums[].id`），
所以 slot 4 那条 `id == 2` 分支是**死代码**，实际只会出现"slot 5 被跳过"。

### Q2 鼓结束后 SSG A 的 volume/tone/mixer 由谁恢复？

**没有人"恢复"——只是下一 tick 的 `0x2DDD(5)` 重新开始下发**，用的是槽 5 里保存的
（ch5 旋律的）`note_byte / volume / level`。因为引擎在鼓播放期间一直推进 slot 5 的
phase/level，所以恢复时是"接着往下走"的状态，而不是"鼓开始前"的快照。

鼓结束时（`0x3060`）只做两件事：

```asm
3067: [0x225B] = 0xFF          ; 当前优先级 = 空闲
306F: ah = 8; al = 0
3071: call 0x2984              ; 写 0x08 = 0（SSG A 音量 0）
3074: cmp [0x225C], 2
307A: [0x225C] = 0
3080: je 0x3085
3082: jmp 0x31BB               ; id != 2 → 就写 0x08
3085: ah = 9; call 0x2984      ; id == 2 → 写 0x09 = 0（SSG B）
```

⇒ **模型里"冻结整个 slot 5"反而错**：那会让 level 停住不衰减，鼓结束后恢复时电平是
"鼓开始时"的旧值，等于把 SSG A 的衰减轨迹抹掉——这正好可能是你们听到"缩水"的来源。

### Q3 `0x3679` 的 `_ssg_apply(3)` 是鼓 note-off 的正确行为吗？

**是。** 真驱动就这么写：

```asm
365B: cmp al, 9          ; 通道 == 9
365D: jne 0x367E
365F: cmp word [0x206F], 0     ; RHY 能力字
3665: je 0x3669
3667: jmp 0x367E
3669: or bl, bl          ; bl = 力度
366B: je  0x3679         ; 力度 0 → 走这里
366D: al = ah            ; 音符号
366F: [0x2253] = bl
3674: call 0x2FE5        ; 鼓 note-on
3677: jmp 0x367E
3679: mov al, 3
367B: call 0x2DDD        ; ← 对 **slot 3（SSG C）** 下发一次
```

但注意它**不会缩短鼓尾**：`0x2DDD(3)` 只是拿 slot 3 自己的状态重写 SSG C 的音量/音高。
槽 3 没变，写出来的值也没变。所以"怀疑 2"可以排除。

### Q4 SSG 的 `s.prog` 该取 MIDI program 吗？

**该取，而且必须在 note-on 时写。** SSG note-on（`0x36C9` 之后）：

```asm
36D9: cl = [si+1]        ; si = 0x21AB + ch*0xC，+1 = program|0x80
36DD: ch = [si+7]        ; +7 = CC7 音量
36E1: cmp cl, [di+1]     ; 和槽里的旧 program 比
36E5: jne 0x36FA
36E7:   cmp ch, [di+4]   ; 音量也相同 → 什么都不做
36EB:   je  0x370C
36FA: and cl, 0x7F       ; 去掉 0x80 标志
36FD: [di+1] = cl        ; ← slot+1 = program
3701: [di+4] = ch
3708: call 0x2BEE        ; 载入
```

引擎里查衰减位图用的就是这个 `[bp+di+1]`：

```asm
2B50: cl = [bp+di+1]           ; program
2B5A: si = (cl >> 3) + 0x226B  ; 位图
2B61: al = 0x80 >> (cl & 7)
2B68: test [si], al
```

⇒ 复刻漏写 `s.prog` 会让 SSG 一直用"默认 program"查衰减位图，**衰减速率就是错的**。
这条和"鼓缩水"没有直接关系（它影响的是 SSG 音符自己的电平衰减），但确实是 bug。

### Q5 `pitch_off` 是 signed 还是 unsigned？×4 的基准是什么？

**存的是原始字节，用到时 `cwde` 符号扩展**；SSG 再 `shl ax,2`（×4）。

FM（`0x2CFE` 例程）：

```asm
2D71: al = [bx+0xC]      ; pitch_off
2D74: cwde               ; ← 符号扩展
2D77: ax += word [si]    ; + 音高表值
2D79: bp = [bx+0xF]      ; + csm/fnum_extra word
2D82: ax += bp
2D8D: cmp ax, 0x800 → 越界则 fnum_extra=0x8000（静音）
```

SSG（`0x2DDD` 例程）：

```asm
2E6D: al = [si+0xC]
2E70: cwde               ; ← 符号扩展
2E71: shl ax, 2          ; ×4
2E74: bx += ax           ; 加到音高表的字偏移上
```

⇒ 所以 `_vib()` 返回**有符号**值、`pitch_off` 按有符号存，两处用法才都对。
你们 hack 里 `_s8` 的做法正确；我这边把"存的时候 `& 0xFF`"也去掉了。

### Q6 需要保存/恢复 SSG A 的寄存器吗？

**不需要。** 驱动没有保存/恢复（见 Q2），恢复完全靠"下一 tick 重新下发 + 槽状态里连续推进的
phase/level"。反过来，实现上应该严格照 Q1：**引擎照常推进，只在 `0x2DDD` 入口按
`[0x225C]` 提前返回**。

## 2. 模型侧（`drivers/gbgm/gbgm.py`）已做的修正

| # | 修正 | 依据 |
|---|---|---|
| 1 | `_vib()` 返回 `_s8(...)`（有符号） | 0x2D74 / 0x2E70 的 `cwde` |
| 2 | `_int14()` 的 SSG `ph <= 8` 分支补 `ph += 1`（含 0x3C→0x30 回卷） | 0x2B4E → 0x2B9F 的 `inc ch` |
| 3 | SSG 的 `pitch_off` 不再 `& 0xFF`（按有符号存） | 同上 |
| 4 | `_ssg_note_on()` 写 `s.prog = midi[ch].prog & 0x7F` | 0x36FA-0x36FD |

`0x2DDD` 的"鼓占用时跳过"逻辑模型原本就只跳过 `_ssg_apply(5)`（等价于驱动的"提前 ret"），
**没有**做"冻结整槽"，与驱动一致。

## 3. 验证

| 项目 | 结果 |
|---|---|
| `tools/model_selftest.py` | IBGM 18 + GBGM 16 例，全部通过 |
| GBGM 忠实档对拍 `Z1BG05`（300 tick） | **OK：公共前缀 2764 条完全一致**（修前是 339 条） |
| 同上加长到 3000 tick | 一致到第 **6667** 条（修前 339） |
| `_vib` 相位序列（槽 0，偶数不取反） | `1 4 7 8 7 4 -1 -4 -7 -8 -7 -4` ✓ 对称 |
| 开颤音的音色数 | 128 个音色里 **80** 个 `rec[26] != 0` |

那个 339 → 6667 的提升值得单独说一句：**之前被记成"空闲槽 fnum 轮询差异"的现象，其实就是
unsigned 颤音把静音槽的 `pitch_off` 加成了 +249/+255**，fnum 直接越界/跑飞。这条历史遗留问题
随这次修复一起消失了（剩余差异在 6667 条之后，性质待查）。

## 4. 给播放器层的建议

1. `_vib` 的 `_s8` 修复**保留**（这是根因）；
2. 3.3.1（SSG 相位 `inc`）和 3.3.2（`s.prog`）**保留**，两者都对；
3. **3.3.3（冻结整个 slot 5）建议回退**：驱动只跳过"下发"这一步，phase/level 要继续走。
   如果"缩水"在回退后仍在，下一步应该查的是：鼓结束后 `0x08=0` 与紧接着 `_ssg_apply(5)`
   的先后顺序（驱动是鼓结束时先写 `0x08=0`，下一 tick 才由引擎重新下发）；
4. `pitch_off` 在 SSG 路径记得 `×4`，FM 路径不加倍数（这一点 hack 里已经对了）。
