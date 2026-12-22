# Custom Windows HD Animated Cursor Skins (`128×128` 半身特写高清合集)

本仓库收录了两套独立定制的 **Windows 10 / 11 高清 `128×128` 半身特写动态鼠标皮肤（每套 17 枚 `.ani`）**，支持高分屏无损显示，且在系统缩小到 `48px` / `32px` 时依然眼神清晰、动作生动。两套皮肤可同时安装，在 Windows 鼠标指针方案里随时一键切换！

## 套装下载一览

| 套装名称 | 主题风格 | 定制指针元素 | 成品下载 |
| :--- | :--- | :--- | :--- |
| **套装 1：薄荷绯红** (`ChibiMintCrimson_128px_HD`) | 薄荷绿双麻花辫 × 绯红蝴蝶结 | 珍珠薄荷箭头 + 绯红菱形宝石 + 双色加载光环 | [`ChibiMintCrimson_128px_HD.zip`](dist/ChibiMintCrimson_128px_HD.zip) |
| **套装 2：蓝金礼帽** (`ChibiAzureGold_128px_HD`) | 金发白蓝礼帽 × 圣洁蓝金 | 珍珠天蓝箭头 + 金色四角星芒 + 蓝金加载光环 | [`ChibiAzureGold_128px_HD.zip`](dist/ChibiAzureGold_128px_HD.zip) |

---

## 快速安装（Windows 10 / 11）

1. 下载想要使用的 `.zip` 压缩包并解压。
2. 双击文件夹里的 **`一键安装.bat`**（无需管理员权限，自动复制到 `%LOCALAPPDATA%\Cursors\` 并立即生效）。
   - 如果两套都运行过 `一键安装.bat`，以后可以直接在 **控制面板 → 鼠标 → 指针 → 方案** 下拉框中随时切换，或在 **设置 → 辅助功能 → 鼠标指针大小** 自由调节尺寸。
   - 也附带了经典右键 **`Install.inf`** 和 **`恢复默认指针.bat`**。

---

## 套装 2：蓝金礼帽（Chibi Azure & Gold HD）

![蓝金礼帽深浅双模式预览](assets/pack2_azure_gold/previews/_verify_all_cursors.png)

| 正常 | 帮助 | 后台 | 忙碌(干饭) | 链接(招手) | 文本 | 不可用 | 移动 |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| <img src="assets/pack2_azure_gold/previews/01_Normal.gif" width="68" /> | <img src="assets/pack2_azure_gold/previews/02_Help.gif" width="68" /> | <img src="assets/pack2_azure_gold/previews/03_Working.gif" width="68" /> | <img src="assets/pack2_azure_gold/previews/04_Busy.gif" width="68" /> | <img src="assets/pack2_azure_gold/previews/15_Link.gif" width="68" /> | <img src="assets/pack2_azure_gold/previews/06_Text.gif" width="68" /> | <img src="assets/pack2_azure_gold/previews/08_Unavailable.gif" width="68" /> | <img src="assets/pack2_azure_gold/previews/13_Move.gif" width="68" /> |

---

## 套装 1：薄荷绯红（Chibi Mint & Crimson HD）

![薄荷绯红深浅双模式预览](assets/previews/_verify_all_cursors.png)

| 正常 | 帮助 | 后台 | 忙碌(干饭) | 链接(招手) | 文本 | 不可用 | 移动 |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| <img src="assets/previews/01_Normal.gif" width="68" /> | <img src="assets/previews/02_Help.gif" width="68" /> | <img src="assets/previews/03_Working.gif" width="68" /> | <img src="assets/previews/04_Busy.gif" width="68" /> | <img src="assets/previews/15_Link.gif" width="68" /> | <img src="assets/previews/06_Text.gif" width="68" /> | <img src="assets/previews/08_Unavailable.gif" width="68" /> | <img src="assets/previews/13_Move.gif" width="68" /> |

---

## 重新构建脚本

```bash
# 套装 1：薄荷绯红
python3 scripts/extract_sprites.py
python3 scripts/build_cursors.py

# 套装 2：蓝金礼帽
python3 scripts/extract_pack2.py
python3 scripts/build_pack2_azure_gold.py
```
