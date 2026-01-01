# 数据预处理：维基百科HTML转Markdown

## 背景

本项目的目标是学习RAG（检索增强生成），需要从维基百科获取中文语料。最初尝试使用Python的`wikipedia`库通过API获取内容，但遇到了严重的限流问题。

## 遇到的问题

### 1. Wikipedia API限流

最初尝试使用`wikipedia`库直接获取维基百科内容：

```python
import wikipedia
wikipedia.set_lang("zh")
page = wikipedia.page("量子计算")
```

**遇到的错误：**
- `403 Forbidden` - 维基百科API要求设置User-Agent
- `429 Too Many Requests` - 请求过于频繁，触发速率限制

**根本原因：**
- 维基百科从2024年开始强制要求设置User-Agent
- 即使设置了User-Agent，仍然存在严格的速率限制
- API限流对于学习RAG场景不可接受

### 2. 解决方案：直接下载HTML

由于API限流问题不可接受，采用替代方案：
1. 手动从浏览器下载维基百科页面的完整HTML
2. 使用BeautifulSoup解析HTML
3. 使用html2text转换为Markdown

## 实现过程

### 第一步：更新依赖

修改`pyproject.toml`，移除`wikipedia`库，添加HTML处理相关依赖：

```toml
dependencies = [
    "python-dotenv",
    "llama-index",
    "llama-index-core",
    "llama-index-llms-openai-like",
    "llama-index-llms-dashscope",
    "llama-index-embeddings-dashscope",
    "beautifulsoup4>=4.12.0",  # HTML解析
    "html2text>=2025.4.15",      # HTML转Markdown
    "lxml>=5.1.0",               # BeautifulSoup的解析器
]
```

安装依赖：
```bash
uv sync
```

### 第二步：实现HTML转Markdown脚本

创建`convert_html_to_md.py`脚本，核心功能包括：

#### 1. 提取标题

```python
def extract_title(soup):
    """从HTML中提取标题"""
    title_elem = soup.find('h1', id='firstHeading')
    if title_elem:
        return title_elem.get_text().strip()

    title_tag = soup.find('title')
    if title_tag:
        title = title_tag.get_text().strip()
        return title.replace(' - 维基百科，自由的百科全书', '')

    return "未知标题"
```

#### 2. 清理HTML

```python
def clean_html(html_content):
    """清理HTML，提取主要内容并移除不需要的元素"""
    soup = BeautifulSoup(html_content, 'lxml')

    # 移除所有超链接，保留文本内容（对RAG友好）
    for a in soup.find_all('a'):
        a.replace_with(a.get_text())

    # 移除不需要的元素
    elements_to_remove = [
        'script', 'style',           # 脚本和样式
        '.mw-editsection',            # 编辑链接
        '.reference',                 # 引用标记
        '.mw-empty-elt',              # 空元素
        '.navbox',                    # 导航框
        '.sistersitebox',             # 姐妹项目
        '.mbox-small',                # 小型消息框
        '.ambox',                     # 消息框
        '.infobox',                   # 信息框
        '.toc',                       # 目录
        '.thumb',                     # 缩略图
        '#coordinates',               # 坐标
        '.mw-indicators',             # 指示器
        '.vector-page-toolbar',       # 工具栏
        '.vector-page-titlebar',      # 标题栏
        '.vector-user-links',         # 用户链接
        '.vector-sidebar',            # 侧边栏
        '.mw-footer', 'footer',       # 页脚
    ]

    for selector in elements_to_remove:
        if selector.startswith('.'):
            for elem in soup.select(selector):
                elem.decompose()
        elif selector.startswith('#'):
            for elem in soup.select(selector):
                elem.decompose()
        else:
            for elem in soup.find_all(selector):
                elem.decompose()

    return soup
```

#### 3. 移除参考文献等无关内容

```python
import re

def remove_references_sections(markdown_content):
    """从Markdown中移除参考文献等对RAG无帮助的section"""
    sections_to_remove = [
        '参考资料', '参考文献', '参考来源',
        '注释', '备注',
        '延伸阅读', '相关条目', '外部链接'
    ]

    for section_name in sections_to_remove:
        # 使用正则表达式匹配并删除整个section
        pattern = rf'\n##\s*{re.escape(section_name)}.*?(?=\n##\s|\Z)'
        markdown_content = re.sub(
            pattern, '',
            markdown_content,
            flags=re.DOTALL | re.MULTILINE | re.IGNORECASE
        )

    # 移除末尾的检索信息
    markdown_content = re.sub(r'检索自.*', '', markdown_content, flags=re.DOTALL)

    # 清理末尾多余的空行
    markdown_content = markdown_content.rstrip() + '\n'

    return markdown_content
```

#### 4. 完整转换流程

```python
def convert_html_to_markdown(html_file_path, output_file_path=None):
    """将维基百科HTML文件转换为Markdown"""
    # 读取HTML文件
    with open(html_file_path, 'r', encoding='utf-8') as f:
        html_content = f.read()

    # 清理HTML
    soup = clean_html(html_content)
    title = extract_title(soup)

    # 查找主要内容区域
    content_div = soup.find('div', id='mw-content-text')
    if not content_div:
        print(f"❌ 错误: 无法找到主要内容区域")
        return False

    # 配置html2text
    h = html2text.HTML2Text()
    h.ignore_links = True   # 忽略链接，生成纯文本（对RAG友好）
    h.ignore_images = True  # 忽略图片
    h.ignore_emphasis = False
    h.body_width = 0        # 不自动换行
    h.unicode_snob = True   # 更好的支持中文

    # 转换为Markdown
    markdown_content = h.handle(str(content_div))

    # 移除参考文献等对RAG无帮助的section
    markdown_content = remove_references_sections(markdown_content)

    # 确定输出路径
    if output_file_path is None:
        html_path = Path(html_file_path)
        output_file_path = html_path.parent / f"{html_path.stem}.md"

    # 写入文件
    with open(output_file_path, 'w', encoding='utf-8') as f:
        f.write(f"# {title}\n\n")
        f.write(markdown_content)

    print(f"✅ 成功转换: {output_file_path} ({len(markdown_content)} 字符)")
    return True
```

