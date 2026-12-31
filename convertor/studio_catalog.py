"""Document Studio operations and their existing destinations."""
GROUPS = (
    ('Convert', '#f87171', (
        ('Image to PDF', 'Combine JPEGs into one PDF.', '/jpgtopdf/', 'M4 4h16v16H4zM4 16l5-5 3 3 3-4 5 6M8 8h1'),
        ('PDF to image', 'Export pages as JPEGs in a ZIP.', '/pdftojpg/', 'M6 3h8l4 4v14H6zM9 17l3-4 3 4'),
        ('Word to PDF', 'Convert a DOCX file using Word.', '/doctopdf/', 'M5 3h10l4 4v14H5zM8 11l2 6 2-4 2 4 2-6'),
    )),
    ('Organize', '#a78bfa', (
        ('Merge PDF', 'Join documents in the order you choose.', '/convertor/pdf/?operation=merge', 'M4 4h6v7H4zm10 0h6v7h-6zM7 13v3h10v-3m-5 3v5'),
        ('Split PDF', 'Save pages as individual PDFs.', '/convertor/pdf/?operation=split', 'M9 3h6v6H9zm3 8v4m0 0H5v5m7-5h7v5'),
        ('Extract pages', 'Build a new PDF from selected pages.', '/convertor/pdf/?operation=select', 'M4 3h8v16H4zm10 9h7m-3-3 3 3-3 3'),
        ('Reorder pages', 'Enter pages in the order you want.', '/convertor/pdf/?operation=select', 'M5 17V5m-3 3 3-3 3 3m11-1v12m-3-3 3 3 3-3M10 9h4m-4 6h4'),
        ('Rotate pages', 'Turn selected pages by 90°, 180°, or 270°.', '/convertor/pdf/?operation=rotate', 'M7 8h8v10H7zM9 4h6a5 5 0 0 1 5 5v2m-2-2 2 2 2-2'),
    )),
    ('Optimize', '#fb923c', (
        ('Optimize PDF', 'Optimize structure without reducing image quality.', '/convertor/pdf/?operation=compress', 'M4 4l5 5M4 9h5V4m11 0-5 5m0-5v5h5M4 20l5-5m0 5v-5H4m16 5-5-5m5 0h-5v5'),
        ('Inspect PDF', 'View page count, file size, and metadata.', '/convertor/pdf/?operation=inspect', 'M5 3h9l4 4v5M5 3v18h8m7-2 2 2m-1-5a3 3 0 1 1-6 0 3 3 0 0 1 6 0'),
    )),
    ('Extract and compare', '#60a5fa', (
        ('PDF text extraction', 'Extract selectable text from a PDF.', '/pdf-extraction/', 'M5 3h10l4 4v14H5zM8 10h8m-8 4h8m-8 4h5'),
        ('Document similarity', 'Compare a TXT file against the local corpus.', '/plagiarism/', 'M3 5h7v14H3zm11 0h7v14h-7zM5 9h3m8 0h3m-14 4h3m8 0h3'),
        ('Text comparison', 'Compare two passages for sequence similarity.', '/convertor/compare-text/', 'M4 6h16M4 12h10m-10 6h12m1-6h3'),
    )),
)
