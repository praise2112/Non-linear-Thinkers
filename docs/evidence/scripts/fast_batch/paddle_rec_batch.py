"""second_ocr with another recognition batch size. Usage: paddle_rec_batch.py <batch size> <second_ocr arguments>"""
import sys

from invoice_pipeline import second_ocr

batch_size = int(sys.argv.pop(1))


def load_model(device: str, threads: int):
    from paddleocr import PaddleOCR

    second_ocr.ocr = PaddleOCR(
        text_detection_model_name=second_ocr.DETECTION_MODEL,
        text_recognition_model_name=second_ocr.RECOGNITION_MODEL,
        use_doc_orientation_classify=False,
        use_doc_unwarping=False,
        use_textline_orientation=False,
        device=device,
        cpu_threads=threads,
        text_recognition_batch_size=batch_size,
    )


second_ocr.load_model = load_model
second_ocr.main()
