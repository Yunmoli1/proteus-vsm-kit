;=========================================================================
;  电子钟 / 定时闹钟  (8086 + 8255A + 8253A + 8259)
;  平台: Proteus 8.6 VSM  -  Intel 8086 模型
;  8086 属性:
;    Program File = clock.hex
;    CLOCK_EXT    = 0
;    CLOCK        = 1000KHz
;    LOAD_SEG     = 0x0800
;    DBG_MEM_SIZE = 0x10000  (务必手动修改, 默认是 0x00000)
;
;  端口地址 (74LS138: A=A3 B=A4 C=A5  G1=A7  /G2A=A6  /G2B=8086 M/IO#)
;    8255A  PA  0080H   PB  0082H   PC  0084H   CTL 0086H
;    8253A  T0  0088H   T1  008AH   T2  008CH   CTL 008EH
;    8259   A0=0 0090H  A0=1 0092H
;
;  8255(方式字 81H): PA=段码输出  PB=位选输出  PC0..3=按键输入  PC4=GATE2
;  8253: T0 1MHz/2000 = 500Hz(2ms) -> 8259 IR0 ; T2 1MHz/1000 = 1kHz 方波 -> 发声
;        每次 2ms 中断切换并保持 1 位数码管 (脉宽 2ms > Proteus TTRIGMIN=1ms, 83Hz 无闪烁)
;  8259: SP#/EN# 接 VCC(单片), IR0 -> INT 20H (向量在 0000:0080H)
;
;  按键: K1(PC0)=模式  K2(PC1)=加1  K3(PC2)=闹钟开关  K4(PC3)=退出/停铃
;  显示:
;    正常模式: HH.MM.SS (闹钟开启时第 6 位小数点点亮, 即 HH.MM.SS.)
;    调闹钟模式(mode 3/4): HH.MM.A1(开) 或 HH.MM.A0(关), 对应字段 0.5s 亮灭闪烁
;=========================================================================
        CPU  8086
        BITS 16
        ORG  0x0000                ; Proteus 8086 加载 .COM 从 cs=LOAD_SEG+0x10, ip=0x0000 启动

;------------------ 端口定义 ------------------
PPI_PA   equ 0x0080
PPI_PB   equ 0x0082
PPI_PC   equ 0x0084
PPI_CTL  equ 0x0086
TMR_T0   equ 0x0088
TMR_T1   equ 0x008A
TMR_T2   equ 0x008C
TMR_CTL  equ 0x008E
PIC_A0   equ 0x0090
PIC_A1   equ 0x0092

;=============================================================
start:
        cli
        mov  ax, cs
        mov  ds, ax
        mov  es, ax
        mov  ss, ax
        mov  sp, 0x2000            ; 堆栈放在 0800:2000 (线性 0A000H)

;------------------ 1. 变量初始化 (BCD 格式) ------------------
        mov  byte [hour], 0x12     ; 初始时间 12:00:00 (BCD 码 0x12)
        mov  byte [min], 0x00
        mov  byte [sec], 0x00
        mov  byte [al_h], 0x07     ; 默认闹钟 07:00
        mov  byte [al_m], 0x00
        mov  byte [al_en], 0
        mov  byte [al_ring], 0
        mov  word [tick], 0
        mov  byte [flag_sec], 0
        mov  byte [flag_key], 0
        mov  byte [key_cnt], 0
        mov  byte [key_prev], 0
        mov  byte [key_latched], 0
        mov  byte [mode], 0
        mov  byte [scan_idx], 0

;------------------ 2. 8255 初始化 -------------
        mov  dx, PPI_CTL
        mov  al, 0x81              ; 1000_0001B: PA出 PB出 PC高4出(GATE2) PC低4入(按键)
        call ppi_out
        mov  dx, PPI_PA
        xor  al, al
        call ppi_out
        mov  dx, PPI_PB
        xor  al, al
        call ppi_out
        mov  dx, PPI_PC
        xor  al, al                ; 直接写 PC 口(高4位输出): 复位 PC4 -> GATE2=0 (避开 Proteus 8255 BSR Bug)
        call ppi_out

;------------------ 3. 8253 初始化 -------------
        mov  dx, TMR_CTL
        mov  al, 0x34              ; T0 方式2(分频器) 先低后高 二进制
        out  dx, al
        mov  dx, TMR_T0
        mov  al, 0xD0              ; 2000 = 0x07D0 -> 500Hz (每 2ms 中断 1 次)
        out  dx, al
        mov  al, 0x07
        out  dx, al

        mov  dx, TMR_CTL
        mov  al, 0xB6              ; T2 方式3(方波) 先低后高 二进制
        out  dx, al
        mov  dx, TMR_T2
        mov  al, 0xE8              ; 1000 = 0x03E8 -> 1kHz
        out  dx, al
        mov  al, 0x03
        out  dx, al

;------------------ 4. 8259 初始化 -------------
        mov  dx, PIC_A0
        mov  al, 0x13              ; ICW1 边沿触发 单片 需要ICW4
        out  dx, al
        mov  dx, PIC_A1
        mov  al, 0x20              ; ICW2 IR0 -> INT 20H
        out  dx, al
        mov  al, 0x01              ; ICW4 8086方式 非自动EOI
        out  dx, al
        mov  al, 0xFE              ; OCW1 只开放 IR0
        out  dx, al

;------------------ 5. 装中断向量 -------------
        xor  ax, ax
        mov  es, ax
        mov  ax, isr
        mov  [es:0x80], ax         ; INT 20H 偏移
        mov  ax, cs
        mov  [es:0x82], ax         ; INT 20H 段基
        push cs
        pop  es

        call build_disp            ; 先填充一次显示缓冲区
        sti

;=============================================================
;  主循环 (完全非阻塞: 1s 走时 + 20ms 按键扫描, 绝不阻塞走秒)
;=============================================================
main:
        cmp  byte [flag_sec], 1    ; 到 1 秒了吗
        jne  main_key
        mov  byte [flag_sec], 0
        call tick_second
        call build_disp            ; 秒数变化后立刻更新显示缓冲区
main_key:
        cmp  byte [flag_key], 1    ; 每 20ms 扫描一次按键并更新闪烁
        jne  main
        mov  byte [flag_key], 0
        call scan_keys
        call build_disp
        jmp  main

;=============================================================
;  1 秒处理: 时分秒 BCD 进位 + 闹钟 + 整点提示
;=============================================================
tick_second:
        mov  al, [sec]
        add  al, 1                 ; 用 add 而非 inc, 确保 CF 正确供 DAA 使用
        daa
        cmp  al, 0x60
        jb   ts_sec_ok
        xor  al, al
        mov  [sec], al
        jmp  ts_min
ts_sec_ok:
        mov  [sec], al
        jmp  ts_alarm

ts_min:
        mov  al, [min]
        add  al, 1
        daa
        cmp  al, 0x60
        jb   ts_min_ok
        xor  al, al
        mov  [min], al
        jmp  ts_hour
ts_min_ok:
        mov  [min], al
        jmp  ts_alarm

ts_hour:
        mov  al, [hour]
        add  al, 1
        daa
        cmp  al, 0x24
        jb   ts_hour_ok
        xor  al, al
ts_hour_ok:
        mov  [hour], al

ts_alarm:
        cmp  byte [al_ring], 1
        je   ts_ring
        cmp  byte [al_en], 0
        je   ts_beep
        mov  al, [hour]
        cmp  al, [al_h]
        jne  ts_beep
        mov  al, [min]
        cmp  al, [al_m]
        jne  ts_beep
        cmp  byte [sec], 0
        jne  ts_beep
        mov  byte [al_ring], 1
        mov  word [ring_cnt], 30
        call beep_on
        jmp  ts_done
ts_ring:
        dec  word [ring_cnt]
        jnz  ts_done
        mov  byte [al_ring], 0
        call beep_off
        jmp  ts_done

ts_beep:                           ; 整点提示音: 00 分 01 秒响 2 秒
        cmp  byte [min], 0
        jne  ts_done
        cmp  byte [sec], 1
        jne  ts_beep_off
        call beep_on
        jmp  ts_done
ts_beep_off:
        cmp  byte [sec], 3
        jne  ts_done
        call beep_off
ts_done:
        ret

;=============================================================
;  8255A 安全读写子程序 (每次访问后读 0000H 将 /CS 拉回高电平 1,
;  防止 Proteus 8086 内部内存模式下 M/IO# 持续为 0 导致 /CS 锁死在低电平)
;=============================================================
ppi_out:
        out  dx, al
        push ax
        push dx
        xor  dx, dx                ; DX=0000H (A7=0) -> 74LS138 关闭所有 /CS
        in   al, dx
        pop  dx
        pop  ax
        ret

ppi_in:
        in   al, dx
        push ax
        push dx
        xor  dx, dx
        in   al, dx
        pop  dx
        pop  ax
        ret

;=============================================================
;  发声控制 (8255 PC4 -> 8253 GATE2)
;=============================================================
beep_on:
        push dx
        push ax
        mov  dx, PPI_PC
        mov  al, 0x10              ; 直接置位 PC4 -> GATE2=1 (避开 Proteus 8255 BSR 模式屏蔽方式0的 Bug)
        call ppi_out
        pop  ax
        pop  dx
        ret

beep_off:
        push dx
        push ax
        mov  dx, PPI_PC
        xor  al, al                ; 直接复位 PC4 -> GATE2=0
        call ppi_out
        pop  ax
        pop  dx
        ret

;=============================================================
;  显示缓冲区更新:
;    mode 0/1/2: 显示当前时间 HH.MM.SS
;    mode 3/4  : 显示闹钟时间 HH.MM.A1(开) / HH.MM.A0(关)
;    设置模式下被选中字段按 0.5s 亮 / 0.5s 灭闪烁 (由 tick<50 控制)
;=============================================================
build_disp:
        mov  al, [mode]
        cmp  al, 3
        jae  bd_alarm_view

;--- 正常 / 调时 / 调分: 显示 hour / min / sec ---
        mov  cl, 4                 ; 真 8086 不支持 shr al,4 立即数, 必须用 CL!
        mov  al, [hour]
        mov  ah, al
        shr  al, cl
        and  ah, 0x0F
        mov  [disp+0], al
        mov  [disp+1], ah

        mov  al, [min]
        mov  ah, al
        shr  al, cl
        and  ah, 0x0F
        mov  [disp+2], al
        mov  [disp+3], ah

        mov  al, [sec]
        mov  ah, al
        shr  al, cl
        and  ah, 0x0F
        mov  [disp+4], al
        mov  [disp+5], ah
        jmp  bd_blink

;--- 调闹时 / 调闹分: 显示 al_h / al_m / A + al_en ---
bd_alarm_view:
        mov  cl, 4
        mov  al, [al_h]
        mov  ah, al
        shr  al, cl
        and  ah, 0x0F
        mov  [disp+0], al
        mov  [disp+1], ah

        mov  al, [al_m]
        mov  ah, al
        shr  al, cl
        and  ah, 0x0F
        mov  [disp+2], al
        mov  [disp+3], ah

        mov  byte [disp+4], 0x0A   ; 显示字母 'A' (Alarm)
        mov  al, [al_en]
        and  al, 0x01
        mov  [disp+5], al          ; 显示 '1'(闹钟开) 或 '0'(闹钟关)

;--- 闪烁控制: tick >= 250 (后 0.5 秒) 时熄灭当前编辑位 ---
bd_blink:
        mov  al, [mode]
        cmp  al, 0
        je   bd_done
        cmp  word [tick], 250      ; 0..249 亮 (0.5s), 250..499 灭 (0.5s)
        jb   bd_done

        cmp  al, 1                 ; mode 1: 调时 -> 时位闪烁
        je   bd_blank_h
        cmp  al, 3                 ; mode 3: 调闹时 -> 闹时闪烁
        je   bd_blank_h
        cmp  al, 2                 ; mode 2: 调分 -> 分位闪烁
        je   bd_blank_m
        cmp  al, 4                 ; mode 4: 调闹分 -> 闹分闪烁
        je   bd_blank_m
        jmp  bd_done

bd_blank_h:
        mov  byte [disp+0], 0x0F
        mov  byte [disp+1], 0x0F
        jmp  bd_done
bd_blank_m:
        mov  byte [disp+2], 0x0F
        mov  byte [disp+3], 0x0F
bd_done:
        ret

;=============================================================
;  键盘扫描 (PC0..PC3 低有效, 20ms 非阻塞状态机消抖 + 边沿触发)
;=============================================================
scan_keys:
        mov  dx, PPI_PC
        call ppi_in
        not  al
        and  al, 0x0F              ; 1=按下, 0=松开
        cmp  al, [key_prev]        ; 连续两次(间隔 20ms)读数一致才确认稳定
        je   sk_stable
        mov  [key_prev], al
        ret
sk_stable:
        mov  bl, [key_latched]
        cmp  al, bl                ; 状态未变化则不重复响应
        je   sk_ret
        mov  [key_latched], al
        not  bl
        and  bl, al                ; 只提取“新按下”的位 (0->1 上升沿), 某键按住时绝不干扰其他键
        jz   sk_ret

        shr  bl, 1
        jnc  sk_k2
        call key_mode
        ret
sk_k2:  shr  bl, 1
        jnc  sk_k3
        call key_inc
        ret
sk_k3:  shr  bl, 1
        jnc  sk_k4
        call key_alarm
        ret
sk_k4:  call key_exit
sk_ret:
        ret

;--- K1 模式键: 0正常 1调时 2调分 3调闹时 4调闹分 ---
key_mode:
        mov  al, [mode]
        inc  al
        cmp  al, 5
        jb   km_ok
        xor  al, al
km_ok:  mov  [mode], al
        ret

;--- K2 加 1 键 ---
key_inc:
        mov  al, [mode]
        cmp  al, 1
        je   ki_hour
        cmp  al, 2
        je   ki_min
        cmp  al, 3
        je   ki_ah
        cmp  al, 4
        je   ki_am
        ret
ki_hour:
        mov  al, [hour]
        add  al, 1
        daa
        cmp  al, 0x24
        jb   ki_h_ok
        xor  al, al
ki_h_ok:
        mov  [hour], al
        ret
ki_min:
        mov  al, [min]
        add  al, 1
        daa
        cmp  al, 0x60
        jb   ki_m_ok
        xor  al, al
ki_m_ok:
        mov  [min], al
        ret
ki_ah:
        mov  al, [al_h]
        add  al, 1
        daa
        cmp  al, 0x24
        jb   ki_ah_ok
        xor  al, al
ki_ah_ok:
        mov  [al_h], al
        ret
ki_am:
        mov  al, [al_m]
        add  al, 1
        daa
        cmp  al, 0x60
        jb   ki_am_ok
        xor  al, al
ki_am_ok:
        mov  [al_m], al
        ret

;--- K3 闹钟开关 (正常模式或调闹钟模式下均可直接切换) ---
key_alarm:
        cmp  byte [al_en], 0
        jne  ka_off
        mov  byte [al_en], 1
        ret
ka_off:
        mov  byte [al_en], 0
        mov  byte [al_ring], 0
        call beep_off
        ret

;--- K4 退出设置 / 停铃 ---
key_exit:
        mov  byte [mode], 0
        cmp  byte [al_ring], 1
        jne  ke_ret
        mov  byte [al_ring], 0
        call beep_off
ke_ret:
        ret

;=============================================================
;  中断服务程序 INT 20H: 500Hz(2ms) 节拍 + 6 位数码管零阻塞动态扫描
;  每次中断切换并保持 1 位数码管点亮 2ms (> Proteus TTRIGMIN=1ms)
;=============================================================
isr:
        push ax
        push bx
        push cx
        push dx

        mov  dx, PIC_A0
        mov  al, 0x20              ; 向 8259 发普通 EOI
        out  dx, al

        ; 先消隐位选, 防切换重影
        mov  dx, PPI_PB
        xor  al, al
        call ppi_out

        ; 取当前位索引 scan_idx (0..5)
        mov  bl, [scan_idx]
        xor  bh, bh
        mov  al, [disp+bx]
        and  al, 0x0F
        mov  cl, bl                ; 保存位号 0..5 到 CL
        mov  bl, al
        xor  bh, bh
        mov  al, [seg_tab+bx]      ; 查共阴段码

        cmp  cl, 1                 ; 第 2 位加小数点 (HH.)
        jne  isr_nd1
        or   al, 0x80
isr_nd1:
        cmp  cl, 3                 ; 第 4 位加小数点 (MM.)
        jne  isr_nd2
        or   al, 0x80
isr_nd2:
        cmp  cl, 5                 ; 第 6 位小数点作闹钟开启指示灯
        jne  isr_nd3
        cmp  byte [al_en], 1
        jne  isr_nd3
        or   al, 0x80
isr_nd3:
        mov  dx, PPI_PA
        call ppi_out               ; 送段码

        mov  al, 1
        shl  al, cl                ; 位选掩码 1 << scan_idx (PB0..PB5)
        mov  dx, PPI_PB
        call ppi_out               ; 保持点亮直到下一次 2ms 中断

        ; 位号递进 0..5 循环
        inc  cl
        cmp  cl, 6
        jb   isr_idx_ok
        xor  cl, cl
isr_idx_ok:
        mov  [scan_idx], cl

        ; 每 10 次中断 (20ms) 触发一次非阻塞按键扫描与闪烁刷新
        inc  byte [key_cnt]
        cmp  byte [key_cnt], 10
        jb   isr_tick
        mov  byte [key_cnt], 0
        mov  byte [flag_key], 1
isr_tick:
        ; 500 次 × 2ms = 1.000 秒
        inc  word [tick]
        cmp  word [tick], 500
        jb   isr_done
        mov  word [tick], 0
        mov  byte [flag_sec], 1
isr_done:
        pop  dx
        pop  cx
        pop  bx
        pop  ax
        iret

;=============================================================
;  延时子程序 (8086 @1MHz, loop = 17 个时钟)
;=============================================================
dly10:                             ; 约 13.6 ms 消抖
        push cx
        mov  cx, 800
d10_1:  loop d10_1
        pop  cx
        ret

dly04:                             ; 约 0.42 ms 显示定时
        push cx
        mov  cx, 25
d04_1:  loop d04_1
        pop  cx
        ret

;=============================================================
;  数据区
;=============================================================
seg_tab:
        db 0x3F, 0x06, 0x5B, 0x4F, 0x66, 0x6D, 0x7D, 0x07
        db 0x7F, 0x6F, 0x77, 0x00, 0x00, 0x00, 0x00, 0x00
                                   ; 共阴 0-9, 0x0A='A', 0x0F=灭

hour     db 0x12
min      db 0x00
sec      db 0x00
al_h     db 0x07
al_m     db 0x00
al_en    db 0
al_ring  db 0
tick        dw 0
flag_sec    db 0
flag_key    db 0
key_cnt     db 0
key_prev    db 0
key_latched db 0
mode        db 0
scan_idx db 0
ring_cnt dw 30
disp     db 0,0,0,0,0,0

        align 16, db 0xFF          ; 尾部补齐到 16 字节边界
