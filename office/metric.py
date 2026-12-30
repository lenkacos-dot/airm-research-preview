# Copyright 2024 XLANG NLP Lab
# Apache-2.0. See LICENSE-OSWorld.txt. Modified file for isolated AIRM preflight:
# only lines 941-966 from desktop_env/evaluators/metrics/docs.py, with minimal imports.
# https://github.com/xlang-ai/OSWorld/blob/d8fa07996d58e6d0b88932502716d91b6feb3f6a/desktop_env/evaluators/metrics/docs.py#L941-L966
import logging
from docx import Document
from docx.oxml.ns import qn
from docx.enum.style import WD_STYLE_TYPE
logger = logging.getLogger("desktopenv.metric.docs")

def is_first_line_centered(docx_file):
    if not docx_file:
        return 0

    try:
        doc = Document(docx_file)
    except Exception as e:
        logger.error(f"Error: {e}")
        return 0

    paragraphs = doc.paragraphs
    if not paragraphs or not paragraphs[0].text.strip():
        return 0

    heading = paragraphs[0]
    alignment = heading._p.xpath("./w:pPr/w:jc")
    style = heading.style
    seen = set()
    while not alignment and style is not None and style.style_id not in seen:
        if style.type != WD_STYLE_TYPE.PARAGRAPH:
            return 0
        seen.add(style.style_id)
        alignment = style.element.xpath("./w:pPr/w:jc")
        style = style.base_style

    return int(bool(alignment) and alignment[0].get(qn("w:val")) == "center")
