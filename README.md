# Deck Studio

**一份源码，同时产出「全屏交互式 PPT 放映页（含提词器）」与「SEO 友好的静态图文阅读页」。**

零前端框架、零后端依赖，构建产物 `dist/` 为纯静态文件，可直接部署到 Vercel、Cloudflare Pages 或 GitHub Pages。

## 目录结构

```text
deck-studio/
├── site.config.json        # 全站品牌、作者、导航、SEO 配置
├── engine/                 # 共享 1920×1080 PPT 放映引擎 (deck.css / deck.js)
├── templates/              # 图文阅读页与课件索引页 HTML 模板
├── scripts/
│   ├── build.py            # 自动化构建管线（Playwright 截图 + 文本/讲稿提取 + 静态页编译）
│   └── new_deck.py         # 新建课件脚手架
├── decks/                  # 课件源码目录（唯一数据源）
│   └── craft-of-thinking/  # 示例课件（10 页完整演示）
│       ├── deck.json       # 元数据与章节配置
│       └── slides.html     # 幻灯片 + 讲稿 (<aside class="say">)
└── dist/                   # 构建生成的纯静态站点
```

## 快速开始

### 1. 构建全站（自动截图 + 生成阅读页与索引页）

```bash
npm run build
# 或只重建某一份课件：
python3 scripts/build.py --deck craft-of-thinking
# 仅修改模板样式、复用已有截图：
python3 scripts/build.py --skip-shots
```

### 2. 本地预览

```bash
npm run dev
# 访问 http://localhost:4173/decks/
```

### 3. 新建一份课件

```bash
npm run new -- my-talk "我的演讲标题"
```

编辑 `decks/my-talk/slides.html` 和 `decks/my-talk/deck.json` 后，重新执行 `npm run build` 即可。

## 放映页快捷键

| 按键 | 功能 |
| :--- | :--- |
| `→` / `空格` / 点击画布 | 推进下一步动画或下一页 |
| `←` / `Backspace` | 返回上一步（瞬间到位，不重播动画） |
| `N` | 打开/收起右侧提词器（带计时器，点击讲稿可直达对应步骤） |
| `O` | 打开全页总览网格 |
| `F` | 切换全屏 |
| `G` | 显示/隐藏右下角摄像头安全区（`x > 1560, y > 720`） |

## 课件编写约定

* 每页是一个 `<section class="slide" data-title="..." data-chapter="..." data-steps="N">`。
* 主题类：默认暖纸底，`.theme-deep` 深青墨底，`.theme-ink` 纯墨底。
* 分步动画：元素添加 `data-in="k"`（第 k 步出现）、`data-dim="k"`（第 k 步变暗）、`data-out="k"`（第 k 步退场）。
* 手绘强调：行内元素添加 `data-draw="circle"` 或 `data-draw="underline"`。
* 讲稿：写在 `<aside class="say"><p>...</p></aside>` 中，会自动同步到提词器和图文阅读页。
