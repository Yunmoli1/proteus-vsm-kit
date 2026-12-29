;=========================================================================
;  七音阶简易电子琴  (8086 + 8255A + 8253A)
;  平台: Proteus 8.6 VSM  -  Intel 8086 模型
;  8086 属性:
;    Program File = organ.com
;    CLOCK_EXT    = 0
;    CLOCK        = 1000KHz
;    LOAD_SEG     = 0x0800
;    DBG_MEM_SIZE = 0x10000  (务必手动修改, 默认是 0x00000)
;
;  端口地址 (74LS138: A=A3 B=A4 C=A5  G1=A7  /G2A=A6  /G2B=8086 M/IO#)
;    8255A  PA  0080H   PB  0082H   PC  0084H   CTL 0086H
;    8253A  T0  0088H   T1  008AH   T2  008CH   CTL 008EH
;
;  8255A (方式字 90H):
;    PA0..PA6 输入: 琴键 1~7 (低有效, 外接 10k 上拉)
;    PA7      输入: 演示曲键 K8 (可选, 按下自动演奏《小星星》, 不用时上拉 VCC)
;    PB0..PB7 输出: 1 位共阴数码管段码 (显示当前音阶 1~7, 静音时显示 '-')
;    PC4      输出: 8253A GATE0 发声门控 (直接写 PC 口 10H=开 / 00H=关, 避开 Proteus 8255 BSR Bug)
;
;  8253A (CLK0 = 1 MHz, 方式 3 对称方波):
;    严格按任务书标称频率表计算初值 (N = 1,000,000 / f):
;      1: 440.00 Hz -> 2273 (08E1H)    5: 659.26 Hz -> 1517 (05EDH)
;      2: 493.88 Hz -> 2025 (07E9H)    6: 739.99 Hz -> 1351 (0547H)
;      3: 554.37 Hz -> 1804 (070CH)    7: 830.61 Hz -> 1204 (04B4H)
;      4: 587.33 Hz -> 1703 (06A7H)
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
TMR_CTL  equ 0x008E

;=============================================================
start:
        cli
        mov  ax, cs
        mov  ds, ax
        mov  es, ax
        mov  ss, ax
        mov  sp, 0x2000            ; 堆栈放在 0800:2000

;------------------ 1. 变量初始化 ------------------
        mov  byte [cur_note], 0    ; 当前音阶 0=静音, 1..7=音阶 1~7

;------------------ 2. 8255A 初始化 ------------------
        mov  dx, PPI_CTL
        mov  al, 0x90              ; 1001_0000B: PA入, PB出, PC高4出, PC低4出
        call ppi_out
        call sound_off             ; 直接写 PC 口复位 PC4 -> GATE0=0 静音
        mov  dx, PPI_PB
        mov  al, 0x40              ; 数码管初始显示 '-'
        call ppi_out

;------------------ 3. 8253A T0 预设 ------------------
        mov  dx, TMR_CTL
        mov  al, 0x36              ; T0 方式3(方波) 先低后高 二进制
        out  dx, al
        mov  dx, TMR_T0
        mov  al, 0xE1              ; 预装音阶 1 初值 2273 (08E1H), GATE0=0 暂不发声
        out  dx, al
        mov  al, 0x08
        out  dx, al

;=============================================================
;  主循环: 持续扫描琴键 1~7 (PA0~PA6) 与演示键 K8 (PA7)
;    - 按下某键 -> 查表装载 8253 初值并开启 GATE0, 保持按下即连续发音
;    - 换键     -> 立即切换对应频率与数码管显示
;    - 松开     -> 关闭 GATE0 静音, 数码管恢复 '-'
;=============================================================
main:
        mov  dx, PPI_PA
        call ppi_in
        not  al                    ; 低有效按键转为高有效位掩码
        mov  bl, al
        call dly10                 ; 约 10 ms 消抖
        call ppi_in
        not  al
        cmp  al, bl
        jne  main                  ; 抖动阶段忽略

;--- 1. 无任何键按下 -> 若正在发声则停止 ---
        or   al, al
        jnz  chk_demo
        cmp  byte [cur_note], 0
        je   main
        mov  byte [cur_note], 0
        call sound_off
        mov  dx, PPI_PB
        mov  al, 0x40              ; 静音显示 '-'
        call ppi_out
        jmp  main

;--- 2. 检查是否按下 K8 (PA7 演示曲键) ---
chk_demo:
        test al, 0x80
        jz   decode_key
wait_k8_rel:                       ; 等待 K8 松开后开始演奏
        call dly10
        mov  dx, PPI_PA
        call ppi_in
        test al, 0x80
        jz   wait_k8_rel
        call play_demo
        jmp  main

;--- 3. 解码 PA0~PA6 -> 音阶 1..7 ---
decode_key:
        mov  cl, 1                 ; 音阶编号从 1 开始
dk_loop:
        shr  al, 1
        jc   dk_found
        inc  cl
        cmp  cl, 8
        jb   dk_loop
        jmp  main

dk_found:
        cmp  cl, [cur_note]        ; 若还是刚才按着的同一琴键, 保持连续发音
        je   main
        mov  [cur_note], cl
        mov  al, cl
        call play_note             ; 切换到新音阶并持续发声
        jmp  main

;=============================================================
;  发声子程序: 输入 AL = 音阶 (1..7)
;=============================================================
play_note:
        push ax
        push bx
        push dx
        push si

        mov  bl, al                ; 保存 1..7 用于查段码
        call sound_off             ; 先关 GATE0 防止重载过程产生杂脉冲

        ; 查 16 位分频初值表 freq_tab[(AL-1)*2]
        dec  al
        xor  ah, ah
        shl  ax, 1
        mov  si, ax
        mov  bx, [freq_tab + si]   ; BL=低字节, BH=高字节

        ; 写入 8253A T0 (方式 3 对称方波)
        mov  dx, TMR_CTL
        mov  al, 0x36
        out  dx, al
        mov  dx, TMR_T0
        mov  al, bl
        out  dx, al
        mov  al, bh
        out  dx, al

        ; 数码管显示当前音阶数字 1~7
        mov  bl, [cur_note]
        xor  bh, bh
        mov  al, [seg_tab + bx]
        mov  dx, PPI_PB
        call ppi_out

        call sound_on              ; 开 GATE0 输出稳定方波

        pop  si
        pop  dx
        pop  bx
        pop  ax
        ret

;=============================================================
;  8255A 安全读写子程序 (每次访问后读 0000H 将 /CS 拉回高电平 1)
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
;  发声门控 (直接写 8255A PC 口控制 PC4 -> 8253A GATE0, 避开 BSR Bug)
;=============================================================
sound_on:
        push dx
        push ax
        mov  dx, PPI_PC
        mov  al, 0x10              ; 直接置位 PC4 -> GATE0=1
        call ppi_out
        pop  ax
        pop  dx
        ret

sound_off:
        push dx
        push ax
        mov  dx, PPI_PC
        xor  al, al                ; 直接复位 PC4 -> GATE0=0
        call ppi_out
        pop  ax
        pop  dx
        ret

;=============================================================
;  扩展功能: 自动演示曲《小星星》前两句
;=============================================================
play_demo:
        push ax
        push cx
        push si
        mov  si, demo_song
pd_loop:
        mov  al, [si]              ; 取音阶 (0=结束)
        or   al, al
        jz   pd_done
        mov  [cur_note], al
        call play_note
        mov  cl, [si+1]            ; 取节拍数 (每拍约 280 ms)
        xor  ch, ch
pd_beat:
        call dly280
        loop pd_beat
        call sound_off             ; 音符间短暂断音 40 ms, 层次清晰
        call dly40
        add  si, 2
        jmp  pd_loop
pd_done:
        mov  byte [cur_note], 0
        call sound_off
        mov  dx, PPI_PB
        mov  al, 0x40              ; 恢复显示 '-'
        call ppi_out
        pop  si
        pop  cx
        pop  ax
        ret

;=============================================================
;  软件延时子程序 (8086 @1MHz, loop = 17 时钟)
;=============================================================
dly10:                             ; 约 10.2 ms 消抖
        push cx
        mov  cx, 600
d10_1:  loop d10_1
        pop  cx
        ret

dly40:                             ; 约 40 ms 音符间隔
        push cx
        mov  cx, 2350
d40_1:  loop d40_1
        pop  cx
        ret

dly280:                            ; 约 280 ms (1 拍)
        push cx
        mov  cx, 7
d280_1:
        call dly40
        loop d280_1
        pop  cx
        ret

;=============================================================
;  数据区
;=============================================================
; 音阶 1~7 分频初值表 (CLK0 = 1,000,000 Hz)
freq_tab:
        dw 2273                    ; 1: 440.00 Hz (08E1H, 实测 439.95 Hz)
        dw 2025                    ; 2: 493.88 Hz (07E9H, 实测 493.83 Hz)
        dw 1804                    ; 3: 554.37 Hz (070CH, 实测 554.32 Hz)
        dw 1703                    ; 4: 587.33 Hz (06A7H, 实测 587.20 Hz)
        dw 1517                    ; 5: 659.26 Hz (05EDH, 实测 659.20 Hz)
        dw 1351                    ; 6: 739.99 Hz (0547H, 实测 740.19 Hz)
        dw 1204                    ; 7: 830.61 Hz (04B4H, 实测 830.56 Hz)

; 共阴 7 段数码管段码表 (索引 0='-', 1..7='1'..'7')
seg_tab:
        db 0x40                    ; 0: '-' (静音)
        db 0x06                    ; 1
        db 0x5B                    ; 2
        db 0x4F                    ; 3
        db 0x66                    ; 4
        db 0x6D                    ; 5
        db 0x7D                    ; 6
        db 0x07                    ; 7

; 演示曲《小星星》前两句: (音阶, 拍数), 以 0 结束
demo_song:
        db 1,1, 1,1, 5,1, 5,1, 6,1, 6,1, 5,2
        db 4,1, 4,1, 3,1, 3,1, 2,1, 2,1, 1,2
        db 0,0

cur_note db 0

        align 16, db 0xFF
