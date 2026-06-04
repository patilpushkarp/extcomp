import fitz
import os

def extract_text_from_pdfs(pdf_paths: list) -> str:
    """
    Extract text from multiple PDF files.
    Returns a combined string of all texts with document and page markers to help the LLM.
    """
    if isinstance(pdf_paths, str):
        pdf_paths = [pdf_paths]
        
    full_text = ""
    for pdf_path in pdf_paths:
        doc_name = os.path.basename(pdf_path)
        full_text += f"\n\n=== DOCUMENT: {doc_name} ===\n"
        
        try:
            doc = fitz.open(pdf_path)
            for page_num in range(len(doc)):
                page = doc.load_page(page_num)
                text = page.get_text()
                full_text += f"\n--- PAGE {page_num + 1} ---\n{text}"
        except Exception as e:
            full_text += f"\n[Error reading {doc_name}: {str(e)}]\n"
            
    return full_text
