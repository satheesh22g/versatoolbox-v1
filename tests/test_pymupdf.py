# tests/test_pymupdf.py
import fitz  # PyMuPDF

def test_pymupdf_extract_text():
    # Sample text document creation (for testing)
    doc = fitz.open()
    page = doc.new_page()  # Create a page
    page.insert_text((72, 72), "Hello, PyMuPDF!")
    pdf_bytes = doc.tobytes()
    doc.close()

    # Open the saved document to extract text
    with fitz.open(stream=pdf_bytes, filetype='pdf') as saved_document:
        extracted_text = saved_document[0].get_text().strip()
    assert extracted_text == "Hello, PyMuPDF!"
