"""Local timeline regression without models, network, GPU or private media."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import av
import numpy as np

from dsh_video_mcp import timeline_local as tl


class TimelineTests(unittest.TestCase):
    def test_invalid_inputs(self):
        for source in ('relative.mp4', 'https://example.invalid/a.mp4', '//host/file.mp4'):
            with self.assertRaises(ValueError):
                tl.timeline(source)
        with self.assertRaises(ValueError):
            tl.timeline('relative.mp4', quality='unknown')

    def test_pagination_and_fallback(self):
        scan = {'windows': [], 'focus': [], 'frame_count': 100}
        with tempfile.TemporaryDirectory() as folder, (
            patch.object(tl.core, 'ROOT', Path(folder))
        ), patch.object(tl.core, 'probe', return_value=(42, False)), patch.object(
            tl.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0, json.dumps(scan))
        ), patch.object(tl, 'ready', return_value=False), patch.object(
            tl, 'vision', return_value={'windows': [{'pts': [1]}], 'state': 'ok'}
        ) as vision:
            source = Path(folder) / 'test.mp4'
            source.touch()
            first = tl.timeline(str(source))
            self.assertIn('4B', first['video_model'])
            self.assertIn('missing', first['fallback'])
            self.assertEqual(first['next_start_s'], 36)
            last = tl.timeline(str(source), start_seconds=36, visual=False)
            self.assertEqual(last['range_s'], [36, 42])
            self.assertIsNone(last['next_start_s'])
            self.assertEqual(last['visual']['state'], 'disabled')
            vision.assert_called_once()

    def test_scene_change(self):
        with tempfile.TemporaryDirectory() as folder:
            src = Path(folder) / 'cut.mp4'
            with av.open(str(src), 'w') as out:
                stream = out.add_stream('mpeg4', rate=20)
                stream.width, stream.height = 320, 240
                for i in range(40):
                    pixels = np.full((240, 320, 3), 20 if i < 20 else 235, dtype=np.uint8)
                    out.mux(stream.encode(av.VideoFrame.from_ndarray(pixels, format='rgb24')))
                out.mux(stream.encode())
            data = subprocess.check_output([
                os.environ.get('DSH_VIDEO_SCAN_PYTHON', sys.executable), '-I',
                Path(tl.__file__).with_name('timeline_scan.py'), src, '0', '2', folder, 'null'
            ])
            scan = json.loads(data)
            self.assertEqual(scan['frame_count'], 40)
            self.assertTrue(any(abs(row[0] - 1) < 0.051 for row in scan['cut_candidates']))
            self.assertTrue(scan['windows'])
