import base64
import io
import json
import tempfile
import unittest
import urllib.error
from pathlib import Path

from character_concepts import generate_character_concepts, save_character_image, concept_path


class CharacterConceptsTest(unittest.TestCase):
    def test_generated_candidates_use_selected_puppet_type_and_design(self):
        png = b'\x89PNG\r\n\x1a\n' + b'valid test image'
        response_body = json.dumps({'data': [{'b64_json': base64.b64encode(png).decode()} for _ in range(3)]}).encode()
        requests = []

        class Response:
            def read(self):
                return response_body

        def fake_urlopen(request, timeout):
            requests.append((request, timeout))
            return Response()

        with tempfile.TemporaryDirectory() as temp:
            ids = generate_character_concepts(
                temp,
                {'name': 'Mara', 'role': 'hero', 'visualCues': 'red hood', 'puppetType': 'kidPuppet',
                 'appearance': 'round face', 'frontView': 'red hood from front'},
                'paper cut theatre', api_key='test-key', urlopen=fake_urlopen,
            )
            payload = json.loads(requests[0][0].data)

            self.assertEqual(len(ids), 3)
            self.assertEqual(payload['n'], 3)
            self.assertIn('kidPuppet', payload['prompt'])
            self.assertIn('round face', payload['prompt'])
            self.assertIn('paper cut theatre', payload['prompt'])
            self.assertNotIn('cut-paper illustration', payload['prompt'])
            self.assertTrue(all(concept_path(temp, image_id).read_bytes() == png for image_id in ids))

    def test_generated_image_urls_use_browser_headers_for_cdn_download(self):
        png = b'\x89PNG\r\n\x1a\n' + b'cdn image'
        response_body = json.dumps({'data': [{'url': 'https://images.example.test/result.png'}]}).encode()
        requests = []

        class Response:
            def __init__(self, body): self.body = body
            def read(self, *args): return self.body

        def fake_urlopen(request, timeout):
            requests.append(request)
            return Response(response_body if request.get_method() == 'POST' else png)

        with tempfile.TemporaryDirectory() as temp:
            ids = generate_character_concepts(
                temp, {'name': 'Mara', 'role': 'hero', 'visualCues': 'red hood'},
                'paper cut theatre', api_key='test-key', urlopen=fake_urlopen,
            )
            self.assertEqual(concept_path(temp, ids[0]).read_bytes(), png)

        self.assertEqual(len(ids), 1)
        self.assertEqual(requests[1].get_header('User-agent').split('/')[0], 'Mozilla')

    def test_cdn_http_errors_include_the_upstream_status_and_code(self):
        response_body = json.dumps({'data': [{'url': 'https://images.example.test/result.png'}]}).encode()

        class Response:
            def read(self, *args): return response_body

        def fake_urlopen(request, timeout):
            if request.get_method() == 'POST': return Response()
            raise urllib.error.HTTPError(request.full_url, 403, 'Forbidden', {}, io.BytesIO(b'error code: 1010'))

        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaisesRegex(ValueError, 'HTTP 403.*1010'):
                generate_character_concepts(
                    temp, {'name': 'Mara', 'role': 'hero', 'visualCues': 'red hood'},
                    'paper cut theatre', api_key='test-key', urlopen=fake_urlopen,
                )

    def test_upload_rejects_extension_signature_mismatch(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaisesRegex(ValueError, '文件格式不符'):
                save_character_image(Path(temp), b'not a png', '.png')


if __name__ == '__main__':
    unittest.main()
