;=========================================================================
;  十字路口交通信号灯控制系统  (8086 + 8255A + 8253A + 8259)
;  平台: Proteus 8.6 VSM  -  Intel 8086 模型
;  8086 属性:
;    Program File = traffic.com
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
;  8255A (方式字 81H):
;    PA0..PA5 输出 6 路交通灯 (高电平点亮):
;      PA0=南北(1,3)红灯  PA1=南北(1,3)黄灯  PA2=南北(1,3)绿灯
;      PA3=东西(2,4)红灯  PA4=东西(2,4)黄灯  PA5=东西(2,4)绿灯
;    PB0..PB7 输出 2 位共阴数码管段码 (倒计时, 可选接)
;    PC4..PC5 输出 2 位数码管位选 (经 ULN2003A 高有效: PC4=十位, PC5=个位)
;    PC0..PC2 输入 3 个控制键 (低有效, 不接按键时上拉到 VCC 即可自动运行):
;      K1(PC0)=紧急全红切换  K2(PC1)=夜间黄闪切换  K3(PC2)=加速演示(30s/10s)
;
;  8253A: T0 1MHz/10000 = 100Hz -> 8259 IR0
;  8259 : SP#/EN# 接 VCC(单片), IR0 -> INT 20H (向量在 0000:0080H)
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
PIC_A0   equ 0x0090
PIC_A1   equ 0x0092

;------------------ 灯光位掩码 (PA0..PA5) ------------------
LED_ALL_RED      equ 0x09          ; 南北红(PA0) + 东西红(PA3)
LED_NS_GREEN     equ 0x0C          ; 南北绿(PA2) + 东西红(PA3)
LED_NS_YEL_ON    equ 0x0A          ; 南北黄(PA1) + 东西红(PA3)
LED_NS_YEL_OFF   equ 0x08          ; 南北灭      + 东西红(PA3)
LED_EW_GREEN     equ 0x21          ; 南北红(PA0) + 东西绿(PA5)
LED_EW_YEL_ON    equ 0x11          ; 南北红(PA0) + 东西黄(PA4)
LED_EW_YEL_OFF   equ 0x01          ; 南北红(PA0) + 东西灭
LED_NIGHT_ON     equ 0x12          ; 南北黄(PA1) + 东西黄(PA4)
LED_NIGHT_OFF    equ 0x00          ; 全灭

;------------------ 状态编号 ------------------
ST_INIT_RED      equ 0             ; 初始四路口红灯全亮 (3s)
ST_NS_GREEN      equ 1             ; 1,3(南北)绿, 2,4(东西)红 (30s / 演示10s)
ST_NS_YELLOW     equ 2             ; 1,3(南北)黄闪, 2,4(东西)红 (3s)
ST_EW_GREEN      equ 3             ; 1,3(南北)红, 2,4(东西)绿 (30s / 演示10s)
ST_EW_YELLOW     equ 4             ; 1,3(南北)红, 2,4(东西)黄闪 (3s)

;=============================================================
start:
        cli
        mov  ax, cs
        mov  ds, ax
        mov  es, ax
        mov  ss, ax
        mov  sp, 0x2000            ; 堆栈放在 0800:2000

;------------------ 1. 变量初始化 ------------------
        mov  byte [state], ST_INIT_RED
        mov  byte [remain], 3      ; 初始四向全红 3 秒
        mov  byte [green_time], 30 ; 正常通车时间 30 秒
        mov  byte [sys_mode], 0    ; 0=正常 1=紧急全红 2=夜间黄闪
        mov  byte [tick], 0
        mov  byte [half_phase], 0
        mov  byte [flag_half], 0
        mov  byte [flag_sec], 0
        mov  byte [flag_key], 0
        mov  byte [key_cnt], 0
        mov  byte [key_prev], 0
        mov  byte [key_latched], 0
        mov  byte [scan_dig], 0

