"""The Frontborne Dev Console page: one inline HTML string (CSS and JS inside).

Kept in two modules (ui_a.HTML_A + ui_b.HTML_B) so each file stays small; ui.py joins them.
"""

from ui_a import HTML_A
from ui_b import HTML_B

INDEX_HTML = HTML_A + HTML_B
