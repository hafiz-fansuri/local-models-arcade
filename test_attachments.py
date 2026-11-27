import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from attachments import prepare
from inference import CHAT, infer


class AttachmentTests(unittest.TestCase):
    def test_text_documents_and_unknown_binary(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            text = root / "sample.csv"
            text.write_text("fruit,quantity\npear,17", encoding="utf-8")
            doc = root / "sample.docx"
            with ZipFile(doc, "w") as archive:
                archive.writestr("word/document.xml", '<w:document xmlns:w="urn:w"><w:p><w:r><w:t>Orchard</w:t></w:r></w:p></w:document>')
            opaque = root / "sample.bin"
            opaque.write_bytes(b"\x00\xff\x00")
            context = prepare([text, doc, opaque], 900)
            self.assertIn("pear,17", context.text)
            self.assertIn("Orchard", context.text)
            self.assertIn("metadata only", context.text)
            self.assertFalse(context.images)

    def test_attachment_images_reach_local_chat(self):
        with patch("inference.request", return_value={"message": {"content": "Done"}}) as api:
            infer(CHAT, [], "Describe it.", images=["base64-fixture"])
        self.assertEqual(api.call_args.args[1]["messages"][-1]["images"], ["base64-fixture"])