;------------------ 2. 8255A 初始化 ------------------
        mov  dx, PPI_CTL
        mov  al, 0x81              ; 1000_0001B: PA出 PB出 PC高4出 PC低4入
        call ppi_out
        mov  dx, PPI_PA
        mov  al, LED_ALL_RED       ; 上电立即四路口红灯全亮
        call ppi_out
        mov  dx, PPI_PB
        xor  al, al
        call ppi_out
        mov  dx, PPI_PC
        xor  al, al                ; 直接写 PC 口复位 PC4/PC5 (避开 Proteus 8255 BSR Bug)
        call ppi_out

;------------------ 3. 8253A 初始化 ------------------
        mov  dx, TMR_CTL
        mov  al, 0x34              ; T0 方式2(分频器) 先低后高 二进制
        out  dx, al
        mov  dx, TMR_T0
        mov  al, 0x10              ; 10000 = 0x2710 -> 1MHz / 10000 = 100Hz
        out  dx, al
        mov  al, 0x27
        out  dx, al

;------------------ 4. 8259 初始化 ------------------
        mov  dx, PIC_A0
        mov  al, 0x13              ; ICW1: 边沿触发 单片 需要ICW4
        out  dx, al
        mov  dx, PIC_A1
        mov  al, 0x20              ; ICW2: IR0 -> INT 20H
        out  dx, al
        mov  al, 0x01              ; ICW4: 8086方式 非自动EOI
        out  dx, al
        mov  al, 0xFE              ; OCW1: 只开放 IR0
        out  dx, al

;------------------ 5. 安装中断向量 0000:0080H ------------------
        xor  ax, ax
        mov  es, ax
        mov  ax, isr
        mov  [es:0x80], ax         ; INT 20H 偏移
        mov  ax, cs
        mov  [es:0x82], ax         ; INT 20H 段基
        push cs
        pop  es

        call update_outputs        ; 刷新初始灯光与倒计时显示
        sti

;=============================================================
;  主循环 (完全非阻塞: 1s 状态推进 + 0.5s 黄闪 + 20ms 按键扫描)
;=============================================================
main:
        cmp  byte [flag_sec], 1    ; 每 1 秒递减倒计时并推进状态机
        jne  main_chk_half
        mov  byte [flag_sec], 0
        call tick_second
        call update_outputs

main_chk_half:
        cmp  byte [flag_half], 1   ; 每 0.5 秒刷新一次黄灯闪烁状态
        jne  main_chk_key
        mov  byte [flag_half], 0
        call update_outputs

main_chk_key:
        cmp  byte [flag_key], 1    ; 每 20ms 非阻塞扫描一次控制键
        jne  main
        mov  byte [flag_key], 0
        call scan_keys
        jmp  main

;=============================================================
;  1 秒状态机推进
;=============================================================
tick_second:
        cmp  byte [sys_mode], 0    ; 紧急全红或夜间黄闪时暂停正常倒计时
        jne  ts_ret

        dec  byte [remain]
        jnz  ts_ret                ; 当前阶段时间未到, 继续保持

;--- 倒计时归零, 切换到下一状态 ---
        mov  al, [state]
        cmp  al, ST_INIT_RED
        je   ts_to_ns_g
        cmp  al, ST_NS_GREEN
        je   ts_to_ns_y
        cmp  al, ST_NS_YELLOW
        je   ts_to_ew_g
        cmp  al, ST_EW_GREEN
        je   ts_to_ew_y
        ; ST_EW_YELLOW -> 回到 ST_NS_GREEN 循环
ts_to_ns_g:
        mov  byte [state], ST_NS_GREEN
        mov  al, [green_time]
        mov  [remain], al
        ret
ts_to_ns_y:
        mov  byte [state], ST_NS_YELLOW
        mov  byte [remain], 3      ; 黄灯闪烁 3 秒 (3 次)
        ret
ts_to_ew_g:
        mov  byte [state], ST_EW_GREEN
        mov  al, [green_time]
        mov  [remain], al
        ret
