import unittest

from scripts.audit_public_release import scan


class PublicAuditTests(unittest.TestCase):
    def test_detects_secrets_without_echoing_values(self):
        samples = [('github-token', 'ghp_' + 'X' * 36),
                   ('provider-token', 'sk-' + 'Y' * 40),
                   ('private-key', '-----BEGIN ' + 'PRIVATE KEY-----'),
                   ('credential-url', 'https://' + 'account:credential@example.test')]
        for rule, secret in samples:
            with self.subTest(rule=rule):
                rows = scan('example.py', secret.encode())
                self.assertIn(rule, [row['rule'] for row in rows])
                self.assertNotIn(secret, str(rows))

    def test_rejects_private_file_types_and_explicit_markers(self):
        self.assertTrue(scan('.local/data/cards.json', b'{}'))
        self.assertTrue(scan('credentials.dpapi', b'synthetic'))
        self.assertTrue(scan('config.py', b'private-instance-path', ['private-instance-path']))
        self.assertEqual(scan('settings.example.json', b'{"budget_usd":0}'), [])

    def test_unknown_format_literal_credentials_are_also_rejected(self):
        value = b'api_key' + b'="unknown-format-credential"'
        self.assertIn('literal-credential-assignment', [r['rule'] for r in scan('settings.py', value)])
        self.assertNotIn('unknown-format-credential', str(scan('settings.py', value)))
        self.assertEqual(scan('fixture.py', b'client_secret' + b'="test-only-fixture"'), [])


if __name__ == '__main__':
    unittest.main()