## 优化迭代

### 迭代1：初步转换（保留链接）

**问题：**
- 包含大量维基百科内部链接
- 包含图片链接
- 这些链接对RAG检索没有帮助，反而增加噪声

### 迭代2：移除超链接和图片

**改进：**
1. 在BeautifulSoup阶段移除所有`<a>`标签，保留文本内容
2. 设置`html2text`参数：
   - `ignore_links = True`
   - `ignore_images = True`

**效果：**
- 文件大小减少约60%
- 内容更纯净，减少RAG检索噪声

### 迭代3：移除参考文献部分

**观察：**
Markdown文件末尾包含大量对RAG无价值的内容：
- 参考资料/参考文献（大量引用标记）
- 延伸阅读（书籍推荐）
- 相关条目（主题链接）
- 备注/注释（引用标记）

**改进：**
使用正则表达式移除这些section：
```python
sections_to_remove = [
    '参考资料', '参考文献', '参考来源',
    '注释', '备注',
    '延伸阅读', '相关条目', '外部链接'
]
```

**效果：**
- `anshi_rebellion.md`: 10,357 → 6,058 字符 (-41%)
- `climate_changes.md`: 151,756 → 24,178 字符 (-84%)
- `taiping_rebellion.md`: 42,589 → 31,241 字符 (-27%)

## 最终结果

### 处理的文件

成功转换了3个维基百科页面：

| 文件 | 大小 | 主要内容 |
|------|------|----------|
| anshi_rebellion.md | 6,058 字符 | 背景、经过、影响、人物等 |
| climate_changes.md | 24,178 字符 | 完整的气候变化相关内容 |
| taiping_rebellion.md | 31,241 字符 | 历史、政治、军事、文化等 |

### Markdown文件特点

✅ **保留的内容：**
- 标题层级结构（#, ##, ###）
- 正文内容
- 文本强调（**粗体**）
- 列表和表格

❌ **移除的内容：**
- 所有超链接（内部和外部）
- 图片链接
- 参考资料/参考文献
- 延伸阅读
- 相关条目
- 外部链接
- 备注/注释
- 检索信息

## 使用方法

### 1. 下载维基百科HTML

在浏览器中打开需要的维基百科页面，然后：
- 右键 → "保存网页为..." → 选择"网页，仅HTML"
- 保存到`chunking_research/resource/`目录

### 2. 批量转换

```bash
# 转换resource目录下所有HTML文件
uv run python chunking_research/convert_html_to_md.py
```

### 3. 单个转换

```python
from chunking_research.convert_html_to_md import convert_html_to_markdown

convert_html_to_markdown(
    'chunking_research/resource/taiping_rebellion.html',
    'chunking_research/resource/taiping_rebellion.md'
)
```

## 关键技术点

### 1. 为什么不用API？

- 维基百科API有严格的速率限制
- 学习和测试场景需要频繁请求
- 直接下载HTML更可控、更稳定

### 2. 为什么要移除链接？

- RAG检索时匹配到链接内容通常不是用户想要的
- 链接文本会干扰语义理解
- 减少embedding和检索的计算量

### 3. 为什么要移除参考文献？

- 参考文献包含大量引用标记（1. ^, 2. ^等）
- 包含古文引用和书目信息，对现代RAG无帮助
- 减少噪声，提高检索质量

### 4. BeautifulSoup vs lxml

- 使用BeautifulSoup + lxml解析器
- BeautifulSoup提供友好的API
- lxml提供高性能的解析能力

### 5. html2text配置要点

```python
h = html2text.HTML2Text()
h.ignore_links = True    # 忽略链接
h.ignore_images = True   # 忽略图片
h.body_width = 0         # 不自动换行，保持段落完整性
h.unicode_snob = True    # 更好支持中文
```

## 经验总结

### 1. 数据预处理的重要性

对于RAG系统，数据预处理至关重要：
- 移除无关内容可以显著提高检索质量
- 减少噪声可以提升用户体验
- 纯净的数据结构更利于chunking

### 2. 迭代优化

不要期望一次完美：
- 先实现基本功能
- 观察结果，发现问题
- 逐步优化改进

### 3. 针对RAG的优化

RAG特有的考虑：
- 保留语义完整性
- 移除会干扰检索的元素
- 保持结构化信息（标题、列表等）

## 下一步

数据预处理完成后，可以进行：
1. **Chunking策略研究** - 如何将长文本切分成合适的chunks
2. **Embedding实验** - 测试不同的embedding模型
3. **检索策略** - 研究不同的检索方法（语义检索、关键词检索等）
4. **RAG系统构建** - 整合llama-index构建完整的RAG系统

## 参考资料

- [BeautifulSoup文档](https://www.crummy.com/software/BeautifulSoup/bs4/doc/)
- [html2text文档](https://github.com/Alir3z4/html2text/)
- [维基百科API文档](https://www.mediawiki.org/wiki/API:Etiquette)