ts_to_ew_y:
        mov  byte [state], ST_EW_YELLOW
        mov  byte [remain], 3      ; 黄灯闪烁 3 秒 (3 次)
ts_ret:
        ret

;=============================================================
;  刷新交通灯 (PA) 与倒计时缓冲区 (disp[0..1])
;=============================================================
update_outputs:
        mov  al, [sys_mode]
        cmp  al, 1
        je   uo_emerg
        cmp  al, 2
        je   uo_night

;--- 正常模式: 按 state 和 half_phase 决定灯光 ---
        mov  al, [state]
        cmp  al, ST_INIT_RED
        je   uo_all_red
        cmp  al, ST_NS_GREEN
        je   uo_ns_g
        cmp  al, ST_NS_YELLOW
        je   uo_ns_y
        cmp  al, ST_EW_GREEN
        je   uo_ew_g

; ST_EW_YELLOW: 东西黄灯 0.5s 亮 / 0.5s 灭, 南北保持红灯
        mov  al, LED_EW_YEL_ON
        cmp  byte [half_phase], 0
        je   uo_set_led
        mov  al, LED_EW_YEL_OFF
        jmp  uo_set_led

uo_all_red:
        mov  al, LED_ALL_RED
        jmp  uo_set_led
uo_ns_g:
        mov  al, LED_NS_GREEN
        jmp  uo_set_led
uo_ns_y:
        mov  al, LED_NS_YEL_ON
        cmp  byte [half_phase], 0
        je   uo_set_led
        mov  al, LED_NS_YEL_OFF
        jmp  uo_set_led
uo_ew_g:
        mov  al, LED_EW_GREEN

uo_set_led:
        mov  dx, PPI_PA
        call ppi_out

;--- 倒计时二进制转十位/个位写入 disp[0..1] ---
        xor  ah, ah
        mov  al, [remain]
        mov  bl, 10
        div  bl                    ; AL = 十位, AH = 个位
        mov  [disp+0], al
        mov  [disp+1], ah
        ret

;--- 紧急全红模式 ---
uo_emerg:
        mov  dx, PPI_PA
        mov  al, LED_ALL_RED
        call ppi_out
        mov  byte [disp+0], 0x0A   ; 数码管显示 "--"
        mov  byte [disp+1], 0x0A
        ret

;--- 夜间黄闪模式 ---
uo_night:
        mov  al, LED_NIGHT_ON
        cmp  byte [half_phase], 0
        je   uo_night_out
        mov  al, LED_NIGHT_OFF
uo_night_out:
        mov  dx, PPI_PA
        call ppi_out
        mov  byte [disp+0], 0x0A   ; 数码管显示 "--"
        mov  byte [disp+1], 0x0A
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
;  按键扫描 (PC0..PC2 低有效, 20ms 非阻塞状态机消抖 + 上升沿触发)
;    K1(PC0): 紧急全红开/关
;    K2(PC1): 夜间黄闪开/关
;    K3(PC2): 绿灯时长 30s <-> 10s 切换 (方便仿真演示)
;=============================================================
scan_keys:
        mov  dx, PPI_PC
        call ppi_in
        not  al
        and  al, 0x07              ; 1=按下, 0=松开
        cmp  al, [key_prev]
        je   sk_stable
        mov  [key_prev], al
        ret
sk_stable:
        mov  bl, [key_latched]
        cmp  al, bl
        je   sk_ret
        mov  [key_latched], al
        not  bl
        and  bl, al                ; 仅提取新按下的位 (0->1 上升沿)
        jz   sk_ret

        shr  bl, 1
        jnc  sk_k2
        ; K1: 紧急全红切换
        cmp  byte [sys_mode], 1
        je   sk_to_norm
        mov  byte [sys_mode], 1
        call update_outputs
        ret
