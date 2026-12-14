"""The company name on screen is "Ed" bold and "tonic" light (docs/brand/BRAND.md), so the d and t stay apart.
Addresses (api.edtonic.com, privacy@edtonic.com) are left as they are typed."""
from __future__ import annotations

import re

_NAME = re.compile(r"(?<![@\w./])Edtonic(?!\w|\.com)")
HTML = "<b>Ed</b><span style='font-weight:300'>tonic</span>"


def html(text: str) -> str:
    """For rich text that is already safe to show."""
    return _NAME.sub(HTML, text)


def markdown(text: str) -> str:
    return _NAME.sub("**Ed**tonic", text)
