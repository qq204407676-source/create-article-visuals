# Create Article Visuals

一个面向 Codex 的多平台文章视觉 Skill，用于策划、生成、检查和导出文章头图、正文配图、信息图与知识卡片。

它支持微信公众号、人人都是产品经理、优设、少数派、知乎、CSDN、掘金等平台，并提供 41 张可选风格参考图、4 页编号缩略图库、平台导出预设和确定性图片检查脚本。

## 主要能力

- 根据文章内容生成无标题与含标题两版头图。
- 按多文字信息型、图文并茂型、纯无文字氛围型或混合形式制作正文配图。
- 分开处理风格参考图与用户个人 IP 素材，避免把参考图角色误当成个人 IP。
- 按平台规格裁切、缩放、压缩和命名图片，不拉伸源图。
- 检查像素、比例、格式、透明通道和文件大小，并保留人工视觉验收清单。

## 安装

```bash
git clone https://github.com/qq204407676-source/create-article-visuals.git
mkdir -p ~/.agents/skills
cp -R create-article-visuals/create-article-visuals ~/.agents/skills/
```

重新打开 Codex 后，通过 `$create-article-visuals` 调用。

如需使用导出与检查脚本，请准备 Python 3 和 Pillow：

```bash
python3 -m pip install Pillow
```

## 目录

```text
create-article-visuals/
├── SKILL.md
├── agents/openai.yaml
├── assets/
├── references/
└── scripts/
```

## 脚本示例

```bash
python3 create-article-visuals/scripts/build_style_gallery.py
python3 create-article-visuals/scripts/export_platform_images.py --help
python3 create-article-visuals/scripts/validate_images.py --help
```

平台规格会随产品更新而变化。发布前请结合当前平台界面与官方文档复核；仓库内的来源、规则等级和核验日期记录在 `create-article-visuals/references/platform-specs.md` 与 `platform-presets.json` 中。

## License

MIT License。仓库中的风格参考图片已由项目所有者确认允许公开发布。