sk_k2:
        shr  bl, 1
        jnc  sk_k3
        ; K2: 夜间黄闪切换
        cmp  byte [sys_mode], 2
        je   sk_to_norm
        mov  byte [sys_mode], 2
        call update_outputs
        ret
sk_k3:
        ; K3: 切换绿灯时长 30s <-> 10s
        cmp  byte [green_time], 30
        je   sk_fast
        mov  byte [green_time], 30
        jmp  sk_k3_apply
sk_fast:
        mov  byte [green_time], 10
sk_k3_apply:
        ; 若当前正处于绿灯阶段且剩余时间超过新上限, 立即截断以便演示
        mov  al, [green_time]
        cmp  byte [remain], al
        jbe  sk_ret
        mov  [remain], al
        call update_outputs
        ret

sk_to_norm:
        mov  byte [sys_mode], 0
        call update_outputs
sk_ret:
        ret

;=============================================================
;  中断服务程序 INT 20H: 100Hz 节拍 + 2 位倒计时数码管扫描
;=============================================================
isr:
        push ax
        push bx
        push dx

        mov  dx, PIC_A0
        mov  al, 0x20              ; 向 8259 发普通 EOI
        out  dx, al

;--- 每次中断切换显示 1 位数码管 (直接写 PC 口, 避开 Proteus 8255 BSR Bug) ---
        mov  dx, PPI_PC
        xor  al, al                ; 先灭十位和个位 (PC4=0, PC5=0)
        call ppi_out

        xor  byte [scan_dig], 1    ; 0 <-> 1 交替
        mov  bl, [scan_dig]
        xor  bh, bh
        mov  al, [disp+bx]         ; 取待显数字
        mov  bl, al
        xor  bh, bh
        mov  al, [seg_tab+bx]      ; 查共阴段码
        mov  dx, PPI_PB
        call ppi_out               ; 送段码到 PB

        mov  dx, PPI_PC
        cmp  byte [scan_dig], 0
        jne  isr_dig1
        mov  al, 0x10              ; 点亮十位 (PC4=1)
        call ppi_out
        jmp  isr_key
isr_dig1:
        mov  al, 0x20              ; 点亮个位 (PC5=1)
        call ppi_out

;--- 每 2 次中断 (20ms) 触发一次按键扫描 ---
isr_key:
        inc  byte [key_cnt]
        cmp  byte [key_cnt], 2
        jb   isr_tick
        mov  byte [key_cnt], 0
        mov  byte [flag_key], 1

;--- 100Hz 软件计数: 50 次 = 0.5s, 100 次 = 1.0s ---
isr_tick:
        inc  byte [tick]
        cmp  byte [tick], 50
        jne  isr_chk100
        mov  byte [half_phase], 1
        mov  byte [flag_half], 1
        jmp  isr_done
isr_chk100:
        cmp  byte [tick], 100
        jb   isr_done
        mov  byte [tick], 0
        mov  byte [half_phase], 0
        mov  byte [flag_half], 1
        mov  byte [flag_sec], 1

isr_done:
        pop  dx
        pop  bx
        pop  ax
        iret

;=============================================================
;  延时子程序 (8086 @1MHz)
;=============================================================
dly10:                             ; 约 13.6 ms 消抖
        push cx
        mov  cx, 800
d10_1:  loop d10_1
        pop  cx
        ret

;=============================================================
;  数据区
;=============================================================
seg_tab:
        db 0x3F, 0x06, 0x5B, 0x4F, 0x66, 0x6D, 0x7D, 0x07
        db 0x7F, 0x6F, 0x40, 0x00  ; 共阴 0-9, 0x0A='-', 0x0B=灭

state      db 0
remain     db 3
green_time db 30
sys_mode   db 0
tick       db 0
half_phase db 0
flag_half   db 0
flag_sec    db 0
flag_key    db 0
key_cnt     db 0
key_prev    db 0
key_latched db 0
scan_dig    db 0
disp       db 0, 3

        align 16, db 0xFF
