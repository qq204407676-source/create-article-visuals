# 内置风格参考图库

## 使用规则

- 原图位于 `assets/style-references/`，统一命名为 `style-001.jpg`、`style-002.jpg` 等稳定编号。
- `assets/style-gallery-01.jpg` 等文件是用于首轮对话展示的编号缩略图库，不是生成参考原图。
- 所有内置图片只作为风格参考：重点参考质感与制作媒介、视觉形式、整体风格、字体气质和排版语言，只轻度参考构图与颜色关系；它们都不是个人IP素材。具体权重和防漂移规则见 [style-fidelity.md](style-fidelity.md)。
- 用户没有在当前任务中上传个人IP图时，画面中不得加入或臆造个人IP。
- 不维护“已测试/待测试”状态，也不在 Skill 中保存每张参考图的固定提示词。选择某张图后，应当结合本次文章、平台和素材现场分析并生成提示词。
- 参考图可能含有人物、角色、商标、署名、文案或独特内容，不得把其中角色当作用户IP，也不得复刻具体画面、完整构图或独特版式。

## 用户选择方式

以下回复均可识别为同一选择：`STYLE-007`、`007`、`第7张`。选中后读取对应的 `assets/style-references/style-007.jpg`。

用户也可以上传自己的参考图，或回复“按文章推荐”。用户自己的参考图优先于内置编号；同时提供多张时，先确认各图分别负责哪些风格特征，避免无目的混合。

## 对话内展示

按文件名顺序找到当前 Skill 中全部 `assets/style-gallery-*.jpg`，将每一页转换为绝对本地路径，并使用以下形式直接嵌入回复：

```markdown
![内置风格参考图库01](/当前Skill绝对路径/assets/style-gallery-01.jpg)
```

不要把示例中的占位路径原样输出；必须替换成当前已加载 Skill 的真实绝对路径。不要用普通文件链接代替图片嵌入。所有图库页显示完后再询问用户选择，避免用户不知道有哪些编号。

使用当前已加载 Skill 的真实根目录构造绝对路径。以下仅示意路径形式；输出时必须把 `/ABSOLUTE/SKILL/PATH` 替换为运行环境中的实际路径，不要改写成普通文件链接：

```markdown
![内置风格参考图库01](/ABSOLUTE/SKILL/PATH/assets/style-gallery-01.jpg)

![内置风格参考图库02](/ABSOLUTE/SKILL/PATH/assets/style-gallery-02.jpg)

![内置风格参考图库03](/ABSOLUTE/SKILL/PATH/assets/style-gallery-03.jpg)

![内置风格参考图库04](/ABSOLUTE/SKILL/PATH/assets/style-gallery-04.jpg)
```

## 增量添加

1. 把新的 JPG 文件放入 `assets/style-references/`；不需要先手动改名，也不要转成 PNG。
2. 运行：

```bash
python3 scripts/build_style_gallery.py --rename-new
```

3. 脚本只重命名新增原图，不重编码原图；已有稳定编号不会改变。脚本同时更新 JPG 缩略图库。
4. 运行图片校验和 Skill 验证，再同步安装目录。新增参考图不需要修改主 `SKILL.md`，也不需要为每张图写提示词映射。
5. 添加前自行确认素材来源与使用权限；Skill 不会替代版权判断。
