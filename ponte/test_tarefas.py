"""Atomic updates while other processes read the last complete status."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE/'.deps'), str(HERE), str(HERE.parent)]
import tarefas


class AtomicStatus(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.file = self.root/'status.json'
        self.file.write_bytes(b'{"frame":1}')
        self.sleep = self.enterContext(patch.object(tarefas.time, 'sleep'))

    def test_transient_reader(self):
        replace = os.replace
        def busy(src, dst):
            self.assertEqual(json.loads(dst.read_bytes()), {'frame':1})
            if self.sleep.call_count < 2:
                exc = PermissionError()
                exc.winerror = 5
                raise exc
            replace(src, dst)
        with patch.object(tarefas.os, 'replace', busy):
            tarefas.gravar(self.file, {'frame':2})
        self.assertEqual(json.loads(self.file.read_bytes()), {'frame':2})
        self.assertEqual(self.sleep.call_count, 2)
        self.assertEqual(list(self.root.iterdir()), [self.file])

    def test_persistent_or_unrelated_error(self):
        for code, attempts in ((32,6),(33,6),(None,1)):
            with self.subTest(code=code):
                exc = PermissionError()
                if code is not None:
                    exc.winerror = code
                with patch.object(tarefas.os, 'replace', side_effect=exc) as swap:
                    with self.assertRaises(PermissionError):
                        tarefas.gravar(self.file, {'frame':2})
                self.assertEqual(swap.call_count, attempts)
                self.assertEqual(json.loads(self.file.read_bytes()), {'frame':1})
                self.assertEqual(list(self.root.iterdir()), [self.file])


if __name__ == '__main__':
    unittest.main()
