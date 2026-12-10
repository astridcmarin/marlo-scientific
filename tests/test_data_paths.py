import tempfile
import unittest
from pathlib import Path

from intelligence_store import data_paths


class DataPathsTests(unittest.TestCase):
    def test_unset_or_missing_folder_stops(self):
        with self.assertRaises(data_paths.DataDirError):
            data_paths.data_dir({})
        with self.assertRaises(data_paths.DataDirError):
            data_paths.data_dir({'MARLO_DATA_DIR': '/no/such/marlo/folder'})

    def test_subfolders(self):
        with tempfile.TemporaryDirectory() as d:
            env = {'MARLO_DATA_DIR': d}
            with self.assertRaises(data_paths.DataDirError):
                data_paths.subfolder('manifests', env)
            for parts in data_paths.SUBFOLDERS.values():
                Path(d).joinpath(*parts).mkdir(parents=True, exist_ok=True)
            self.assertEqual(data_paths.subfolder('full_rx', env), Path(d) / 'dailymed' / 'full-rx')
            self.assertEqual(data_paths.subfolder('label_db', env), Path(d) / 'label-db')
            with self.assertRaises(KeyError):
                data_paths.subfolder('elsewhere', env)


if __name__ == '__main__':
    unittest.main()
