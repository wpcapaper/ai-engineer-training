"""
将维基百科HTML文件转换为Markdown格式
"""
import os
import re
from pathlib import Path
from bs4 import BeautifulSoup
import html2text


def extract_title(soup):
    """从HTML中提取标题"""
    # 尝试从firstHeading获取
    title_elem = soup.find('h1', id='firstHeading')
    if title_elem:
        return title_elem.get_text().strip()

    # 备选：从<title>标签获取
    title_tag = soup.find('title')
    if title_tag:
        title = title_tag.get_text().strip()
        # 移除" - 维基百科"后缀
        return title.replace(' - 维基百科，自由的百科全书', '').replace(' - 维基百科', '')

    return "未知标题"


def remove_references_sections(markdown_content):
    """从Markdown中移除参考文献等对RAG无帮助的section"""
    # 定义需要移除的section标题
    sections_to_remove = ['参考资料', '参考文献', '参考来源', '注释', '备注', '延伸阅读', '相关条目', '外部链接']

    for section_name in sections_to_remove:
        # 匹配从 "## 标题" 到文件结尾或下一个 ## 标题之间的所有内容
        # 使用正则表达式，不区分大小写
        pattern = rf'\n##\s*{re.escape(section_name)}.*?(?=\n##\s|\Z)'
        markdown_content = re.sub(pattern, '', markdown_content, flags=re.DOTALL | re.MULTILINE | re.IGNORECASE)

    # 移除末尾的检索信息
    markdown_content = re.sub(r'检索自.*', '', markdown_content, flags=re.DOTALL)

    # 清理末尾多余的空行
    markdown_content = markdown_content.rstrip() + '\n'

    return markdown_content


def clean_html(html_content):
    """清理HTML，提取主要内容并移除不需要的元素"""
    soup = BeautifulSoup(html_content, 'lxml')

    # 移除所有超链接，保留文本内容（对RAG友好）
    for a in soup.find_all('a'):
        a.replace_with(a.get_text())

    # 移除不需要的元素
    elements_to_remove = [
        'script', 'style',  # 脚本和样式
        '.mw-editsection',  # 编辑链接
        '.reference',  # 引用标记
        '.mw-empty-elt',  # 空元素
        '.navbox',  # 导航框
        '.sistersitebox',  # 姐妹项目
        '.mbox-small',  # 小型消息框
        '.ambox',  # 消息框
        '.infobox',  # 信息框（可选，如果需要保留信息框可以注释掉这行）
        '.toc',  # 目录（可选）
        '.thumb',  # 缩略图（可选，如果需要保留图片可以注释掉）
        '#coordinates',  # 坐标
        '.mw-indicators',  # 指示器
        '.vector-page-toolbar',  # 工具栏
        '.vector-page-titlebar',  # 标题栏
        '.vector-user-links',  # 用户链接
        '.vector-sidebar',  # 侧边栏
        '.mw-footer',  # 页脚
        'footer',  # 页脚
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


def convert_html_to_markdown(html_file_path, output_file_path=None):
    """
    将维基百科HTML文件转换为Markdown

    Args:
        html_file_path: HTML文件路径
        output_file_path: 输出Markdown文件路径（可选，默认在同名目录下）
    """
    print(f"正在处理: {html_file_path}")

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
    h.ignore_links = True  # 忽略链接，生成纯文本（对RAG友好）
    h.ignore_images = True  # 忽略图片
    h.ignore_emphasis = False
    h.body_width = 0  # 不自动换行
    h.unicode_snob = True  # 更好的支持中文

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


def batch_convert_directory(resource_dir='resource'):
    """
    批量转换目录中的所有HTML文件

    Args:
        resource_dir: 资源目录路径
    """
    resource_path = Path(resource_dir)

    if not resource_path.exists():
        print(f"❌ 错误: 目录不存在: {resource_dir}")
        return

    # 查找所有HTML文件
    html_files = list(resource_path.glob('*.html'))

    if not html_files:
        print(f"❌ 错误: 在 {resource_dir} 中没有找到HTML文件")
        return

    print(f"找到 {len(html_files)} 个HTML文件\n")

    # 转换每个HTML文件
    success_count = 0
    for html_file in html_files:
        if convert_html_to_markdown(html_file):
            success_count += 1
        print()

    print(f"\n转换完成: {success_count}/{len(html_files)} 个文件成功")


if __name__ == "__main__":
    # 批量转换resource目录下的所有HTML文件
    batch_convert_directory('chunking_research/resource')
