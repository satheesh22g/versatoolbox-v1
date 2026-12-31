TOOLS = (
    ('compress', 'Compress Image', 'Reduce file size or work toward a size limit.', 'M4 4l6 6m-6 0h6V4m10 0-6 6m6 0h-6V4M4 20l6-6m-6 0h6v6m10 0-6-6m6 0h-6v6'),
    ('resize', 'Resize Image', 'Set pixel dimensions or scale by percentage.', 'M4 4h16v16H4zm3 13L17 7m-5 0h5v5'),
    ('crop', 'Crop Image', 'Frame an image with a freeform or fixed ratio.', 'M6 2v16h16M2 6h16v16'),
    ('convert', 'Convert Image', 'Export as JPEG, PNG, WebP, BMP or TIFF.', 'M4 7h15m-4-4 4 4-4 4M20 17H5m4-4-4 4 4 4'),
    ('rotate', 'Rotate and Flip', 'Correct the direction or mirror an image.', 'M8 8h9v9H8zM3 12a9 9 0 0 1 16-6m0-4v5h-5'),
    ('metadata', 'Remove Metadata', 'Inspect camera fields and export clean pixels.', 'M5 4h14v16H5zM8 8h8m-8 4h8m-7 4h6'),
    ('passport', 'Passport Photo', 'Size and crop a photo or make an A4 print sheet.', 'M6 3h12v18H6zM9 11a3 3 0 0 0 6 0m-6 6h6m-6-8h6'),
    ('signature', 'Signature Resize', 'Frame and size a signature for an application.', 'M3 16l4-6 2 6 4-10 2 9 3-2 3 1M3 20h18'),
    ('watermark', 'Watermark', 'Place text or a logo on an image.', 'M12 3c4 5 7 8 7 12a7 7 0 0 1-14 0c0-4 3-7 7-12zM9 16c0 2 2 3 3 3'),
    ('batch', 'Batch Processing', 'Process a group of images and download a ZIP.', 'M7 3h13v14H7zM4 7v14h12m-6-11 2-2 5 5'),
)
TOOL_MAP = {key: (title, description, icon) for key, title, description, icon in TOOLS}
