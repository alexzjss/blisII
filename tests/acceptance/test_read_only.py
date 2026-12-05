import unittest
from unittest.mock import patch

from run_acceptance import Api, read_only_mode


REMOTE = "https://100-62-179-246.sslip.io"


class ReadOnlyTests(unittest.TestCase):
    def test_remote_mutations_require_explicit_opt_in(self):
        self.assertTrue(read_only_mode(REMOTE, False, None))
        self.assertTrue(read_only_mode(REMOTE, False, "true"))
        self.assertFalse(read_only_mode(REMOTE, False, "1"))
        self.assertTrue(read_only_mode(REMOTE, True, "1"))

    def test_local_mode_and_hostname_validation(self):
        self.assertFalse(read_only_mode("http://localhost:8000", False, None))
        self.assertTrue(read_only_mode("http://localhost:8000", True, None))
        self.assertTrue(read_only_mode("https://localhost.example.com", False, None))
        with self.assertRaises(ValueError):
            read_only_mode("http://localhost:8000@remote.example.com", False, None)

    def test_transport_blocks_writes_before_connecting(self):
        api = Api(REMOTE)
        with patch.object(api.opener, "open") as send:
            for path in ("/admin/reset-demo", "/contracts/1/documents", "/findings/1/review",
                         "/findings/1/publish", "/agent/ask"):
                with self.subTest(path=path), self.assertRaisesRegex(AssertionError, "Read-only mode blocked"):
                    api.request(path, method="POST")
            for method, path in (("PATCH", "/contracts/1"), ("DELETE", "/contracts/1"), ("DELETE", "/documents/1")):
                with self.subTest(method=method, path=path), self.assertRaisesRegex(AssertionError, "Read-only mode blocked"):
                    api.request(path, method=method, optional=True)
            send.assert_not_called()


if __name__ == "__main__":
    unittest.main()
