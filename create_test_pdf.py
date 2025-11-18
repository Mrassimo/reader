from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter
import textwrap

def create_test_pdf(filename="test_document.pdf", num_pages=5):
    """Create a test PDF with multiple pages of content"""
    c = canvas.Canvas(filename, pagesize=letter)
    width, height = letter

    for page in range(num_pages):
        # Title
        c.setFont("Helvetica-Bold", 16)
        c.drawString(50, height - 50, f"Test Document - Page {page + 1}")

        # Content
        c.setFont("Helvetica", 12)
        y_position = height - 100

        sample_text = f"""
        This is page {page + 1} of the test PDF document. This content is designed to test
        the reader3 system's PDF processing capabilities using PyMuPDF integration.

        The text should be extracted properly and formatted into chapters for easy reading
        and copying to LLMs. Each page should become a separate chapter in the reader.

        This is paragraph {page + 1}.1 with some additional content to ensure we have
        enough text to work with during testing. The reader3 system should handle this
        text extraction and formatting gracefully.

        This is paragraph {page + 1}.2 to provide more content for testing the text
        extraction and display functionality. The system should preserve paragraph
        structure and make the content easily readable.
        """

        # Wrap text and draw it
        lines = textwrap.wrap(sample_text, width=80)
        for line in lines:
            if y_position < 50:  # Start new page if we run out of space
                c.showPage()
                y_position = height - 50
            c.drawString(50, y_position, line)
            y_position -= 15

        # Add page number
        c.drawString(width - 100, 30, f"Page {page + 1}")
        c.showPage()

    c.save()
    print(f"Created test PDF: {filename} with {num_pages} pages")

if __name__ == "__main__":
    create_test_pdf()