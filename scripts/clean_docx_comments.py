"""从新生成的 DOCX 中间稿移除 Word 审阅批注，输出独立文件。"""
from __future__ import annotations

import argparse
import posixpath
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import unquote
from xml.dom import minidom
from zipfile import ZipFile

WML = {
    'http://schemas.openxmlformats.org/wordprocessingml/2006/main',
    'http://purl.oclc.org/ooxml/wordprocessingml/main',
}
MARKERS = {'commentRangeStart', 'commentRangeEnd', 'commentReference', 'annotationRef'}


def comment_part(name: str) -> bool:
    path = Path(name)
    return name.startswith('word/') and (
        path.name.casefold().startswith('comments') or path.name.casefold() == 'people.xml'
    )


def clean(source: Path, output: Path) -> None:
    if source.resolve() == output.resolve():
        raise ValueError('中间稿与清理后的输出必须是不同文件')
    with NamedTemporaryFile(dir=output.parent, suffix='.docx', delete=False) as handle:
        temporary = Path(handle.name)
    try:
        with ZipFile(source) as original, ZipFile(temporary, 'w') as result:
            removed = {name for name in original.namelist() if comment_part(name)}
            for entry in original.infolist():
                name = entry.filename
                if name in removed:
                    continue
                data = original.read(entry)
                if name == '[Content_Types].xml' or name.endswith('.rels') or (name.startswith('word/') and name.endswith('.xml')):
                    with minidom.parseString(data) as tree:
                        discard = []
                        for node in tree.getElementsByTagName('*'):
                            if node.namespaceURI in WML and node.localName in MARKERS:
                                discard.append(node)
                            elif name == '[Content_Types].xml' and node.localName == 'Override':
                                if unquote(node.getAttribute('PartName')).lstrip('/') in removed:
                                    discard.append(node)
                            elif name.endswith('.rels') and node.localName == 'Relationship':
                                rel_type = node.getAttribute('Type').rsplit('/', 1)[-1].casefold()
                                target = unquote(node.getAttribute('Target'))
                                base = posixpath.dirname(posixpath.dirname(name))
                                resolved = posixpath.normpath(posixpath.join(base, target)).lstrip('/')
                                if rel_type.startswith('comments') or rel_type == 'people' or resolved in removed:
                                    discard.append(node)
                        for node in discard:
                            node.parentNode.removeChild(node)
                        if discard:
                            data = tree.toxml(encoding='UTF-8')
                result.writestr(entry, data)
        temporary.replace(output)
    finally:
        temporary.unlink(missing_ok=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    clean(args.source, args.output)
