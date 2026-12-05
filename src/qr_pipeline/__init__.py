"""A teammate's pipeline (branch nemali-qr-architecture, commit 5ff8b69), shown beside ours in the demo.

One Apertus 70B call reads the fields and VAT rows, code fills and checks values, a Swiss QR-bill
overwrites the payment fields, at most one reread, and code decides. Modules are copied unchanged
from that commit, except the report hook in pipeline.py and evidence.py, which gathers its PDF inputs.
"""
