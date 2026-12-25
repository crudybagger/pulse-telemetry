import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from pulse import connect, ingest


class Pipeline(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "test.db"
        self.db = connect(self.path)
        self.addCleanup(self.db.close)

    def test_partition_and_boundaries(self):
        ingest(self.db, [(1, 0, 64, 80), (2, 0, 59, 81),
                         (3, 0, 58, 90), (4, 1, 1, 50), (3, 0, 58, 90)])
        self.assertEqual(self.db.execute("SELECT sum(late) FROM events").fetchone(), (1,))
        self.assertEqual(self.db.execute("SELECT * FROM windows ORDER BY 1,2").fetchall(),
                         [(0, 0, 1, 81, 1), (0, 60, 1, 80, 0), (1, 0, 1, 50, 0)])

    def test_conflict_rolls_back(self):
        with self.assertRaises(ValueError):
            ingest(self.db, [(1, 0, 1, 42), (1, 0, 1, 43)])
        self.assertEqual(self.db.execute("SELECT * FROM clocks").fetchall(), [])

    def test_process_loss(self):
        result = subprocess.run([sys.executable, "-c", """
from pulse import connect, ingest
import os, sys
db = connect(sys.argv[1])
ingest(db, [(1,0,1,65)])
def broken():
    yield (2,0,2,85)
    os._exit(17)
ingest(db, broken())
""", str(self.path)], cwd=Path(__file__).parent)
        self.assertEqual(result.returncode, 17)
        self.assertEqual(self.db.execute("SELECT samples FROM windows").fetchone(), (1,))
        ingest(self.db, [(1, 0, 1, 65), (2, 0, 2, 85)])
        self.assertEqual(self.db.execute("SELECT * FROM windows").fetchone(),
                         (0, 0, 2, 150, 1))
