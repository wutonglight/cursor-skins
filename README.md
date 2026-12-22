# Chibi Mint & Crimson — Windows 动态鼠标皮肤套装 (`48×48`)

一套基于九宫格 Q 版角色定制的 **Windows 10 / 11 全套 17 枚动态光标皮肤（`.ani`）**，采用 **薄荷绿 × 绯红蝴蝶结** 主题配色：左上角配有高对比度定制指针/符号确保精准点击，右下角搭配对应情绪的 Q 版动态小人（含深浅双模式清晰轮廓，黑底代码编辑器与白底网页均可清晰辨识）。

![全套深浅双模式预览](assets/previews/_verify_all_cursors.png)

## 快速安装（Windows 10 / 11）

### 方式一：一键安装（推荐，免管理员权限，立即生效）
1. 下载 [`dist/ChibiMintCrimson_48px.zip`](dist/ChibiMintCrimson_48px.zip) 并解压（或直接克隆本仓库后进入 `dist/ChibiMintCrimson_48px/`）。
2. 双击运行 **`一键安装.bat`**。
   - 脚本会自动将光标复制到 `%LOCALAPPDATA%\Cursors\ChibiMintCrimson_48px\`，写入用户方案并立即刷新生效，即使之后删除解压包也不会失效。
3. 如需恢复系统默认指针，双击 **`恢复默认指针.bat`** 即可。

### 方式二：经典右键 INF 安装
1. 进入 `dist/ChibiMintCrimson_48px/`。
2. 右键 **`Install.inf`** → 选择 **安装**（Windows 11 请先点「显示更多选项」→「安装」）。
3. 打开 **设置 → 蓝牙和其他设备 → 鼠标 → 其他鼠标设置 → 指针**，在方案下拉框中选择 **`Chibi Mint Crimson (48px)`** 并点击确定。

## 全套 17 枚动态光标一览

| 预览 | 文件名 | Windows 角色 | 动效设计 | 热点 |
| :---: | :--- | :--- | :--- | :---: |
| ![Normal](assets/previews/01_Normal.gif) | `01_Normal.ani` | 正常选择 | 精致宝石箭头 + 闭眼抱臂得意 + 星光闪烁 | `(2, 2)` |
| ![Help](assets/previews/02_Help.gif) | `02_Help.ani` | 帮助选择 | 指针 + 托腮疑惑 + 浮动问号 `?` | `(2, 2)` |
| ![Working](assets/previews/03_Working.gif) | `03_Working.ani` | 后台运行 | 指针 + 歪头戳脸 + 薄荷绯红旋转珠环 | `(2, 2)` |
| ![Busy](assets/previews/04_Busy.gif) | `04_Busy.ani` | 忙碌 / 加载中 | 啃面包 Q 弹咀嚼动画 + 双色加载光环 | `(24, 24)` |
| ![Precision](assets/previews/05_Precision.gif) | `05_Precision.ani` | 精准选择 | 呼吸准星 + 举小红旗挥舞 | `(11, 11)` |
| ![Text](assets/previews/06_Text.gif) | `06_Text.ani` | 文本选择 | 定制光标线 + 拿小本本记笔记 | `(8, 20)` |
| ![Handwriting](assets/previews/07_Handwriting.gif) | `07_Handwriting.ani` | 手写 | 绯红金环钢笔尖 + 记笔记动画 | `(2, 2)` |
| ![Unavailable](assets/previews/08_Unavailable.gif) | `08_Unavailable.ani` | 不可用 / 禁止 | 禁止标 `⊘` + 惊慌发抖 + 滴落汗珠 | `(10, 10)` |
| ![ResizeNS](assets/previews/09_ResizeNS.gif) | `09_ResizeNS.ani` | 垂直调整大小 | 薄荷绿 + 红宝石双箭头呼吸动效 | `(24, 24)` |
| ![ResizeEW](assets/previews/10_ResizeEW.gif) | `10_ResizeEW.ani` | 水平调整大小 | 薄荷绿 + 红宝石双箭头呼吸动效 | `(24, 24)` |
| ![ResizeNWSE](assets/previews/11_ResizeNWSE.gif) | `11_ResizeNWSE.ani` | 沿对角线调整 1 | 薄荷绿 + 红宝石双箭头呼吸动效 | `(24, 24)` |
| ![ResizeNESW](assets/previews/12_ResizeNESW.gif) | `12_ResizeNESW.ani` | 沿对角线调整 2 | 薄荷绿 + 红宝石双箭头呼吸动效 | `(24, 24)` |
| ![Move](assets/previews/13_Move.gif) | `13_Move.ani` | 移动 | 四向脉冲箭头 + 元气握拳弹跳 | `(24, 24)` |
| ![Alternate](assets/previews/14_Alternate.gif) | `14_Alternate.ani` | 候选 / 向上选择 | 向上箭头 + 举小红旗 | `(10, 2)` |
| ![Link](assets/previews/15_Link.gif) | `15_Link.ani` | 链接选择 | 绯红主箭头 + 开心招手 + 漂浮小爱心 | `(2, 2)` |
| ![Location](assets/previews/16_Location.gif) | `16_Location.ani` | 位置选择 (Win11) | 绯红定位针 + 举小红旗 | `(10, 18)` |
| ![Person](assets/previews/17_Person.gif) | `17_Person.ani` | 人物选择 (Win11) | 薄荷箭头 + 人物徽章 + 开心招手 | `(2, 2)` |

## 重新构建 / 自定义参数

所有源码和生成脚本均包含在仓库中，只需 Python 3 + Pillow 即可重新生成（可自由修改尺寸、帧率、角色映射或动画幅度）：

```bash
python3 scripts/extract_sprites.py
python3 scripts/build_cursors.py
```

## 目录结构

```text
cursor-skins/
├── assets/
│   ├── source/sheet.jpg              # 原始九宫格素材
│   ├── sprites/                      # 抠图后的透明角色图
│   └── previews/                     # 动态 GIF、精灵帧带与校验图
├── dist/
│   ├── ChibiMintCrimson_48px/        # 17 枚 .ani + Install.inf + 一键安装/恢复脚本
│   └── ChibiMintCrimson_48px.zip     # 打包好的即下即用压缩包
└── scripts/
    ├── extract_sprites.py            # 透明抠图与组件分离脚本
    └── build_cursors.py              # 4x 超采样渲染与 .ani 二进制打包校验脚本
```
